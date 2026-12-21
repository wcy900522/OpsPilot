"""Request correlation IDs for logs and downstream support diagnostics."""
from __future__ import annotations

import contextvars
import json
import logging
import time
import uuid
from datetime import UTC, datetime

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.request_metrics import request_metrics

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
logger = logging.getLogger("opspilot.http")


class RequestIdLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonLogFormatter(logging.Formatter):
    """Emit bounded, machine-readable platform logs.

    Only an explicit allowlist of request fields is serialized from log-record
    extras.  This prevents an incidental ``extra`` dictionary (for example a
    provider response) from becoming a new path for credentials or request
    bodies to enter the platform log stream.
    """

    _structured_fields = (
        "event",
        "method",
        "path",
        "status_code",
        "latency_ms",
        "error_code",
        "user_id",
        "trace_id",
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "service": "opspilot-api",
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", request_id_var.get()),
        }
        for field in self._structured_fields:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            # Keep a queryable failure signal without serializing an exception
            # message or traceback that can contain request/provider details.
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)


class RequestIdMiddleware:
    """Attach a fresh correlation ID to every HTTP response.

    Incoming IDs are deliberately not trusted: accepting attacker-controlled
    values makes log correlation ambiguous and permits control characters in
    response headers. The generated value is also available to application
    logging through ``request_id_var``.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        response_status = 500
        token = request_id_var.set(request_id)
        state = scope.setdefault("state", {})
        state["request_id"] = request_id

        async def send_with_id(message: Message) -> None:
            nonlocal response_status
            if message["type"] == "http.response.start":
                response_status = int(message.get("status", 500))
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"x-request-id"]
                headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            elapsed_ms = (time.perf_counter() - started) * 1000
            try:
                # Route templates avoid logging tokens/identifiers embedded in
                # raw URLs and keep metrics/log aggregation cardinality bounded.
                route = getattr(scope.get("route"), "path", "<unmatched>")
                logger.info(
                    "http_request",
                    extra={
                        "event": "http_request",
                        "method": scope.get("method", "-"),
                        "path": route,
                        "status_code": response_status,
                        "latency_ms": round(elapsed_ms, 2),
                        "request_id": request_id,
                        "user_id": state.get("user_id"),
                        "error_code": state.get("error_code"),
                    },
                )
                request_metrics.record(
                    method=str(scope.get("method", "-")),
                    path=str(route),
                    status_code=response_status,
                    latency_seconds=elapsed_ms / 1000,
                )
            finally:
                request_id_var.reset(token)
