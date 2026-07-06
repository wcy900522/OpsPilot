"""User management API endpoints used by the system user page."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.exceptions import AppException
from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.role import Role
from app.models.user import User

router = APIRouter(prefix="/users", tags=["用户管理"])


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name or "",
        "email": user.email or "",
        "role": user.role,
        "status": "active" if user.is_active else "inactive",
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
    }


def _valid_role_codes(db: Session) -> set[str]:
    """Roles accepted for a user: built-in enum values plus any custom roles."""
    codes = {item.value for item in UserRole}
    codes.update(db.scalars(select(Role.code)).all())
    return codes


@router.get("/", summary="用户列表")
async def list_users(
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
async def create_user(
    body: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "create")),
):
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    role = body.get("role") or UserRole.VIEWER.value

    if not username:
        raise AppException("用户名不能为空", status_code=400)
    if not password:
        raise AppException("密码不能为空", status_code=400)
    if role not in _valid_role_codes(db):
        raise AppException("角色不存在", status_code=404)
    if db.scalar(select(User).where(User.username == username)):
        raise AppException("用户名已存在", status_code=409)

    user = User(
        username=username,
        password_hash=hash_password(password),
        full_name=(body.get("full_name") or "").strip() or None,
        email=(body.get("email") or "").strip() or None,
        role=role,
        is_active=(body.get("status") or "active") != "inactive",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"code": 0, "message": "创建成功", "data": _serialize_user(user)}


@router.get("/{user_id}", summary="用户详情")
async def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "read")),
):
    user = db.get(User, user_id)
    if not user:
        raise AppException("用户不存在", status_code=404)
    return {"code": 0, "message": "ok", "data": _serialize_user(user)}


@router.put("/{user_id}", summary="更新用户")
async def update_user(
    user_id: int,
    body: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "update")),
):
    user = db.get(User, user_id)
    if not user:
        raise AppException("用户不存在", status_code=404)

    old_role = user.role
    new_role = user.role
    if body.get("password"):
        user.password_hash = hash_password(body["password"])
    if "full_name" in body:
        user.full_name = (body.get("full_name") or "").strip() or None
    if "email" in body:
        user.email = (body.get("email") or "").strip() or None
    if "role" in body:
        role = (body.get("role") or "").strip()
        if role not in _valid_role_codes(db):
            raise AppException("角色不存在", status_code=404)
        new_role = role

    # Resolve the desired active state (accept both ``status`` and ``is_active``).
    desired_active = user.is_active
    if body.get("status") in {"active", "inactive"}:
        desired_active = body["status"] == "active"
    if "is_active" in body:
        desired_active = bool(body["is_active"])

    # Guard rails: never let an admin lock themselves out or disable the last admin.
    if desired_active != user.is_active and not desired_active:
        if user.id == current_user.id:
            raise AppException("不能禁用当前登录账号", status_code=400)
        if old_role == UserRole.ADMIN.value and _active_admin_count(db) <= 1:
            raise AppException("必须保留至少一个启用的管理员", status_code=400)
    if (
        old_role == UserRole.ADMIN.value
        and new_role != UserRole.ADMIN.value
        and user.is_active
        and _active_admin_count(db) <= 1
    ):
        raise AppException("必须保留至少一个管理员", status_code=400)
    user.role = new_role
    user.is_active = desired_active

    db.commit()
    db.refresh(user)
    return {"code": 0, "message": "更新成功", "data": _serialize_user(user)}


@router.delete("/{user_id}", summary="删除用户")
async def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "delete")),
):
    user = db.get(User, user_id)
    if not user:
        raise AppException("用户不存在", status_code=404)
    if user.id == current_user.id:
        raise AppException("不能删除当前登录账号", status_code=400)
    if user.role == UserRole.ADMIN.value and _active_admin_count(db) <= 1:
        raise AppException("必须保留至少一个管理员", status_code=400)
    db.delete(user)
    db.commit()
    return {"code": 0, "message": "删除成功", "data": None}


@router.get("/{user_id}/roles", summary="用户角色")
async def get_user_roles(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "read")),
):
    user = db.get(User, user_id)
    if not user:
        raise AppException("用户不存在", status_code=404)
    return {"code": 0, "message": "ok", "data": [user.role]}


@router.put("/{user_id}/role", summary="设置用户角色")
async def set_user_role(
    user_id: int,
    body: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("user", "update")),
):
    user = db.get(User, user_id)
    if not user:
        raise AppException("用户不存在", status_code=404)

    role = (body.get("role") or "").strip()
    if role not in _valid_role_codes(db):
        raise AppException("角色不存在", status_code=404)

    # Prevent demoting the last admin away from the admin role.
    if (
        user.role == UserRole.ADMIN.value
        and role != UserRole.ADMIN.value
        and _active_admin_count(db) <= 1
    ):
        raise AppException("必须保留至少一个管理员", status_code=400)

    user.role = role
    db.commit()
    db.refresh(user)
    return {"code": 0, "message": "角色已更新", "data": _serialize_user(user)}


def _active_admin_count(db: Session) -> int:
    return db.scalar(
        select(func.count(User.id)).where(
            User.role == UserRole.ADMIN.value, User.is_active.is_(True)
        )
    ) or 0
