"""Cloud account schemas.

The API uses a unified credential pair regardless of vendor:

* ``access_key`` -> Aliyun *AccessKey ID*  / Tencent *SecretId*
* ``secret_key`` -> Aliyun *AccessKey Secret* / Tencent *SecretKey*

New providers can additionally store non-secret project/region context in
``provider_config`` without changing the existing credential fields.

The frontend simply relabels these fields based on the selected ``cloud_type``.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CloudType


class CloudAccountBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    cloud_type: CloudType
    remark: Optional[str] = Field(None, max_length=512)
    provider_config: Optional[dict[str, Any]] = None

    @field_validator("provider_config", mode="before")
    @classmethod
    def _remove_region_binding(cls, value):
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        normalized.pop("regions", None)
        normalized.pop("region_id", None)
        return normalized


class CloudAccountCreate(CloudAccountBase):
    access_key: str = Field(..., min_length=1, max_length=512)
    secret_key: str = Field(..., min_length=1, max_length=512)

    @field_validator("access_key", "secret_key")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("must not be blank")
        return v.strip()


class CloudAccountUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    remark: Optional[str] = Field(None, max_length=512)
    # Optional credential rotation: leave blank to keep existing values.
    access_key: Optional[str] = Field(None, max_length=512)
    secret_key: Optional[str] = Field(None, max_length=512)
    provider_config: Optional[dict[str, Any]] = None

    @field_validator("provider_config", mode="before")
    @classmethod
    def _remove_region_binding(cls, value):
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        normalized.pop("regions", None)
        normalized.pop("region_id", None)
        return normalized


class CloudAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    cloud_type: str
    status: str
    remark: Optional[str] = None
    # Masked, never the raw secret.
    access_key_masked: str = ""
    resource_count: int = 0
    provider_config: Optional[dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime


class TestConnectionResult(BaseModel):
    success: bool
    message: str
    latency_ms: Optional[int] = None


class SyncTriggerResult(BaseModel):
    task_id: int
    account_id: int
    status: str
    message: str
