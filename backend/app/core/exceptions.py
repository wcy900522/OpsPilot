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
        message: str,
        *,
        status_code: Optional[int] = None,
        code: Optional[str] = None,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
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
