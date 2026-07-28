"""OpsPilot FastAPI application entrypoint.

Wires together configuration, database bootstrap, the audit middleware, CORS,
the APScheduler auto-sync job, unified error envelopes and the versioned API
router. API documentation is disabled by default in externally served
environments and can be enabled explicitly with ``API_DOCS_ENABLED=true``.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.router import api_router
from app.api.websocket import ws_router
from app.core.config import settings
from app.core.exceptions import AppException
from app.middleware.operation_log import OperationLogMiddleware
from app.tasks.scheduler import shutdown_scheduler, start_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("opspilot")

settings.validate_runtime_security()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Bootstrap schema + admin (idempotent; also covered by the container
    # entrypoint, but this makes a bare ``uvicorn`` run work too).
    try:
        from app.database.init_db import main as init_db_main

        init_db_main()
    except Exception as exc:  # noqa: BLE001
        logger.warning("database bootstrap skipped/failed: %s", exc)

    start_scheduler()
    logger.info("%s API started (env=%s)", settings.app_name, settings.app_env)
    try:
        yield
    finally:
        shutdown_scheduler()
        logger.info("%s API stopped", settings.app_name)


app = FastAPI(
    title=f"{settings.app_name} API",
    description=(
        "企业级多云 CMDB 平台 —— 阿里云/腾讯云资源自动发现、同步、统一管理与可视化。\n\n"
        "认证方式：先调用 `POST /api/auth/login` 获取 `access_token`，"
        "再点击右上角 **Authorize** 输入 `Bearer <token>` 即可调试受保护接口。"
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.api_docs_enabled else None,
    redoc_url="/redoc" if settings.api_docs_enabled else None,
    openapi_url="/openapi.json" if settings.api_docs_enabled else None,
)

# --- middleware (added inner-first; CORS added last => outermost) ----------- #
app.add_middleware(OperationLogMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- unified error envelopes ----------------------------------------------- #
@app.exception_handler(AppException)
async def handle_app_exception(_: Request, exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": exc.message, "data": exc.details},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_: Request, exc: RequestValidationError):
    # Only expose *where* and *why* validation failed. The raw ``exc.errors()``
    # also carries an ``input`` field (and sometimes ``ctx``) echoing the
    # client-submitted value, which we must not reflect back.
    safe_errors = [
        {
            "loc": [str(p) for p in err.get("loc", [])],
            "msg": err.get("msg", ""),
            "type": err.get("type", ""),
        }
        for err in exc.errors()
    ]
    first = safe_errors[0] if safe_errors else {}
    loc = ".".join(p for p in first.get("loc", []) if p != "body")
    message = f"参数校验失败: {loc} {first.get('msg', '')}".strip()
    return JSONResponse(
        status_code=422,
        content={"code": 422, "message": message, "data": safe_errors},
    )


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(_: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": str(exc.detail), "data": None},
    )


@app.exception_handler(Exception)
async def handle_unexpected(_: Request, exc: Exception):
    logger.exception("unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": "服务器内部错误", "data": None},
    )


# --- system endpoints ------------------------------------------------------- #
@app.get(f"{settings.api_prefix}/health", tags=["系统 System"], summary="健康检查")
async def health():
    return {"code": 0, "message": "ok", "data": {"status": "healthy"}}


@app.get("/", include_in_schema=False)
async def root():
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "service": settings.app_name,
            "version": "1.0.0",
            "api_prefix": settings.api_prefix,
        },
    }


# --- routes ----------------------------------------------------------------- #
app.include_router(api_router, prefix=settings.api_prefix)
app.include_router(ws_router, prefix=settings.api_prefix)
