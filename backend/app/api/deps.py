"""Shared API dependencies: authentication and RBAC guards."""
from __future__ import annotations

from typing import Iterable

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import AuthError, PermissionDeniedError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.user import User

# ``auto_error=False`` so we raise our own envelope-friendly AuthError instead of
# FastAPI's default 403. The scheme is also what powers Swagger's "Authorize".
bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AuthError("未提供认证凭据")
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("登录已过期，请重新登录") from exc
    except jwt.PyJWTError as exc:
        raise AuthError("无效的认证凭据") from exc

    subject = payload.get("sub")
    if subject is None:
        raise AuthError("无效的认证凭据")

    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise AuthError("无效的认证凭据") from exc

    user = db.get(User, user_id)
    if user is None:
        raise AuthError("用户不存在")
    if not user.is_active:
        raise AuthError("账号已被禁用")
    return user


def require_roles(*roles: str):
    """Dependency factory enforcing that the current user has one of ``roles``.

    RBAC is intentionally pre-wired here so new restricted endpoints only need
    ``Depends(require_roles("admin"))`` as the platform grows toward AIOps.
    """
    allowed: Iterable[str] = roles

    def _guard(user: User = Depends(get_current_user)) -> User:
        if roles and user.role not in allowed:
            raise PermissionDeniedError("权限不足")
        return user

    return _guard


def require_permission(resource: str, action: str):
    """Dependency factory enforcing an RBAC permission on the current user."""

    def _guard(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        from app.services.rbac_service import RBACService

        if not RBACService.check_permission(db, user.id, resource, action):
            raise PermissionDeniedError("权限不足")
        return user

    return _guard
