"""User management API endpoints used by the system user page.

Privilege-changing operations are deliberately split out of the generic update
endpoint: role assignment and password reset each have their own admin-gated
route. Holding ``user:update`` is therefore no longer enough to mint an
administrator or take over another account, which is what made the previous
single ``PUT /users/{id}`` a privilege-escalation path.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_user_for_password_change, get_db, require_permission, role_level
from app.core.exceptions import AppException
from app.core.password_policy import generate_temporary_password
from app.core.audit_change import record_audit_change
from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.role import Role
from app.models.user import User
from app.schemas.user import (
    UserCreate,
    UserPasswordReset,
    UserRoleUpdate,
    UserStatusUpdate,
    UserUpdate,
)
from app.schemas.auth import ChangePasswordRequest
from app.schemas.common import ApiResponse, Message
from app.services import auth_security_service
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/users", tags=["用户管理"])


@router.post("/me/change-password", response_model=ApiResponse[Message], summary="修改本人密码")
def change_own_password(
    body: ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_for_password_change),
):
    from app.api.auth import change_password

    return change_password(body, current_user, db, request)


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name or "",
        "email": user.email or "",
        "role": user.role,
        "status": "active" if user.is_active else "inactive",
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
    }


def _audit_user_snapshot(user: User) -> dict:
    """Allowlisted state for security-sensitive user-management audits."""
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name or "",
        "email": user.email or "",
        "role": user.role,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
    }


def _valid_role_codes(db: Session) -> set[str]:
    """Roles accepted for a user: built-in enum values plus any custom roles."""
    codes = {item.value for item in UserRole}
    codes.update(db.scalars(select(Role.code)).all())
    return codes


def _assert_role_assignable(db: Session, actor: User, role: str) -> None:
    """Reject unknown roles and any assignment above the actor's own level.

    Without the level check, a caller holding ``user:create``/``user:update``
    could hand out a role more powerful than their own — self-escalation by
    proxy.
    """
    if role not in _valid_role_codes(db):
        raise AppException("角色不存在", status_code=404)
    if role_level(role) > role_level(actor.role):
        raise AppException("不能授予高于自身权限等级的角色", status_code=403)


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if not user:
        raise AppException("用户不存在", status_code=404)
    return user


@router.get("/", summary="用户列表")
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "read")),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    username: str | None = Query(None),
    email: str | None = Query(None),
    status: str | None = Query(None),
):
    query = select(User)
    count_query = select(func.count(User.id))

    if username:
        condition = User.username.ilike(f"%{username}%")
        query = query.where(condition)
        count_query = count_query.where(condition)
    if email:
        condition = User.email.ilike(f"%{email}%")
        query = query.where(condition)
        count_query = count_query.where(condition)
    if status in {"active", "inactive"}:
        is_active = status == "active"
        query = query.where(User.is_active == is_active)
        count_query = count_query.where(User.is_active == is_active)

    total = db.scalar(count_query) or 0
    users = db.scalars(query.order_by(User.id).offset(skip).limit(limit)).all()
    return {
        "code": 0,
        "message": "ok",
        "data": {"total": total, "items": [_serialize_user(user) for user in users]},
    }


@router.post("/", summary="创建用户")
def create_user(
    body: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "create")),
    request: Request = None,
):
    _assert_role_assignable(db, current_user, body.role)
    if db.scalar(select(User).where(User.username == body.username)):
        raise AppException("用户名已存在", status_code=409)

    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        full_name=(body.full_name or "").strip() or None,
        email=str(body.email) if body.email else None,
        role=body.role,
        is_active=body.status == "active",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    record_audit_change(
        request, entity="user", entity_id=user.id, before=None, after=_audit_user_snapshot(user)
    )
    return {"code": 0, "message": "创建成功", "data": _serialize_user(user)}


@router.get("/{user_id}", summary="用户详情")
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "read")),
):
    return {"code": 0, "message": "ok", "data": _serialize_user(_get_user_or_404(db, user_id))}


@router.put("/{user_id}", summary="更新用户")
def update_user(
    user_id: int,
    body: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "update")),
    request: Request = None,
):
    """Update profile fields and the enabled flag.

    Roles and passwords are *not* accepted here — see ``PUT /{id}/role`` and
    ``POST /{id}/reset-password``.
    """
    user = _get_user_or_404(db, user_id)
    before = _audit_user_snapshot(user)

    if role_level(user.role) > role_level(current_user.role):
        raise AppException("不能修改权限等级高于自身的用户", status_code=403)

    # Resolve the desired active state (accept both ``status`` and ``is_active``).
    desired_active = user.is_active
    if body.status is not None:
        desired_active = body.status == "active"
    if body.is_active is not None:
        desired_active = body.is_active

    if desired_active != user.is_active and not RBACService.check_permission(
        db, current_user.id, "user", "disable"
    ):
        raise AppException("启停账号需要 user:disable 权限", status_code=403)

    # Guard rails: never let an admin lock themselves out or disable the last admin.
    if desired_active != user.is_active and not desired_active:
        if user.id == current_user.id:
            raise AppException("不能禁用当前登录账号", status_code=400)
        if user.role == UserRole.ADMIN.value and _active_admin_count(db) <= 1:
            raise AppException("必须保留至少一个启用的管理员", status_code=400)

    became_inactive = user.is_active and not desired_active
    if became_inactive:
        auth_security_service.revoke_user_tokens(user.id)
    if body.full_name is not None:
        user.full_name = body.full_name.strip() or None
    if body.email is not None:
        user.email = str(body.email)
    user.is_active = desired_active
    db.commit()
    db.refresh(user)
    record_audit_change(
        request, entity="user", entity_id=user.id, before=before, after=_audit_user_snapshot(user)
    )
    return {"code": 0, "message": "更新成功", "data": _serialize_user(user)}


@router.post("/{user_id}/reset-password", summary="重置用户密码")
def reset_user_password(
    user_id: int,
    body: UserPasswordReset,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "reset_password", min_role="admin")),
    request: Request = None,
):
    """Administrative password reset.

    Admin-only: setting another user's password is an account takeover, so the
    coarse ``user:update`` permission is not sufficient. Every session held by
    the target is invalidated.
    """
    user = _get_user_or_404(db, user_id)
    before = {
        "id": user.id,
        "username": user.username,
        "must_change_password": user.must_change_password,
        "password_state": "set",
    }
    if user.id == current_user.id:
        raise AppException("请通过本人改密接口提供旧密码", status_code=400)
    if role_level(user.role) > role_level(current_user.role):
        raise AppException("不能重置权限等级高于自身的用户", status_code=403)
    temporary_password = generate_temporary_password()
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    password_hash = hash_password(temporary_password)
    auth_security_service.revoke_user_tokens(user.id)
    user.password_hash = password_hash
    user.must_change_password = True
    db.commit()
    record_audit_change(
        request,
        entity="user_password",
        entity_id=user.id,
        before=before,
        after={**before, "must_change_password": True, "password_state": "rotated"},
    )
    return {
        "code": 0,
        "message": "已生成一次性临时密码，该用户下次登录必须修改密码",
        "data": {"temporary_password": temporary_password},
    }


@router.put("/{user_id}/status", summary="启停用户账号")
def set_user_status(
    user_id: int,
    body: UserStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "disable")),
    request: Request = None,
):
    return update_user(user_id, UserUpdate(status=body.status), db, current_user, request=request)


@router.delete("/{user_id}", summary="删除用户")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "delete")),
    request: Request = None,
):
    user = _get_user_or_404(db, user_id)
    before = _audit_user_snapshot(user)
    if user.id == current_user.id:
        raise AppException("不能删除当前登录账号", status_code=400)
    if role_level(user.role) > role_level(current_user.role):
        raise AppException("不能删除权限等级高于自身的用户", status_code=403)
    if user.role == UserRole.ADMIN.value and _active_admin_count(db) <= 1:
        raise AppException("必须保留至少一个管理员", status_code=400)
    deleted_id = user.id
    auth_security_service.revoke_user_tokens(deleted_id)
    db.delete(user)
    db.commit()
    record_audit_change(
        request, entity="user", entity_id=deleted_id, before=before, after={"deleted": True}
    )
    return {"code": 0, "message": "删除成功", "data": None}


@router.get("/{user_id}/roles", summary="用户角色")
def get_user_roles(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "read")),
):
    return {"code": 0, "message": "ok", "data": [_get_user_or_404(db, user_id).role]}


@router.put("/{user_id}/role", summary="设置用户角色")
def set_user_role(
    user_id: int,
    body: UserRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "assign_role", min_role="admin")),
    request: Request = None,
):
    """Change a user's role. Admin-only, and never on yourself.

    Self-assignment is blocked outright: the only legitimate reason to change
    your own role is a demotion, and allowing the operation at all turns
    ``user:update`` into a self-promotion primitive.
    """
    user = _get_user_or_404(db, user_id)
    before = _audit_user_snapshot(user)
    if user.id == current_user.id:
        raise AppException("不能修改当前登录账号的角色", status_code=400)

    _assert_role_assignable(db, current_user, body.role)
    if role_level(user.role) > role_level(current_user.role):
        raise AppException("不能修改权限等级高于自身的用户", status_code=403)

    # Prevent demoting the last admin away from the admin role.
    if (
        user.role == UserRole.ADMIN.value
        and body.role != UserRole.ADMIN.value
        and user.is_active
        and _active_admin_count(db) <= 1
    ):
        raise AppException("必须保留至少一个管理员", status_code=400)

    changed = user.role != body.role
    if changed:
        auth_security_service.revoke_user_tokens(user.id)
    user.role = body.role
    db.commit()
    db.refresh(user)
    record_audit_change(
        request, entity="user", entity_id=user.id, before=before, after=_audit_user_snapshot(user)
    )
    return {"code": 0, "message": "角色已更新", "data": _serialize_user(user)}


def _active_admin_count(db: Session) -> int:
    # Serialize changes to the admin set so concurrent requests cannot each
    # remove an admin after both observed the same count of two.
    return len(db.scalars(
        select(User.id).where(
            User.role == UserRole.ADMIN.value, User.is_active.is_(True)
        ).order_by(User.id).with_for_update()
    ).all())
