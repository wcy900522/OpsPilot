"""Dashboard / statistics schemas (feed the ECharts widgets on the home page)."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class SummaryOut(BaseModel):
    total_resources: int
    running_resources: int
    stopped_resources: int
    account_count: int
    region_count: int
    resource_type_count: int


class NameValue(BaseModel):
    """Generic ``{name, value}`` pair used by pie/bar charts."""

    name: str
    value: int


class CloudDistributionItem(NameValue):
    cloud_type: str


class ResourceTypeStat(NameValue):
    resource_type: str


class RegionStat(NameValue):
    region: str
    # One raw region code for map geo-resolution. Provider regions are never
    # merged even when their display labels or codes happen to match.
    codes: List[str] = []


class RegionOperationItem(BaseModel):
    """Operationally useful inventory state for one provider region."""

    region: str
    name: str
    resource_count: int
    account_count: int
    running_count: int
    abnormal_count: int
    stale_count: int
    last_sync_time: Optional[datetime] = None


class GovernanceMetric(BaseModel):
    key: str
    label: str
    description: str
    value: int
    level: str = "info"


class GovernanceOut(BaseModel):
    total: int
    stale_hours: int
    items: List[GovernanceMetric]


class TrendPoint(BaseModel):
    date: str  # YYYY-MM-DD
    count: int


class TrendOut(BaseModel):
    points: List[TrendPoint]


# ---- Billing / cost -------------------------------------------------------- #
class CostItemOut(NameValue):
    """A single product's spend. ``value`` is the real cost (may be fractional)."""

    value: float  # override int -> float for currency amounts


class CostByCloud(BaseModel):
    cloud_type: str
    name: str  # 阿里云 / 腾讯云
    supported: bool
    total: float = 0.0
    message: Optional[str] = None


class CostOut(BaseModel):
    currency: str = "CNY"
    month: str  # YYYY-MM
    total: float
    by_cloud: List[CostByCloud]
    by_product: List[CostItemOut]


# ---- Product catalog (billed products) ------------------------------------- #
class ProductByCloud(BaseModel):
    cloud_type: str
    name: str  # 阿里云 / 腾讯云
    supported: bool
    products: List[str] = []
    message: Optional[str] = None


class ProductsOut(BaseModel):
    months: int  # size of the trailing window aggregated
    total: int  # distinct product count across all clouds
    by_cloud: List[ProductByCloud]


# ---- Operations cockpit --------------------------------------------------- #
class AlertSignalOut(BaseModel):
    active: int
    critical: int


class FailureSignalOut(BaseModel):
    failed: int


class CloudOperationSignalOut(FailureSignalOut):
    backlog: int


class DeliverySignalOut(FailureSignalOut):
    rollback: int


class KubernetesSignalOut(BaseModel):
    configured: int
    unhealthy: int
    health_source: str
    status: str


class MonitoringSignalOut(BaseModel):
    configured: int
    healthy: int
    health_source: str
    status: str


class OperationsSummaryOut(BaseModel):
    observed_at: str
    window_hours: int
    alerts: AlertSignalOut
    cloud_sync: FailureSignalOut
    cloud_operations: CloudOperationSignalOut
    automation: FailureSignalOut
    delivery: DeliverySignalOut
    kubernetes: KubernetesSignalOut
    monitoring: MonitoringSignalOut


class ActivityTargetOut(BaseModel):
    path: str
    query: dict[str, str | int] = Field(default_factory=dict)


class ActivityItemOut(BaseModel):
    source_type: str
    source_id: int | str
    title: str
    summary: Optional[str] = None
    status: str
    severity: Optional[str] = None
    occurred_at: Optional[str] = None
    route: Optional[str] = None
    target: Optional[ActivityTargetOut] = None


class ActivityFeedOut(BaseModel):
    observed_at: str
    items: List[ActivityItemOut]


class ServiceHealthCheckOut(BaseModel):
    key: str
    label: str
    status: str
    detail: str
    observed_at: Optional[str] = None


class ServiceHealthItemOut(BaseModel):
    key: str
    name: str
    status: str
    detail: Optional[str] = None
    observed_at: Optional[str] = None
    expires_at: Optional[str] = None
    latency_ms: Optional[int] = None
    source: Optional[str] = None
    freshness: str
    error: Optional[str] = None
    route: str
    checks: List[ServiceHealthCheckOut] = Field(default_factory=list)


class ServiceHealthOut(BaseModel):
    observed_at: str
    source: str
    items: List[ServiceHealthItemOut]


class GovernanceSummaryOut(BaseModel):
    billing_cycle: Optional[str] = None
    observed_at: str
    source: str
    available: bool
    budget_warning_count: Optional[int] = None
    cost_anomaly_count: Optional[int] = None
    optimization_count: Optional[int] = None
    error: Optional[str] = None


class SignalTrendPointOut(BaseModel):
    bucket: str
    value: int


class SignalTrendSeriesOut(BaseModel):
    key: str
    label: str
    tone: str
    points: List[SignalTrendPointOut]


class SignalTrendsOut(BaseModel):
    observed_at: str
    window_hours: int
    bucket_minutes: int
    series: List[SignalTrendSeriesOut]
