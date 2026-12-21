"""Strict request models for role and permission administration."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator


class _StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RoleCreate(_StrictRequest):
    name: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=1, max_length=128)
    description: str | None = None

    @field_validator("name", "code", mode="before")
    @classmethod
    def trim_identifiers(cls, value):
        return value.strip() if isinstance(value, str) else value


class RoleUpdate(_StrictRequest):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class RolePermissionSet(_StrictRequest):
    permission_ids: list[StrictInt] = Field(max_length=1000)


class PermissionCreate(_StrictRequest):
    name: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=1, max_length=128)
    resource: str | None = Field(default=None, max_length=128)
    action: str | None = Field(default=None, max_length=32)
    scope: str | None = Field(default=None, max_length=32)
    description: str | None = None

    @field_validator("name", "code", mode="before")
    @classmethod
    def trim_identifiers(cls, value):
        return value.strip() if isinstance(value, str) else value
