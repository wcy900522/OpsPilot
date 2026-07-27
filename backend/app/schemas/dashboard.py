"""Dashboard / statistics schemas (feed the ECharts widgets on the home page)."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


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
