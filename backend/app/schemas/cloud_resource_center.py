"""Schemas for Cloud Resource Center APIs."""
from __future__ import annotations

from datetime import datetime
from ipaddress import ip_address
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.secret_redaction import redact_secret_fields
from app.schemas.common import Page


LifecycleAction = Literal[
    "start",
    "stop",
    "restart",
    "delete",
    "resize",
    "backup",
    "restore",
    "tag",
    "create_snapshot",
    "create_image",
]


class CloudResourceCenterOverview(BaseModel):
    total_resources: int
    new_resources_24h: int
    missing_resources: int
    active_accounts: int
    running_resources: int
    stopped_resources: int
    abnormal_resources: int
    untagged_resources: int
    expired_soon_resources: int
    snapshots: int
    images: int
    drifted_resources: int = 0
    drift_unavailable_resources: int = 0
    drift_fact_count: int = 0
    drift_stale_resources: int = 0
    drift_observed_at: datetime | None = None
    by_cloud: list[dict[str, Any]]
    by_type: list[dict[str, Any]]
    by_region: list[dict[str, Any]]
    by_status: list[dict[str, Any]]


class CloudCenterResourceItem(BaseModel):
    id: int
    account_id: int
    account_name: str | None = None
    cloud_type: str
    resource_type: str
    os_type: str | None = None
    instance_id: str
    instance_name: str | None = None
    region: str | None = None
    zone: str | None = None
    status: str | None = None
    public_ip: str | None = None
    private_ip: str | None = None
    tags: dict[str, Any] | None = None
    resource_summary: dict[str, Any] | None = None
    created_time: datetime | None = None
    first_seen_at: datetime
    sync_time: datetime
    inventory_state: str = "active"
    missing_since: datetime | None = None
    drift_status: str | None = None
    drift_observed_at: datetime | None = None

    model_config = {"from_attributes": True}

    _redact_tags = field_validator("tags", mode="before")(redact_secret_fields)


class CloudCenterResourceDetail(CloudCenterResourceItem):
    raw_data: dict[str, Any] | None = None

    _redact_raw_data = field_validator("raw_data", mode="before")(redact_secret_fields)


class DnsRecordOut(BaseModel):
    id: str
    host: str
    type: str
    value: str
    ttl: int | None = None
    priority: int | None = None
    line: str | None = None
    enabled: bool | None = None


class DomainDnsRecordsOut(BaseModel):
    records: Page[DnsRecordOut] | None = None
    reason: str | None = None
    can_create: bool = False


_HOST_LABEL = re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?", re.ASCII)


def _dns_name(value: str, *, relative: bool = False) -> str:
    normalized = value.strip().lower().encode("idna").decode("ascii")
    if relative and normalized == "@":
        return normalized
    labels = normalized.removesuffix(".").split(".")
    if relative and labels[0] == "*":
        labels.pop(0)
    if (len(normalized.removesuffix(".")) > 253 or (relative and normalized.endswith("."))
            or any(not _HOST_LABEL.fullmatch(label) for label in labels)):
        raise ValueError("请输入有效的 DNS 名称")
    return normalized


class DnsRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, max_length=253)
    type: Literal["A", "AAAA", "CNAME", "TXT", "MX", "NS"]
    value: str = Field(min_length=1, max_length=2048)
    ttl: int = Field(default=600, ge=1, le=86400)
    priority: int | None = Field(default=None, ge=1, le=50)

    @model_validator(mode="after")
    def validate_record(self):
        self.host = _dns_name(self.host, relative=True)
        if not self.value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in self.value):
            raise ValueError("解析值不能为空或包含控制字符")
        if self.type in {"A", "AAAA"}:
            address = ip_address(self.value.strip())
            if address.version != (4 if self.type == "A" else 6) or "%" in self.value:
                raise ValueError("解析值与记录类型的 IP 版本不匹配")
            self.value = str(address)
        if self.type in {"CNAME", "MX", "NS"}:
            self.value = _dns_name(self.value)
        if (self.type == "MX") != (self.priority is not None):
            raise ValueError("只有 MX 记录需要填写优先级")
        return self


class DnsRecordCreated(BaseModel):
    record_id: str
    request_id: str | None = None


class LifecycleRequest(BaseModel):
    action: LifecycleAction
    force: bool = False
    parameters: dict[str, Any] | None = None


class BatchLifecycleRequest(BaseModel):
    action: LifecycleAction
    resource_ids: list[int] = Field(..., min_length=1, max_length=1000)
    force: bool = False
    parameters: dict[str, Any] | None = None


class CloudTaskOut(BaseModel):
    id: int
    task_no: str
    action: str
    resource_id: int | None
    account_id: int | None
    cloud_type: str | None
    resource_type: str | None
    region: str | None
    payload: dict[str, Any] | None
    result: dict[str, Any] | None
    status: str
    error_message: str | None
    started_at: datetime | None
    ended_at: datetime | None
    duration_ms: int | None
    retry_count: int
    created_by: int | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    _redact_payload = field_validator("payload", "result", "error_message", mode="before")(redact_secret_fields)


class CloudOperationOut(BaseModel):
    id: int
    task_id: int | None
    resource_id: int | None
    account_id: int | None
    operation: str
    resource_type: str | None
    cloud_type: str | None
    region: str | None
    request_params: dict[str, Any] | None
    response_data: dict[str, Any] | None
    status: str
    error_message: str | None
    request_id: str | None
    duration_ms: int | None
    operator_id: int | None
    source_ip: str | None
    created_at: datetime

    model_config = {"from_attributes": True}

    _redact_payload = field_validator("request_params", "response_data", "error_message", mode="before")(redact_secret_fields)


class ProviderOut(BaseModel):
    id: int | None = None
    name: str
    provider_type: str
    enabled: bool = True
    status: str = "unknown"
    health_message: str | None = None
    account_count: int = 0
    resource_count: int = 0
    region_count: int = 0
    last_checked_at: datetime | None = None
    supported: bool = True

    _redact_diagnostics = field_validator("health_message", mode="before")(redact_secret_fields)


class ProviderCheckRequest(BaseModel):
    account_id: int | None = None
    provider_type: str | None = None


class CloudCostOut(BaseModel):
    id: int
    account_id: int
    cloud_type: str
    billing_cycle: str
    product_name: str
    amount: float
    currency: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CloudTagOut(BaseModel):
    key: str
    value: str | None = None
    count: int


class CloudResourceHistoryOut(BaseModel):
    id: int
    resource_id: int | None
    event_type: str
    before_data: dict[str, Any] | None
    after_data: dict[str, Any] | None
    operator_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}

    _redact_history = field_validator("before_data", "after_data", mode="before")(redact_secret_fields)


class CloudCostSummaryOut(BaseModel):
    billing_cycle: str | None
    total_amount: float
    currency: str
    by_cloud: list[dict[str, Any]]
    by_product: list[dict[str, Any]]
    by_account: list[dict[str, Any]]


class CloudTopologyOut(BaseModel):
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    summary: dict[str, Any]


class OperationalEventOut(BaseModel):
    id: str
    event_type: str
    severity: str
    status: str | None = None
    title: str
    summary: str | None = None
    source: str
    actor_id: int | None = None
    resource_id: int | None = None
    application_id: int | None = None
    environment_id: int | None = None
    created_at: datetime
    # payload 可能是对象(dict)也可能是资源列表(list)，两者都放行，避免
    # 事件流因个别记录的 payload 结构不同而整体 500。
    payload: dict[str, Any] | list[Any] | None = None


class UnifiedAuditEventOut(BaseModel):
    id: str
    event_type: str
    severity: str
    status: str | None = None
    title: str
    summary: str | None = None
    source: str
    actor_id: int | None = None
    resource_id: int | None = None
    application_id: int | None = None
    environment_id: int | None = None
    created_at: datetime
    payload: dict[str, Any] | None = None


class DriftCheckOut(BaseModel):
    resource_id: int
    instance_id: str
    resource_type: str
    cloud_type: str
    status: str
    drift_count: int
    details: dict[str, Any] | None = None
    observed_at: datetime | None = None
    source: str | None = None
    error: str | None = None


class ReconcileResultOut(BaseModel):
    scanned: int
    drifted: int
    matched: int
    unavailable: int = 0
    observed_at: datetime | None = None
    scan_id: str | None = None
    items: list[DriftCheckOut]
