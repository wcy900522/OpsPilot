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
from typing import Annotated, Any, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.models.enums import CloudType


def _validate_credential(value: SecretStr) -> SecretStr:
    plaintext = value.get_secret_value().strip()
    if plaintext.startswith("enc:"):
        raise ValueError("请填写云厂商提供的密钥")
    return SecretStr(plaintext)


CloudCredential = Annotated[SecretStr, Field(max_length=512), AfterValidator(_validate_credential)]


class CloudAccountBase(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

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
    access_key: CloudCredential
    secret_key: CloudCredential

    @field_validator("access_key", "secret_key")
    @classmethod
    def _not_blank(cls, v: SecretStr) -> SecretStr:
        if not v.get_secret_value():
            raise ValueError("must not be blank")
        return v


class CloudAccountUpdate(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    name: Optional[str] = Field(None, min_length=1, max_length=128)
    remark: Optional[str] = Field(None, max_length=512)
    # Optional credential rotation: leave blank to keep existing values.
    access_key: CloudCredential | None = None
    secret_key: CloudCredential | None = None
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
    last_sync_status: Optional[str] = None
    last_sync_time: Optional[datetime] = None
    last_sync_resource_count: Optional[int] = None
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
