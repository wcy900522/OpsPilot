"""Authentication service: credential verification and user lookup."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthError
from app.core.security import create_access_token, verify_password
from app.models.user import User


def authenticate(db: Session, username: str, password: str) -> User:
    user = db.execute(
        select(User).where(User.username == username)
    ).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise AuthError("用户名或密码错误")
    if not user.is_active:
        raise AuthError("账号已被禁用")
    return user


def issue_token(user: User, *, admin_mfa: str | None = None) -> str:
    return create_access_token(
        user.id,
        extra_claims={
            "username": user.username,
            "role": user.role,
            "must_change_password": bool(user.must_change_password),
            "admin_mfa": admin_mfa,
        },
    )


def get_user(db: Session, user_id: int) -> Optional[User]:
    return db.get(User, user_id)
