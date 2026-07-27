"""Operation audit-log middleware.

Records every authenticated, state-changing request (POST/PUT/DELETE/PATCH)
into ``operation_logs`` with the acting user, a human-readable operation name,
the request path, resulting status code and client IP. Read requests are skipped
to keep the audit trail signal-rich.
"""
from __future__ import annotations

import logging
import re

import jwt
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import settings
from app.core.security import decode_access_token
from app.database.session import SessionLocal
from app.models.operation_log import OperationLog

logger = logging.getLogger("opspilot.audit")

_AUDITED_METHODS = {"POST", "PUT", "DELETE", "PATCH"}
_SENSITIVE_READ_PATHS = (
    re.compile(r"/api/kubernetes/clusters/\d+/pods/[^/]+/[^/]+/logs$"),
)

# (method, compiled path regex) -> friendly Chinese operation label
_OPERATION_RULES: list[tuple[str, re.Pattern, str]] = [
    ("POST", re.compile(r"/auth/login$"), "用户登录"),
    ("POST", re.compile(r"/auth/logout$"), "退出登录"),
    ("POST", re.compile(r"/accounts$"), "新增云账号"),
    ("PUT", re.compile(r"/accounts/\d+$"), "编辑云账号"),
    ("DELETE", re.compile(r"/accounts/\d+$"), "删除云账号"),
    ("POST", re.compile(r"/accounts/\d+/test$"), "测试连接"),
    ("POST", re.compile(r"/accounts/\d+/sync$"), "触发同步"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/secrets/[^/]+/[^/]+/reveal$"), "查看Kubernetes Secret"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/discovery$"), "执行Kubernetes资源发现"),
]


def _operation_name(method: str, path: str) -> str:
    for m, pattern, label in _OPERATION_RULES:
        if m == method and pattern.search(path):
            return label
    return f"{method} {path}"


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real = request.headers.get("x-real-ip")
    if real:
        return real.strip()
    return request.client.host if request.client else "unknown"


def _username_from_request(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    token = auth.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
        return payload.get("username") or payload.get("sub")
    except jwt.PyJWTError:
        return None


class OperationLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)

        if not settings.operation_audit_enabled:
            return response

        try:
            method = request.method.upper()
            path = request.url.path
            sensitive_read = method == "GET" and any(pattern.search(path) for pattern in _SENSITIVE_READ_PATHS)
            if (method in _AUDITED_METHODS or sensitive_read) and "/api/" in path:
                # ``authorization`` header is present for the logged-in user; the
                # login request carries the body, not a token, so it is recorded
                # as an anonymous-but-named operation.
                username = _username_from_request(request)
                if username is None and path.endswith("/auth/login"):
                    username = "(login attempt)"
                self._persist(
                    username=username,
                    operation=_operation_name(method, path),
                    method=method,
                    request_path=path,
                    status_code=response.status_code,
                    ip=_client_ip(request),
                )
        except Exception as exc:  # noqa: BLE001 - auditing must never break a request
            logger.warning("failed to write operation log: %s", exc)

        return response

    @staticmethod
    def _persist(**kwargs) -> None:
        with SessionLocal() as db:
            db.add(OperationLog(**kwargs))
            db.commit()
