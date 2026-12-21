"""InfraControlHub FastAPI application entrypoint.

Wires together configuration, database bootstrap, the audit middleware, CORS,
the APScheduler auto-sync job, unified error envelopes and the versioned API
router. API documentation is disabled by default in externally served
environments and can be enabled explicitly with ``API_DOCS_ENABLED=true``.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.router import api_router
from app.api.websocket import ws_router
from app.core.config import settings
from app.core.exceptions import AppException
from app.core.request_metrics import request_metrics
from app.database.session import SessionLocal
from app.middleware.operation_log import OperationLogMiddleware, _writer as audit_writer
from app.middleware.knowledge_limits import KnowledgeBodyLimitMiddleware
from app.middleware.request_id import JsonLogFormatter, RequestIdMiddleware, RequestIdLogFilter
from app.tasks.scheduler import shutdown_scheduler, start_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
)
for handler in logging.getLogger().handlers:
    handler.addFilter(RequestIdLogFilter())
    handler.setFormatter(JsonLogFormatter())
logger = logging.getLogger("opspilot")

settings.validate_runtime_security()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The API is never a schema writer. Migrations run in the deployment gate.
    try:
        from app.database.init_db import assert_schema_current, main as init_db_main

        assert_schema_current()
        init_db_main(seed_only=True)
    except Exception:  # noqa: BLE001 - startup must not serve against an unknown schema
        logger.exception("database bootstrap failed; refusing to start")
        raise

    start_scheduler()
    if settings.operation_audit_enabled:
        audit_writer.start()
    logger.info("%s API started (env=%s)", settings.app_name, settings.app_env)
    try:
        yield
    finally:
        try:
            shutdown_scheduler()
        finally:
            await audit_writer.close()
        logger.info("%s API stopped", settings.app_name)


class CorrelatedFastAPI(FastAPI):
    def build_middleware_stack(self):
        # Wrap ServerErrorMiddleware too: its generated 500 responses and CORS
        # preflight responses must carry the same correlation header.
        return RequestIdMiddleware(super().build_middleware_stack())


app = CorrelatedFastAPI(
    title=f"{settings.app_name} API",
    description=(
        "企业级云与 IT 基础设施统一运营平台 —— 统一管理云资源、CMDB、Kubernetes、"
        "自动化执行、交付流程、成本与运行态势。\n\n"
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
app.add_middleware(KnowledgeBodyLimitMiddleware)
app.add_middleware(OperationLogMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


# --- unified error envelopes ----------------------------------------------- #
@app.exception_handler(AppException)
async def handle_app_exception(request: Request, exc: AppException):
    request.state.error_code = exc.code
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": exc.message, "data": exc.details},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    request.state.error_code = "validation_error"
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
async def handle_http_exception(request: Request, exc: StarletteHTTPException):
    request.state.error_code = "http_error"
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": str(exc.detail), "data": None},
    )


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception):
    # The exception message can include data supplied by a caller or provider.
    # Keep diagnostic classification in the structured log, not that data.
    request.state.error_code = "internal_error"
    logger.exception("unhandled error", extra={"event": "unhandled_exception", "error_code": "internal_error"})
    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": "服务器内部错误", "data": None},
    )


# --- system endpoints ------------------------------------------------------- #
@app.get("/metrics", include_in_schema=False)
async def prometheus_metrics():
    """Expose process-local aggregate metrics for a network-restricted scraper."""
    return Response(
        content=request_metrics.prometheus_text(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


def _database_is_ready() -> bool:
    """Perform the bounded readiness dependency check outside the event loop."""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return True
    finally:
        db.close()


@app.get(f"{settings.api_prefix}/health/live", tags=["系统 System"], summary="存活检查")
async def liveness():
    """A process-level probe: it stays up while dependencies are recovering."""
    return {"code": 0, "message": "ok", "data": {"status": "alive"}}


@app.get(f"{settings.api_prefix}/health/ready", tags=["系统 System"], summary="就绪检查")
@app.get(f"{settings.api_prefix}/health", tags=["系统 System"], summary="健康检查")
async def readiness():
    """Report ready only when the database can serve a simple query."""
    try:
        await asyncio.to_thread(_database_is_ready)
    except Exception:  # noqa: BLE001 - probe response must not disclose internals
        logger.warning("readiness check failed", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={"code": 503, "message": "service unavailable", "data": {"status": "unready"}},
            headers={"Retry-After": "5"},
        )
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
