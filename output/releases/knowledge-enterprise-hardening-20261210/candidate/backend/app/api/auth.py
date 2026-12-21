"""Authentication endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, get_current_user_for_password_change, get_token_payload
from app.core.admin_access import match_admin_factor, require_admin_network
from app.core.config import settings
from app.core.audit_change import record_audit_change
from app.core.exceptions import AppException, AuthError
from app.core.security import hash_password, verify_password
from app.database.session import get_db
from app.models.user import User
from app.models.enums import UserRole
from app.schemas.auth import ChangePasswordRequest, LoginRequest, TokenResponse
from app.schemas.common import ApiResponse, Message, ok
from app.schemas.user import UserOut
from app.services import auth_security_service, auth_service
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/auth", tags=["认证 Auth"])


def _token_response(user: User, *, admin_mfa: str | None = None) -> TokenResponse:
    return TokenResponse(
        access_token=auth_service.issue_token(user, admin_mfa=admin_mfa),
        token_type="bearer",
        expires_in=min(60, settings.jwt_access_token_expire_minutes) * 60,
        must_change_password=bool(user.must_change_password),
    )


@router.post("/login", response_model=ApiResponse[TokenResponse], summary="登录")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    # Brute-force gate first: a locked-out principal must not even get a
    # password-check timing signal.
    auth_security_service.assert_login_allowed(payload.username, ip)
    admin_mfa = None
    try:
        user = auth_service.authenticate(db, payload.username, payload.password)
        require_admin_network(user.role, ip)
        if user.role == UserRole.ADMIN.value and settings.admin_mfa_secrets_file:
            if not payload.otp:
                raise AppException("请输入管理员动态验证码", status_code=403, details={"reason": "admin_mfa_required"})
            match = match_admin_factor(user.id, payload.otp.get_secret_value())
            if match is None:
                raise AuthError("管理员验证码无效", details={"reason": "admin_mfa_required"})
            interval, admin_mfa = match
            auth_security_service.consume_admin_factor(user.id, interval)
    except AuthError:
        auth_security_service.register_login_failure(payload.username, ip)
        raise
    auth_security_service.clear_login_failures(payload.username, ip)
    return ok(_token_response(user, admin_mfa=admin_mfa))


@router.get("/me", response_model=ApiResponse[UserOut], summary="获取当前用户信息")
def me(
    current_user: User = Depends(get_current_user_for_password_change),
    db: Session = Depends(get_db),
):
    profile = UserOut.model_validate(current_user)
    return ok(
        profile.model_copy(
            update={"permissions": [] if current_user.must_change_password else RBACService.get_user_permission_codes(db, current_user)}
        )
    )


@router.post("/refresh", response_model=ApiResponse[TokenResponse], summary="刷新令牌")
def refresh(
    current_user: User = Depends(get_current_user),
    token_payload: dict = Depends(get_token_payload),
):
    """Exchange a still-valid token for a fresh one and retire the old ``jti``.

    Access tokens are deliberately short-lived; the client keeps a session alive
    by calling this before expiry. Rotating (revoking the presented token) means
    a leaked copy stops working as soon as the real client refreshes.
    """
    auth_security_service.consume_token(token_payload)
    return ok(_token_response(current_user, admin_mfa=token_payload.get("admin_mfa")))


@router.post("/change-password", response_model=ApiResponse[Message], summary="修改本人密码")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user_for_password_change),
    db: Session = Depends(get_db),
    request: Request = None,
):
    """Self-service password change: requires the current password.

    Every previously issued token for this account is invalidated, so a password
    change also evicts any session an attacker may already hold.
    """
    if not verify_password(payload.old_password, current_user.password_hash):
        raise AppException("当前密码不正确", status_code=400)
    if payload.old_password == payload.new_password:
        raise AppException("新密码不能与当前密码相同", status_code=400)

    password_hash = hash_password(payload.new_password)
    before = {"force_change_required": bool(current_user.must_change_password)}
    auth_security_service.revoke_user_tokens(current_user.id)
    current_user.password_hash = password_hash
    current_user.must_change_password = False
    db.commit()
    record_audit_change(
        request,
        entity="user_password_change",
        entity_id=current_user.id,
        before=before,
        after={
            "force_change_required": False,
            "authentication_material_rotated": True,
            "sessions_revoked": True,
        },
    )
    return ok(Message(message="密码已修改，请重新登录"))


@router.post("/logout", response_model=ApiResponse[Message], summary="退出登录")
def logout(
    current_user: User = Depends(get_current_user_for_password_change),
    token_payload: dict = Depends(get_token_payload),
):
    """Revoke the presented token server-side.

    Discarding it client-side is not enough — a copied bearer token would stay
    valid until expiry. The token's ``jti`` is deny-listed for its remaining
    lifetime.
    """
    auth_security_service.revoke_token(token_payload)
    return ok(Message(message="已退出登录"))
