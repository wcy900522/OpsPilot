"""Pydantic schemas for CI/CD and release APIs."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

PlatformType = Literal["jenkins", "gitlab", "gitlab_ci", "github", "github_actions", "argocd", "custom"]
CIStatus = Literal["active", "inactive", "disabled", "unknown"]
PipelineStatus = Literal["active", "inactive", "enabled", "disabled", "running", "success", "failed", "unknown"]
BuildStatus = Literal["queued", "running", "building", "success", "failed", "failure", "cancelled", "aborted", "unknown"]
ReleaseStatus = Literal["pending", "executing", "success", "failed", "cancelled", "rolled_back"]


class CIPlatformCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    platform_type: PlatformType
    base_url: HttpUrl
    api_token: str = Field(..., min_length=1, max_length=4096)
    webhook_secret: Optional[str] = Field(None, max_length=4096)
    remark: Optional[str] = Field(None, max_length=2000)

    @field_validator("name", "api_token", "webhook_secret", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class CIPlatformUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    platform_type: Optional[PlatformType] = None
    base_url: Optional[HttpUrl] = None
    api_token: Optional[str] = Field(None, min_length=1, max_length=4096)
    webhook_secret: Optional[str] = Field(None, max_length=4096)
    status: Optional[CIStatus] = None
    remark: Optional[str] = Field(None, max_length=2000)

    @field_validator("name", "api_token", "webhook_secret", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class CIPlatformItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    platform_type: str
    base_url: str
    status: str
    remark: Optional[str] = None
    pipeline_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class CIProjectItem(BaseModel):
    id: str
    name: str
    key: str
    url: str


class RemotePipelineItem(BaseModel):
    id: str
    name: str
    key: str
    status: str
    url: str


class PipelineCreate(BaseModel):
    ci_platform_id: int = Field(..., ge=1)
    name: str = Field(..., min_length=1, max_length=128)
    project_key: Optional[str] = Field(None, max_length=255)
    pipeline_key: str = Field(..., min_length=1, max_length=255)
    application_id: Optional[int] = Field(None, ge=1)
    environment_id: Optional[int] = Field(None, ge=1)
    default_branch: str = Field("main", min_length=1, max_length=128)

    @field_validator("name", "project_key", "pipeline_key", "default_branch", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class PipelineUpdate(BaseModel):
    ci_platform_id: Optional[int] = Field(None, ge=1)
    application_id: Optional[int] = Field(None, ge=1)
    environment_id: Optional[int] = Field(None, ge=1)
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    project_key: Optional[str] = Field(None, max_length=255)
    pipeline_key: Optional[str] = Field(None, min_length=1, max_length=255)
    default_branch: Optional[str] = Field(None, min_length=1, max_length=128)
    status: Optional[PipelineStatus] = None
    last_build_number: Optional[str] = Field(None, max_length=128)
    last_build_status: Optional[BuildStatus] = None
    last_build_time: Optional[datetime] = None

    @field_validator("name", "project_key", "pipeline_key", "default_branch", "last_build_number", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class PipelineItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: Optional[int] = None
    application_name: Optional[str] = None
    environment_id: Optional[int] = None
    environment_name: Optional[str] = None
    ci_platform_id: int
    platform_name: Optional[str] = None
    platform_type: Optional[str] = None
    name: str
    project_key: Optional[str] = None
    pipeline_key: str
    default_branch: str
    status: str
    last_build_number: Optional[str] = None
    last_build_status: Optional[str] = None
    last_build_time: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PipelineTrigger(BaseModel):
    branch: Optional[str] = Field(None, max_length=128)
    parameters: Optional[dict[str, Any]] = None

    @field_validator("branch", mode="before")
    @classmethod
    def strip_branch(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ReleaseCreate(BaseModel):
    application_id: int = Field(..., ge=1)
    environment_id: int = Field(..., ge=1)
    release_type: Optional[str] = Field(None, max_length=32)
    strategy_id: Optional[int] = Field(None, ge=1)
    pipeline_id: Optional[int] = Field(None, ge=1)
    release_notes: Optional[str] = Field(None, max_length=2000)
    version: Optional[str] = Field(None, max_length=64)
    branch: Optional[str] = Field(None, max_length=128)
    build_number: Optional[str] = Field(None, max_length=128)
    config: Optional[dict[str, Any]] = None

    @field_validator("release_type", "version", "branch", "build_number", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ReleaseUpdate(BaseModel):
    status: Optional[ReleaseStatus] = None
    approval_status: Optional[Literal["pending", "approved", "rejected"]] = None
    release_notes: Optional[str] = Field(None, max_length=2000)
    version: Optional[str] = Field(None, max_length=64)
    branch: Optional[str] = Field(None, max_length=128)
    build_number: Optional[str] = Field(None, max_length=128)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = Field(None, ge=0)
    config: Optional[dict[str, Any]] = None

    @field_validator("version", "branch", "build_number", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ReleaseReject(BaseModel):
    message: Optional[str] = Field(None, max_length=2000)


class RollbackCreate(BaseModel):
    application_id: int = Field(..., ge=1)
    environment_id: Optional[int] = Field(None, ge=1)
    target_release_id: Optional[int] = Field(None, ge=1)
    to_version: Optional[str] = Field(None, min_length=1, max_length=64)
    reason: Optional[str] = Field(None, max_length=2000)


class RollbackCandidateItem(BaseModel):
    id: int
    application_id: int
    application_name: Optional[str] = None
    environment_id: int
    environment_name: Optional[str] = None
    pipeline_id: Optional[int] = None
    pipeline_name: Optional[str] = None
    version: Optional[str] = None
    build_number: Optional[str] = None
    branch: Optional[str] = None
    status: str
    rollback_status: str = "none"
    creator_name: Optional[str] = None
    release_notes: Optional[str] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    is_current: bool = False
    current_release_id: Optional[int] = None
    current_version: Optional[str] = None


class PipelineBuildItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pipeline_id: int
    build_number: str
    status: str
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    commit_message: Optional[str] = None
    triggered_by: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    log_url: Optional[str] = None
    release_id: Optional[int] = None


class PipelineTriggerResult(BaseModel):
    pipeline: PipelineItem
    build: PipelineBuildItem
    release_id: Optional[int] = None


class BuildLogData(BaseModel):
    pipeline_id: int
    build_id: int
    build_number: str
    log: str


class ReleaseHistoryItem(BaseModel):
    id: int
    action: str
    actor_id: Optional[int] = None
    status: Optional[str] = None
    message: Optional[str] = None
    details: Optional[dict[str, Any]] = None
    created_at: Optional[datetime] = None


class ReleaseApprovalStepItem(BaseModel):
    index: int
    name: str
    role: str | None = None
    approver: str | None = None
    status: str = "pending"
    comment: str | None = None
    decided_at: datetime | None = None


class ReleaseApprovalFlowItem(BaseModel):
    enabled: bool = False
    strategy_id: int | None = None
    strategy_name: str | None = None
    step_count: int = 0
    current_step: int = 0
    next_step_name: str | None = None
    steps: list[ReleaseApprovalStepItem] = Field(default_factory=list)


class ReleaseItem(BaseModel):
    id: int
    application_id: int
    application_name: Optional[str] = None
    environment_id: int
    environment_name: Optional[str] = None
    pipeline_id: Optional[int] = None
    pipeline_name: Optional[str] = None
    release_type: Optional[str] = None
    status: str
    approval_status: str
    rollback_status: str = "none"
    created_by: int
    creator_name: Optional[str] = None
    approved_by: Optional[int] = None
    version: Optional[str] = None
    branch: Optional[str] = None
    build_number: Optional[str] = None
    release_notes: Optional[str] = None
    config: Optional[dict[str, Any]] = None
    approval_flow: Optional[ReleaseApprovalFlowItem] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ReleaseDetailItem(ReleaseItem):
    history: list[ReleaseHistoryItem] = Field(default_factory=list)


class RollbackItem(BaseModel):
    id: int
    release_id: int
    source_release_id: Optional[int] = None
    target_release_id: Optional[int] = None
    application_id: int
    application_name: Optional[str] = None
    environment_id: int
    environment_name: Optional[str] = None
    pipeline_id: Optional[int] = None
    pipeline_name: Optional[str] = None
    from_version: Optional[str] = None
    to_version: Optional[str] = None
    status: Optional[str] = None
    approval_status: Optional[str] = None
    reason: Optional[str] = None
    created_by: Optional[int] = None
    creator_name: Optional[str] = None
    created_at: Optional[datetime] = None


class ReleaseStatsSummary(BaseModel):
    total_releases: int = 0
    today_count: int = 0
    week_count: int = 0
    success_count: int = 0
    failed_count: int = 0
    running_count: int = 0
    rollback_count: int = 0
    success_rate: float = 0
    avg_duration_seconds: float = 0


class ReleaseTrendPoint(BaseModel):
    date: str
    total: int = 0
    success: int = 0
    failed: int = 0


class ReleaseStatusDistribution(BaseModel):
    status: str
    count: int


class ReleaseTopItem(BaseModel):
    id: Optional[int] = None
    name: str
    count: int


class ReleaseStatisticsData(BaseModel):
    summary: ReleaseStatsSummary
    trend: list[ReleaseTrendPoint] = Field(default_factory=list)
    status_distribution: list[ReleaseStatusDistribution] = Field(default_factory=list)
    top_applications: list[ReleaseTopItem] = Field(default_factory=list)
    top_pipelines: list[ReleaseTopItem] = Field(default_factory=list)
    recent_releases: list[ReleaseItem] = Field(default_factory=list)


class CIWebhookEvent(BaseModel):
    project_key: Optional[str] = Field(None, max_length=255)
    pipeline_key: Optional[str] = Field(None, max_length=255)
    build_number: str = Field(..., min_length=1, max_length=128)
    status: BuildStatus
    branch: Optional[str] = Field(None, max_length=128)
    commit_sha: Optional[str] = Field(None, max_length=128)
    commit_message: Optional[str] = Field(None, max_length=2000)
    triggered_by: Optional[str] = Field(None, max_length=128)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = Field(None, ge=0)
    log_url: Optional[str] = Field(None, max_length=255)
