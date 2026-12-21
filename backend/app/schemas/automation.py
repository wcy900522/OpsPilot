"""Schemas for Automation Center APIs."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


ScriptType = Literal["shell", "python", "powershell", "ansible", "bash", "cmd", "sql", "kubernetes_job"]


class ScriptCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    script_type: ScriptType
    description: str | None = None
    content: str = Field(..., min_length=1)
    version: str = Field("1.0.0", max_length=64)
    risk_level: Literal["low", "normal", "high", "critical"] = "normal"
    tags: dict[str, Any] | None = None
    status: str = Field("active", max_length=32)


class ScriptUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    description: str | None = None
    content: str | None = Field(None, min_length=1)
    version: str | None = Field(None, max_length=64)
    risk_level: Literal["low", "normal", "high", "critical"] | None = None
    tags: dict[str, Any] | None = None
    status: str | None = Field(None, max_length=32)


class ScriptOut(BaseModel):
    id: int
    name: str
    script_type: str
    description: str | None
    content: str
    version: str
    risk_level: str
    tags: dict[str, Any] | None
    status: str
    created_by: int | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TargetScope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource_ids: list[int] | None = Field(None, max_length=10000)
    application_id: int | None = None
    environment_id: int | None = None
    cluster_id: int | None = None
    tags: dict[str, Any] | None = None


class JobCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    job_type: str = Field("script", max_length=32)
    script_id: int | None = None
    template_id: int | None = None
    target_scope: TargetScope
    parameters: dict[str, Any] | None = None
    strategy: Literal["serial", "parallel", "batch", "rolling"] = "parallel"
    batch_size: int | None = Field(None, ge=1, le=1000)
    timeout_seconds: int = Field(600, ge=1, le=86400)
    retry_count: int = Field(0, ge=0, le=10)
    require_approval: bool = False
    status: str = Field("draft", max_length=32)


class JobUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    script_id: int | None = None
    template_id: int | None = None
    target_scope: TargetScope | None = None
    parameters: dict[str, Any] | None = None
    strategy: str | None = Field(None, max_length=32)
    batch_size: int | None = Field(None, ge=1, le=1000)
    timeout_seconds: int | None = Field(None, ge=1, le=86400)
    retry_count: int | None = Field(None, ge=0, le=10)
    require_approval: bool | None = None
    status: str | None = Field(None, max_length=32)


class JobOut(BaseModel):
    id: int
    name: str
    job_type: str
    script_id: int | None
    template_id: int | None
    target_scope: dict[str, Any]
    parameters: dict[str, Any] | None
    strategy: str
    batch_size: int | None
    timeout_seconds: int
    retry_count: int
    require_approval: bool
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ScheduleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    job_id: int = Field(..., ge=1)
    cron_expr: str = Field(..., min_length=9, max_length=128)
    timezone: str = Field("Asia/Shanghai", min_length=1, max_length=64)
    enabled: bool = True


class ScheduleUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    job_id: int | None = Field(None, ge=1)
    cron_expr: str | None = Field(None, min_length=9, max_length=128)
    timezone: str | None = Field(None, min_length=1, max_length=64)
    enabled: bool | None = None


class ScheduleOut(BaseModel):
    id: int
    name: str
    job_id: int
    job_name: str | None = None
    cron_expr: str
    timezone: str
    enabled: bool
    next_run_at: datetime | None
    last_run_at: datetime | None
    created_by: int | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExecuteRequest(BaseModel):
    script_id: int | None = None
    job_id: int | None = None
    target_scope: TargetScope | None = None
    parameters: dict[str, Any] | None = None
    strategy: Literal["serial", "parallel", "batch", "rolling"] = "parallel"
    timeout_seconds: int = Field(600, ge=1, le=86400)


class ExecutionOut(BaseModel):
    id: int
    execution_id: str
    job_id: int | None
    script_id: int | None
    triggered_by: int | None
    trigger_type: str
    target_scope: dict[str, Any]
    resolved_targets: list[dict[str, Any]] | None
    parameters: dict[str, Any] | None
    strategy: str
    status: str
    started_at: datetime | None
    ended_at: datetime | None
    duration_ms: int | None
    exit_code: int | None
    error_message: str | None
    approval_status: str
    approved_by: int | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExecutionApprovalRequest(BaseModel):
    approved: bool
    comment: str | None = Field(None, max_length=1024)


class AutomationLogOut(BaseModel):
    id: int
    execution_id: int
    target_id: int | None
    stream: str
    content: str
    exit_code: int | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    template_type: str = Field(..., max_length=32)
    description: str | None = None
    config: dict[str, Any]
    enabled: bool = True


class TemplateInstantiate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=1, max_length=128)
    script_id: int | None = Field(None, ge=1)
    target_scope: TargetScope | None = None
    parameters: dict[str, Any] | None = None
    strategy: Literal["serial", "parallel", "batch", "rolling"] | None = None
    batch_size: int | None = Field(None, ge=1, le=1000)
    timeout_seconds: int | None = Field(None, ge=1, le=86400)
    retry_count: int | None = Field(None, ge=0, le=10)
    require_approval: bool | None = None


class TemplateUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    template_type: str | None = Field(None, min_length=1, max_length=32)
    description: str | None = None
    config: dict[str, Any] | None = None
    enabled: bool | None = None


class TemplateOut(BaseModel):
    id: int
    name: str
    template_type: str
    description: str | None
    config: dict[str, Any]
    enabled: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
