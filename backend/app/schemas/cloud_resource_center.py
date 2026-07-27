"""Schemas for Cloud Resource Center APIs."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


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


class CloudCenterResourceDetail(CloudCenterResourceItem):
    raw_data: dict[str, Any] | None = None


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
