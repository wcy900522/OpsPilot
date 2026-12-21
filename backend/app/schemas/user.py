"""User schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.auth import StrongPassword


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str | None = None
    email: str | None = None
    role: str
    is_active: bool
    must_change_password: bool = False
    created_at: datetime
    permissions: list[str] = []


# --------------------------------------------------------------------------- #
# User-management request bodies
#
# These endpoints used to accept a bare ``dict``, which meant no type checking,
# no length limits and no way for the OpenAPI schema to describe them. Role
# changes are intentionally *not* part of ``UserUpdate``: they go through the
# dedicated, admin-only ``PUT /users/{id}/role`` endpoint so privilege changes
# have exactly one audited entry point.
# --------------------------------------------------------------------------- #
_USERNAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$"


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., pattern=_USERNAME_PATTERN)
    password: StrongPassword
    full_name: str | None = Field(None, max_length=128)
    email: EmailStr | None = None
    # Defaults to the least-privileged role: creating a user must never be an
    # implicit way to mint an administrator.
    role: str = Field("viewer", min_length=1, max_length=64)
    status: Literal["active", "inactive"] = "active"


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(None, max_length=128)
    email: EmailStr | None = None
    status: Literal["active", "inactive"] | None = None
    is_active: bool | None = None


class UserRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str = Field(..., min_length=1, max_length=64)


class UserPasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["active", "inactive"]
