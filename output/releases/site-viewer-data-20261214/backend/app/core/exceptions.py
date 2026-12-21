"""Application-level exceptions mapped to clean HTTP responses.

Raising these in the service layer keeps business logic decoupled from FastAPI
while still producing consistent error envelopes via the handlers registered in
``app.main``.
"""
from __future__ import annotations

from typing import Any, Optional


class AppException(Exception):
    """Base class for handled application errors."""

    status_code: int = 400
    code: str = "bad_request"

    def __init__(
        self,
        message: str | int,
        *legacy_args: Any,
        status_code: Optional[int] = None,
        code: Optional[str] = None,
        details: Any = None,
    ) -> None:
        if isinstance(message, int):
            if status_code is None:
                status_code = message
            actual_message = str(legacy_args[0]) if legacy_args else "请求处理失败"
        else:
            actual_message = str(message)
            if legacy_args and isinstance(legacy_args[0], int) and status_code is None:
                status_code = legacy_args[0]

        super().__init__(actual_message)
        self.message = actual_message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        self.details = details


class NotFoundError(AppException):
    status_code = 404
    code = "not_found"


class ConflictError(AppException):
    status_code = 409
    code = "conflict"


class AuthError(AppException):
    status_code = 401
    code = "unauthorized"


class PermissionDeniedError(AppException):
    status_code = 403
    code = "forbidden"


class ValidationError(AppException):
    status_code = 422
    code = "validation_error"


class CloudProviderError(AppException):
    """Raised when an upstream cloud SDK call fails."""

    status_code = 502
    code = "cloud_provider_error"
