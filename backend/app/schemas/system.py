"""Strict request models for system-management APIs."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _DictionaryFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(None, min_length=1, max_length=128)
    key: str | None = Field(None, min_length=1, max_length=128)
    value: str | None = Field(None, max_length=65535)
    sort: int | None = Field(None, ge=-1_000_000, le=1_000_000)
    description: str | None = Field(None, max_length=512)
    enabled: bool | None = None

    @field_validator("name", "key", mode="before")
    @classmethod
    def require_non_blank_identifier(cls, value: Any) -> Any:
        if value is None:
            return value
        if not isinstance(value, str) or not value.strip():
            raise ValueError("不能为空")
        return value.strip()


class DictionaryCreate(_DictionaryFields):
    name: str = Field(..., min_length=1, max_length=128)
    key: str = Field(..., min_length=1, max_length=128)
    sort: int = Field(default=0, ge=-1_000_000, le=1_000_000)
    enabled: bool = True


class DictionaryUpdate(_DictionaryFields):
    pass
