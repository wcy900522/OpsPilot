"""Authentication endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.common import ApiResponse, Message, ok
from app.schemas.user import UserOut
from app.services import auth_service
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/auth", tags=["认证 Auth"])


@router.post("/login", response_model=ApiResponse[TokenResponse], summary="登录")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = auth_service.authenticate(db, payload.username, payload.password)
    token = auth_service.issue_token(user)
    return ok(
        TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=settings.jwt_access_token_expire_minutes * 60,
        )
    )


@router.get("/me", response_model=ApiResponse[UserOut], summary="获取当前用户信息")
def me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = UserOut.model_validate(current_user)
    return ok(
        profile.model_copy(
            update={"permissions": RBACService.get_user_permission_codes(db, current_user)}
        )
    )


@router.post("/logout", response_model=ApiResponse[Message], summary="退出登录")
def logout(current_user: User = Depends(get_current_user)):
    # JWT is stateless: logout is performed client-side by discarding the token.
    # The endpoint exists for auditing and a clean client contract.
    return ok(Message(message="已退出登录"))
