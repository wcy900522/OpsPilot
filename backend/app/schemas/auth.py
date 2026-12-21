"""Authentication schemas."""
from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, SecretStr

from app.core.password_policy import MAX_BYTES, validate_password_strength


def _strong(password: str) -> str:
    validate_password_strength(password)
    return password


#: A password that has passed :func:`validate_password_strength`. Reused by the
#: user-management schemas so every set-password path shares one policy.
StrongPassword = Annotated[
    str,
    Field(min_length=1, max_length=MAX_BYTES),
    AfterValidator(_strong),
]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64, examples=["admin"])
    password: str = Field(..., min_length=1, max_length=128, examples=["********"])
    otp: SecretStr | None = Field(None, max_length=6)


class TokenResponse(BaseModel):
    access_token: str
    must_change_password: bool = False
    token_type: str = "bearer"
    expires_in: int = Field(..., description="token lifetime in seconds")


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: StrongPassword
