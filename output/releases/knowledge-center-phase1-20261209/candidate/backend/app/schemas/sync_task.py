"""Sync task schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, model_validator
from app.core.secret_redaction import redact_secret_text
from app.utils.sync_messages import split_sync_messages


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
    warning_message: Optional[str] = None

    @model_validator(mode='before')
    @classmethod
    def separate_scope_notices(cls, source):
        data = dict(source) if isinstance(source, dict) else {
            key: getattr(source, key) for key in cls.model_fields if hasattr(source, key)
        }
        error, notice = split_sync_messages(data.get('error_message'))
        if error:
            error = redact_secret_text(error)
        warning = notice or data.get('warning_message')
        data['error_message'] = error
        data['warning_message'] = redact_secret_text(warning) if isinstance(warning, str) else warning
        return data
