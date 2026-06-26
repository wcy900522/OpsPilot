"""Cloud resource schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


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
    sync_time: datetime


class CloudResourceListItem(CloudResourceBase):
    """List view: enriched with the owning account name (no raw payload)."""

    account_name: Optional[str] = None


class CloudResourceDetail(CloudResourceBase):
    """Detail view: includes the verbatim provider payload."""

    account_name: Optional[str] = None
    raw_data: Optional[dict[str, Any]] = None
