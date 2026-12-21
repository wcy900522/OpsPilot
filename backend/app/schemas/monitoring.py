"""Pydantic schemas for Monitoring Center APIs."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl, field_validator


SortOrder = Literal["asc", "desc"]


class MonitorListParams(BaseModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=200)
    keyword: str | None = None
    sort: str = "created_at"
    order: SortOrder = "desc"

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class DatasourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    datasource_type: Literal["prometheus", "alertmanager"] = "prometheus"
    base_url: HttpUrl
    auth_type: Literal["none", "basic", "bearer"] = "none"
    username: str | None = Field(None, max_length=128)
    password: str | None = Field(None, max_length=4096)
    token: str | None = Field(None, max_length=4096)
    verify_tls: bool = True
    labels: dict[str, Any] | None = None
    enabled: bool = True

    @field_validator("name", "username", "password", "token", mode="before")
    @classmethod
    def _strip(cls, value):
        return value.strip() if isinstance(value, str) else value


class DatasourceUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    base_url: HttpUrl | None = None
    auth_type: Literal["none", "basic", "bearer"] | None = None
    username: str | None = Field(None, max_length=128)
    password: str | None = Field(None, max_length=4096)
    token: str | None = Field(None, max_length=4096)
    verify_tls: bool | None = None
    labels: dict[str, Any] | None = None
    enabled: bool | None = None


class DatasourceOut(BaseModel):
    id: int
    name: str
    datasource_type: str
    base_url: str
    auth_type: str
    username: str | None
    verify_tls: bool
    labels: dict[str, Any] | None
    enabled: bool
    status: str
    last_error: str | None
    last_sync_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TargetOut(BaseModel):
    id: int
    datasource_id: int | None
    external_id: str
    target_type: str
    name: str
    address: str | None
    status: str
    health: str | None
    labels: dict[str, Any] | None
    last_scrape_at: datetime | None
    last_error: str | None
    resource_id: int | None
    application_id: int | None
    environment_id: int | None
    cluster_id: int | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MetricOut(BaseModel):
    id: int
    datasource_id: int | None
    metric_name: str
    metric_type: str | None
    help_text: str | None
    unit: str | None
    labels: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DashboardCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str | None = None
    scope: str = Field("global", max_length=64)
    layout: dict[str, Any] | None = None
    is_public: bool = False
    refresh_interval: int = Field(60, ge=5, le=86400)


class DashboardUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    description: str | None = None
    scope: str | None = Field(None, max_length=64)
    layout: dict[str, Any] | None = None
    is_public: bool | None = None
    refresh_interval: int | None = Field(None, ge=5, le=86400)


class DashboardOut(BaseModel):
    id: int
    name: str
    description: str | None
    scope: str
    layout: dict[str, Any] | None
    is_public: bool
    refresh_interval: int
    created_by: int | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WidgetCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=128)
    widget_type: Literal["line", "bar", "pie", "gauge", "table", "heatmap", "status", "topn"]
    datasource_id: int | None = None
    promql: str | None = None
    options: dict[str, Any] | None = None
    layout: dict[str, Any] | None = None
    sort_order: int = 0


class WidgetUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=128)
    widget_type: Literal["line", "bar", "pie", "gauge", "table", "heatmap", "status", "topn"] | None = None
    datasource_id: int | None = None
    promql: str | None = None
    options: dict[str, Any] | None = None
    layout: dict[str, Any] | None = None
    sort_order: int | None = None


class WidgetOut(BaseModel):
    id: int
    dashboard_id: int
    title: str
    widget_type: str
    datasource_id: int | None
    promql: str | None
    options: dict[str, Any] | None
    layout: dict[str, Any] | None
    sort_order: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AlertOut(BaseModel):
    id: int
    fingerprint: str
    name: str
    severity: str
    status: str
    source: str | None
    summary: str | None
    description: str | None
    labels: dict[str, Any] | None
    annotations: dict[str, Any] | None
    starts_at: datetime | None
    ends_at: datetime | None
    acknowledged_at: datetime | None
    acknowledged_by: int | None
    closed_at: datetime | None
    resource_id: int | None
    application_id: int | None
    cluster_id: int | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AlertActionRequest(BaseModel):
    alert_ids: list[int] = Field(..., min_length=1, max_length=500)
    comment: str | None = Field(None, max_length=1024)


class AlertRuleCreate(BaseModel):
    datasource_id: int | None = None
    name: str = Field(..., min_length=1, max_length=128)
    rule_type: str = Field("custom", max_length=64)
    promql: str = Field(..., min_length=1)
    duration: str | None = Field(None, max_length=32)
    severity: str = Field("warning", max_length=32)
    labels: dict[str, Any] | None = None
    annotations: dict[str, Any] | None = None
    enabled: bool = True


class AlertRuleUpdate(BaseModel):
    datasource_id: int | None = None
    name: str | None = Field(None, min_length=1, max_length=128)
    rule_type: str | None = Field(None, max_length=64)
    promql: str | None = Field(None, min_length=1)
    duration: str | None = Field(None, max_length=32)
    severity: str | None = Field(None, max_length=32)
    labels: dict[str, Any] | None = None
    annotations: dict[str, Any] | None = None
    enabled: bool | None = None


class AlertRuleOut(BaseModel):
    id: int
    datasource_id: int | None
    name: str
    rule_type: str
    promql: str
    duration: str | None
    severity: str
    labels: dict[str, Any] | None
    annotations: dict[str, Any] | None
    enabled: bool
    last_eval_at: datetime | None
    last_eval_result: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class NotificationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    channel_type: Literal["smtp", "wechat_work", "dingtalk", "feishu", "webhook", "slack", "telegram"]
    config: dict[str, Any]
    policy: dict[str, Any] | None = None
    enabled: bool = True


class NotificationUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    channel_type: Literal["smtp", "wechat_work", "dingtalk", "feishu", "webhook", "slack", "telegram"] | None = None
    config: dict[str, Any] | None = None
    policy: dict[str, Any] | None = None
    enabled: bool | None = None


class NotificationOut(BaseModel):
    id: int
    name: str
    channel_type: str
    config: dict[str, Any]
    policy: dict[str, Any] | None
    enabled: bool
    last_test_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AlertConvergenceOut(BaseModel):
    fingerprint: str
    name: str
    severity: str
    status: str
    source: str | None = None
    resource_id: int | None = None
    application_id: int | None = None
    cluster_id: int | None = None
    alert_count: int = 0
    active_count: int = 0
    acknowledged_count: int = 0
    latest_started_at: datetime | None = None
    latest_ended_at: datetime | None = None
    summary: str | None = None
    labels: dict[str, Any] | None = None
    annotations: dict[str, Any] | None = None


class NotificationDispatchOut(BaseModel):
    notification_id: int | None = None
    notification_name: str
    channel_type: str
    delivered: bool
    matched: bool = True
    reason: str | None = None
    payload: dict[str, Any] | None = None


class NotificationTestRequest(BaseModel):
    target: str | None = Field(None, max_length=512)
    subject: str = Field("InfraControlHub monitoring notification test", max_length=256)
    message: str = Field("InfraControlHub monitoring notification channel test.", max_length=2048)


class PromQueryRequest(BaseModel):
    datasource_id: int
    query: str = Field(..., min_length=1)
    time: datetime | None = None


class PromRangeQueryRequest(BaseModel):
    datasource_id: int
    query: str = Field(..., min_length=1)
    start: datetime
    end: datetime
    step: str = "60s"


class SlaOut(BaseModel):
    id: int
    scope_type: str
    scope_id: int | None
    period_start: datetime
    period_end: datetime
    availability: float | None
    mttr_seconds: int | None
    mtbf_seconds: int | None
    incident_count: int
    alert_count: int
    report: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SlaComputeRequest(BaseModel):
    scope_type: Literal["global", "resource", "application", "cluster"] = "global"
    scope_id: int | None = None
    start: datetime
    end: datetime


class OverviewOut(BaseModel):
    datasource_count: int
    active_datasource_count: int
    target_count: int
    firing_alert_count: int
    critical_alert_count: int
    resource_count: int
    k8s_cluster_count: int
    application_count: int


class MonitorObjectOut(BaseModel):
    id: int
    name: str
    object_type: str
    status: str | None = None
    primary_ip: str | None = None
    metadata: dict[str, Any] | None = None
    metrics: dict[str, Any] | None = None
