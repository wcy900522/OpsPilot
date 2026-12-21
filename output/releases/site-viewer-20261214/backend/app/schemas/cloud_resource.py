"""Cloud resource schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.secret_redaction import redact_secret_fields


class ResourceApplicationReference(BaseModel):
    id: int
    name: str
    code: str


class CloudResourceBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    cloud_type: str
    resource_type: str
    instance_id: str
    instance_name: Optional[str] = None
    region: Optional[str] = None
    zone: Optional[str] = None
    status: Optional[str] = None
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None
    tags: Optional[dict[str, Any]] = None
    created_time: Optional[datetime] = None
    first_seen_at: datetime
    sync_time: datetime
    inventory_state: str = "active"
    missing_since: Optional[datetime] = None

    @field_validator("cloud_type", mode="before")
    @classmethod
    def normalize_cloud_type(cls, value: Any) -> Any:
        return value.lower() if isinstance(value, str) else value

    @field_validator("resource_type", mode="before")
    @classmethod
    def normalize_resource_type(cls, value: Any) -> Any:
        return value.upper() if isinstance(value, str) else value

    _redact_tags = field_validator("tags", mode="before")(redact_secret_fields)


class CloudResourceListItem(CloudResourceBase):
    """List view: enriched with the owning account name (no raw payload)."""

    account_name: Optional[str] = None


class CloudResourceDetail(CloudResourceBase):
    """Detail view: includes provider metadata with credential fields removed."""

    account_name: Optional[str] = None
    raw_data: Optional[dict[str, Any]] = None

    _redact_raw_data = field_validator("raw_data", mode="before")(redact_secret_fields)
