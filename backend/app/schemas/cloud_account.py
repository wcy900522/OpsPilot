"""Cloud account schemas.

The API uses a unified credential pair regardless of vendor:

* ``access_key`` -> Aliyun *AccessKey ID*  / Tencent *SecretId*
* ``secret_key`` -> Aliyun *AccessKey Secret* / Tencent *SecretKey*

The frontend simply relabels these fields based on the selected ``cloud_type``.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CloudType


class CloudAccountBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    cloud_type: CloudType
    remark: Optional[str] = Field(None, max_length=512)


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
