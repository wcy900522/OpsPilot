"""Sync task schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class SyncTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    account_name: Optional[str] = None
    cloud_type: Optional[str] = None
    trigger_type: str
    status: str
    start_time: datetime
    end_time: Optional[datetime] = None
    resource_count: int
    success_count: int
    failed_count: int
    error_message: Optional[str] = None
