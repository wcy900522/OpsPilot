"""Pydantic schemas for the Application Center."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.utils.name_matching import normalize_application_tags

ApplicationStatus = Literal["active", "inactive", "archived"]
EnvironmentType = Literal["dev", "test", "uat", "pre", "prod", "dr", "custom"]
EnvironmentStatus = Literal["active", "inactive", "archived"]
ReleaseStatus = Literal["pending", "executing", "success", "failed", "cancelled", "rolled_back"]
ReleaseApprovalStatus = Literal["pending", "approved", "rejected"]
RollbackStatus = Literal["none", "requested", "executing", "succeeded", "failed"]
BindingTargetType = Literal[
    "cloud_resource",
    "k8s_cluster",
    "k8s_namespace",
    "k8s_deployment",
    "k8s_service",
    "k8s_ingress",
]
MonitoringProviderType = Literal["prometheus", "grafana", "alertmanager"]
MonitoringStatus = Literal["active", "inactive", "unknown", "error"]


class ApplicationBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128, description="应用名称")
    code: str = Field(..., min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$", description="应用编码")
    owner_id: Optional[int] = Field(None, ge=1, description="负责人用户ID；为空时使用当前用户")
    business_system_id: Optional[int] = Field(None, ge=1, description="所属业务系统 ID")
    business_line: Optional[str] = Field(None, max_length=128, description="业务线")
    department: Optional[str] = Field(None, max_length=128, description="部门")
    cost_center_code: Optional[str] = Field(None, max_length=128, description="成本中心")
    git_repo: Optional[str] = Field(None, max_length=255, description="Git 仓库")
    access_url: Optional[HttpUrl] = Field(None, description="应用访问地址")
    service_type: Optional[str] = Field(None, max_length=64, description="服务类型")
    level: Optional[str] = Field(None, max_length=32, description="应用等级")
    criticality: Literal["low", "standard", "high", "critical"] = Field("standard", description="业务重要级别")
    lifecycle_status: ApplicationStatus = Field("active", description="应用生命周期状态")
    tags: Optional[dict[str, Any]] = Field(None, description="应用标签")
    description: Optional[str] = Field(None, max_length=2000, description="描述")
    status: ApplicationStatus = Field("active", description="应用状态")

    @field_validator("name", "code", "business_line", "department", "git_repo", "service_type", "level", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("tags", mode="before")
    @classmethod
    def validate_tags(cls, value: Any) -> Any:
        return normalize_application_tags(value)


class ApplicationCreate(ApplicationBase):
    pass


class ApplicationUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    code: Optional[str] = Field(None, min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")
    owner_id: Optional[int] = Field(None, ge=1)
    business_system_id: Optional[int] = Field(None, ge=1)
    business_line: Optional[str] = Field(None, max_length=128)
    department: Optional[str] = Field(None, max_length=128)
    cost_center_code: Optional[str] = Field(None, max_length=128)
    git_repo: Optional[str] = Field(None, max_length=255)
    access_url: Optional[HttpUrl] = None
    service_type: Optional[str] = Field(None, max_length=64)
    level: Optional[str] = Field(None, max_length=32)
    criticality: Optional[Literal["low", "standard", "high", "critical"]] = None
    lifecycle_status: Optional[ApplicationStatus] = None
    tags: Optional[dict[str, Any]] = None
    description: Optional[str] = Field(None, max_length=2000)
    status: Optional[ApplicationStatus] = None

    @field_validator("name", "code", "business_line", "department", "git_repo", "service_type", "level", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("tags", mode="before")
    @classmethod
    def validate_tags(cls, value: Any) -> Any:
        return normalize_application_tags(value)


class ApplicationItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    owner_id: int
    owner_name: Optional[str] = None
    business_system_id: Optional[int] = None
    business_line: Optional[str] = None
    department: Optional[str] = None
    cost_center_code: Optional[str] = None
    git_repo: Optional[str] = None
    access_url: Optional[str] = None
    service_type: Optional[str] = None
    level: Optional[str] = None
    criticality: str = "standard"
    lifecycle_status: str = "active"
    tags: Optional[dict[str, Any]] = None
    description: Optional[str] = None
    status: str
    environment_count: int = 0
    resource_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class EnvironmentBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128, description="环境名称")
    env_type: EnvironmentType = Field(..., description="环境类型")
    status: EnvironmentStatus = Field("active", description="环境状态")
    sort_order: int = Field(0, ge=0, le=9999, description="排序")
    description: Optional[str] = Field(None, max_length=2000)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class EnvironmentCreate(EnvironmentBase):
    pass


class EnvironmentUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    env_type: Optional[EnvironmentType] = None
    status: Optional[EnvironmentStatus] = None
    sort_order: Optional[int] = Field(None, ge=0, le=9999)
    description: Optional[str] = Field(None, max_length=2000)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class EnvironmentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    application_name: Optional[str] = None
    name: str
    env_type: Optional[str] = None
    status: str = "active"
    sort_order: int = 0
    description: Optional[str] = None
    resource_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ResourceBindingCreate(BaseModel):
    target_type: BindingTargetType
    resource_id: Optional[int] = Field(None, ge=1, description="CMDB 云资源 ID")
    k8s_cluster_id: Optional[int] = Field(None, ge=1, description="K8S 集群 ID")
    k8s_deployment_id: Optional[int] = Field(None, ge=1, description="K8S Deployment ID")
    k8s_service_id: Optional[int] = Field(None, ge=1, description="K8S Service ID")
    k8s_ingress_id: Optional[int] = Field(None, ge=1, description="K8S Ingress ID")
    namespace: Optional[str] = Field(None, min_length=1, max_length=128, description="K8S Namespace")
    relation_type: Optional[str] = Field(None, max_length=32, description="关系类型")

    @field_validator("namespace", "relation_type", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ResourceBindingItem(BaseModel):
    id: int
    binding_source: Literal["cloud", "runtime"] = "runtime"
    environment_id: Optional[int] = None
    target_type: str
    relation_type: Optional[str] = None
    resource_id: Optional[int] = None
    k8s_cluster_id: Optional[int] = None
    k8s_deployment_id: Optional[int] = None
    k8s_service_id: Optional[int] = None
    k8s_ingress_id: Optional[int] = None
    namespace: Optional[str] = None
    name: str
    display_type: str
    status: Optional[str] = None
    cloud_type: Optional[str] = None
    resource_type: Optional[str] = None
    region: Optional[str] = None
    private_ip: Optional[str] = None
    public_ip: Optional[str] = None
    account_name: Optional[str] = None
    cluster_name: Optional[str] = None
    created_at: Optional[datetime] = None


class ResourceCandidate(BaseModel):
    id: str
    numeric_id: Optional[int] = None
    target_type: str
    name: str
    display_type: str
    status: Optional[str] = None
    subtitle: Optional[str] = None
    meta: dict[str, Any] = Field(default_factory=dict)


class TopologyNode(BaseModel):
    id: str
    label: str
    node_type: str
    status: Optional[str] = None
    level: int = 0
    data: dict[str, Any] = Field(default_factory=dict)


class TopologyEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    edge_type: str


class ApplicationTopologyData(BaseModel):
    application: ApplicationItem
    environments: list[EnvironmentItem]
    resources: list[ResourceBindingItem]
    nodes: list[TopologyNode]
    edges: list[TopologyEdge]
    stats: dict[str, int]


class ApplicationAuditLogItem(BaseModel):
    id: int
    application_id: Optional[int] = None
    environment_id: Optional[int] = None
    operator_id: Optional[int] = None
    operator_name: Optional[str] = None
    action: str
    target_type: Optional[str] = None
    target_id: Optional[str] = None
    summary: str
    detail: Optional[dict[str, Any]] = None
    created_at: datetime


class ApplicationPipelineAttach(BaseModel):
    environment_id: Optional[int] = Field(None, ge=1)


class ApplicationPipelineItem(BaseModel):
    id: int
    application_id: Optional[int] = None
    environment_id: Optional[int] = None
    environment_name: Optional[str] = None
    ci_platform_id: int
    platform_name: Optional[str] = None
    platform_type: Optional[str] = None
    name: str
    pipeline_key: str
    default_branch: str
    status: str
    last_build_number: Optional[str] = None
    last_build_status: Optional[str] = None
    last_build_time: Optional[datetime] = None
    build_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ApplicationReleaseCreate(BaseModel):
    environment_id: int = Field(..., ge=1)
    pipeline_id: Optional[int] = Field(None, ge=1)
    release_type: Optional[str] = Field(None, max_length=32)
    strategy_id: Optional[int] = Field(None, ge=1)
    status: ReleaseStatus = "pending"
    approval_status: ReleaseApprovalStatus = "pending"
    version: Optional[str] = Field(None, max_length=64)
    branch: Optional[str] = Field(None, max_length=128)
    build_number: Optional[str] = Field(None, max_length=128)
    release_notes: Optional[str] = Field(None, max_length=2000)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = Field(None, ge=0)
    config: Optional[dict[str, Any]] = None

    @field_validator("release_type", "version", "branch", "build_number", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ApplicationReleaseUpdate(BaseModel):
    environment_id: Optional[int] = Field(None, ge=1)
    pipeline_id: Optional[int] = Field(None, ge=1)
    release_type: Optional[str] = Field(None, max_length=32)
    strategy_id: Optional[int] = Field(None, ge=1)
    status: Optional[ReleaseStatus] = None
    approval_status: Optional[ReleaseApprovalStatus] = None
    rollback_status: Optional[RollbackStatus] = None
    version: Optional[str] = Field(None, max_length=64)
    branch: Optional[str] = Field(None, max_length=128)
    build_number: Optional[str] = Field(None, max_length=128)
    release_notes: Optional[str] = Field(None, max_length=2000)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = Field(None, ge=0)
    config: Optional[dict[str, Any]] = None

    @field_validator("release_type", "version", "branch", "build_number", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ApplicationReleaseRollbackCreate(BaseModel):
    to_version: str = Field(..., min_length=1, max_length=64)
    reason: Optional[str] = Field(None, max_length=2000)
    pipeline_id: Optional[int] = Field(None, ge=1)
    release_notes: Optional[str] = Field(None, max_length=2000)

    @field_validator("to_version", mode="before")
    @classmethod
    def strip_version(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ApplicationReleaseItem(BaseModel):
    id: int
    application_id: int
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
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ApplicationResourceHealthItem(BaseModel):
    binding_id: int
    environment_id: int
    target_type: str
    name: str
    display_type: str
    status: Optional[str] = None
    health: str
    reason: str


class ApplicationMonitoringIntegrationCreate(BaseModel):
    provider_type: MonitoringProviderType
    name: str = Field(..., min_length=1, max_length=128)
    base_url: Optional[HttpUrl] = None
    datasource_id: Optional[int] = Field(None, ge=1)
    api_token: Optional[str] = Field(None, max_length=4096)
    status: MonitoringStatus = "unknown"
    config: Optional[dict[str, Any]] = None

    @field_validator("name", "api_token", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


    @model_validator(mode="after")
    def connection_required(self):
        if not self.datasource_id and not self.base_url:
            raise ValueError("请选择共享数据源或填写连接地址")
        if self.datasource_id and (self.base_url or self.api_token):
            raise ValueError("共享数据源不接受独立连接凭据")
        return self


class ApplicationMonitoringIntegrationUpdate(BaseModel):
    datasource_id: Optional[int] = Field(None, ge=1)
    provider_type: Optional[MonitoringProviderType] = None
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    base_url: Optional[HttpUrl] = None
    api_token: Optional[str] = Field(None, max_length=4096)
    status: Optional[MonitoringStatus] = None
    config: Optional[dict[str, Any]] = None

    @field_validator("name", "api_token", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class ApplicationMonitoringIntegrationItem(BaseModel):
    id: int
    application_id: int
    provider_type: str
    name: str
    datasource_id: Optional[int] = None
    base_url_configured: bool
    api_token_configured: bool
    config_configured: bool
    status: str
    connection_failed: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ApplicationMonitoringMetricItem(BaseModel):
    key: str
    name: str
    unit: str
    value: Optional[float] = None
    status: str = "unknown"
    query: Optional[str] = None
    error: Optional[str] = None


class ApplicationMonitoringMetricsData(BaseModel):
    application_id: int
    provider_id: Optional[int] = None
    provider_name: Optional[str] = None
    status: str
    scope: str
    queried_at: datetime
    message: Optional[str] = None
    metrics: list[ApplicationMonitoringMetricItem] = Field(default_factory=list)


class ApplicationMonitoringData(BaseModel):
    application_id: int
    health: str
    resource_total: int
    healthy: int
    warning: int
    unhealthy: int
    unknown: int
    resources: list[ApplicationResourceHealthItem]
    integrations: list[ApplicationMonitoringIntegrationItem] = Field(default_factory=list)
