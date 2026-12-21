"""Shared API dependencies: authentication and RBAC guards."""
from __future__ import annotations

import logging
from ipaddress import ip_address, ip_network
from typing import Iterable

import jwt
from fastapi import Depends, Request, WebSocket
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.admin_access import require_admin_session
from app.core.config import settings
from app.core.exceptions import AppException, AuthError, PermissionDeniedError
from app.core.security import decode_access_token
from app.core.site_viewer import SITE_VIEWER, enforce_site_view_request
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.services import auth_security_service

# ``auto_error=False`` so we raise our own envelope-friendly AuthError instead of
# FastAPI's default 403. The scheme is also what powers Swagger's "Authorize".
bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token")

logger = logging.getLogger(__name__)

def client_ip(request: Request | WebSocket) -> str | None:
    """Resolve forwarded IPs only across explicitly trusted proxy hops."""
    def parse(value):
        try:
            address = ip_address(value)
            return getattr(address, "ipv4_mapped", None) or address
        except ValueError:
            return None

    peer = parse(request.client.host) if request.client else None
    if peer is None:
        return None
    try:
        networks = [
            ip_network(value.strip(), strict=False)
            for value in settings.trusted_proxy_cidrs.split(",") if value.strip()
        ]
    except ValueError:
        logger.error("Invalid TRUSTED_PROXY_CIDRS; forwarded headers ignored")
        return str(peer)

    def trusted(address):
        return any(address in network for network in networks)

    header_name = (settings.client_ip_header or "").strip()
    if not header_name or not trusted(peer):
        return str(peer)

    value = (request.headers.get(header_name) or "").strip()
    if value and header_name.lower() != "x-forwarded-for":
        address = parse(value)
        if address is not None:
            return str(address)
    forwarded = request.headers.get("x-forwarded-for", "")
    address = None
    for value in reversed(forwarded.split(",")):
        address = parse(value.strip())
        if address is None:
            break
        if not trusted(address):
            return str(address)
    if address is not None:
        return str(address)
    # Never silently disable the IP limiter on malformed/missing proxy headers.
    logger.warning("Trusted proxy omitted a valid client IP; using proxy peer")
    return str(peer)


def get_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    """Decoded claims of the presented access token.

    Used by endpoints that act on the token itself (logout, refresh) rather than
    just on the authenticated user.
    """
    if credentials is None or not credentials.credentials:
        raise AuthError("未提供认证凭据")
    try:
        return decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("登录已过期，请重新登录") from exc
    except jwt.PyJWTError as exc:
        raise AuthError("无效的认证凭据") from exc


def _authenticate_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    *,
    allow_password_change: bool = False,
    request: Request | None = None,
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

    # Stateless signature validity is not enough: the token may have been logged
    # out, or the user's security context (password/role/active flag) may have
    # changed since it was minted.
    auth_security_service.assert_token_active(payload)

    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise AuthError("无效的认证凭据") from exc

    user = db.get(User, user_id)
    if user is None:
        raise AuthError("用户不存在")
    if not user.is_active:
        raise AuthError("账号已被禁用")
    require_admin_session(user.id, user.role, payload, client_ip(request) if request is not None and settings.admin_access_cidrs else None)
    if getattr(user, "must_change_password", False) and not allow_password_change:
        raise AppException("请先修改管理员设置的密码", status_code=403,
                           details={"reason": "password_change_required"})
    if request is not None:
        # RequestIdMiddleware emits this numeric identity only after successful
        # authentication. It never receives usernames, credentials or tokens.
        request.state.user_id = user.id
        if user.role == SITE_VIEWER:
            enforce_site_view_request(
                user.role, request.method, getattr(request.scope.get('route'), 'path', ''), settings.api_prefix
            )
    return user


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    return _authenticate_user(credentials, db, request=request)


def get_current_user_for_password_change(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate a user who is only completing a forced password change."""
    return _authenticate_user(credentials, db, allow_password_change=True, request=request)


# Built-in role hierarchy, highest privilege first. Custom roles created through
# the RBAC UI are deliberately *not* in this table and resolve to
# ``_CUSTOM_ROLE_LEVEL`` — a custom role can never satisfy an ``admin`` floor
# just by being named something that sorts high.
ROLE_LEVELS: dict[str, int] = {
    UserRole.ADMIN.value: 80,
    UserRole.OPERATOR.value: 50,
    UserRole.VIEWER.value: 10,
}
_CUSTOM_ROLE_LEVEL = 10


def role_level(role: str | None) -> int:
    """Privilege level of ``role``; unknown/custom roles get the lowest tier."""
    return ROLE_LEVELS.get(role or "", _CUSTOM_ROLE_LEVEL)


def _enforce_role_floor(user: User, min_role: str) -> None:
    if role_level(user.role) < role_level(min_role):
        raise PermissionDeniedError(f"该操作需要 {min_role} 角色")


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


def require_any_permission(*permissions: tuple[str, str]):
    """Authorize small shared read helpers without granting unrelated abilities."""
    def _any_guard(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        from app.services.rbac_service import RBACService
        if not any(RBACService.check_permission(db, user.id, resource, action) for resource, action in permissions):
            raise PermissionDeniedError("权限不足")
        return user
    _any_guard.rbac_any = permissions
    return _any_guard


def require_permission(
    resource: str,
    action: str,
    *,
    min_role: str | None = None,
    allow_site_viewer: bool = False,
):
    """Dependency factory enforcing an RBAC permission on the current user.

    ``min_role`` adds a *floor* on top of the permission grant: the caller must
    both hold ``resource:action`` and sit at or above that built-in role level.
    Use it on control-plane endpoints where holding the permission alone would
    be enough to escalate — e.g. anyone who can edit users could otherwise grant
    themselves ``admin``.
    """

    if allow_site_viewer and (min_role != 'admin' or resource != 'cloud_resource' or action not in {'view', 'cost'}):
        raise ValueError('只读例外仅限云资源与费用查询')

    def _guard(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        from app.services.rbac_service import RBACService

        if not RBACService.check_permission(db, user.id, resource, action):
            raise PermissionDeniedError("权限不足")
        if min_role is not None and not (allow_site_viewer and user.role == SITE_VIEWER):
            _enforce_role_floor(user, min_role)
        return user

    # Introspectable contract for tests that assert which guard sits on which
    # route. Reading this beats digging through ``__closure__``, which silently
    # breaks whenever this factory grows a parameter.
    _guard.rbac = {
        "resource": resource,
        "action": action,
        "min_role": min_role,
        "allow_site_viewer": allow_site_viewer,
    }
    return _guard
