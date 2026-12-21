"""Cloud provider abstraction.

This is the heart of the pluggable sync framework. Every cloud (Aliyun,
Tencent, and future AWS/Azure/Huawei) implements :class:`CloudProvider`, which
exposes one collector per normalised resource type plus a credential check.

The orchestration (DB upsert, sync-task logging, scheduling) lives entirely in
the service layer and never needs to know which cloud it is talking to — adding
a provider is purely additive.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Any, Callable, ClassVar, Dict, List, Optional

from app.models.enums import CloudType, ResourceType

logger = logging.getLogger("opspilot.providers")


@dataclass
class NormalizedResource:
    """A single asset normalised into the unified CMDB shape."""

    resource_type: ResourceType
    instance_id: str
    instance_name: Optional[str] = None
    region: Optional[str] = None
    zone: Optional[str] = None
    status: Optional[str] = None
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None
    tags: Optional[dict] = None
    raw_data: Optional[dict] = None
    created_time: Optional[datetime] = None


@dataclass
class ConnectionTestResult:
    success: bool
    message: str
    latency_ms: Optional[int] = None


@dataclass
class CostItem:
    """One line of a provider's cost breakdown (e.g. per cloud product)."""

    name: str  # friendly product name (e.g. 云服务器CVM)
    amount: float  # real cost over the queried window


@dataclass
class CostResult:
    """Outcome of a ``get_monthly_cost`` query.

    ``supported`` is False for providers/accounts that cannot return billing
    (SDK missing, no finance permission, vendor unsupported) — callers surface
    ``message`` instead of dropping the cloud silently.
    """

    supported: bool
    currency: str = "CNY"
    total: float = 0.0
    items: List[CostItem] = field(default_factory=list)
    message: Optional[str] = None


@dataclass
class CostLineItem:
    """A resource-level bill entry, normalized before FinOps allocation."""

    provider_bill_id: str | None
    resource_identifier: str | None
    product_name: str
    amount: float
    billing_date: str | None = None
    region: str | None = None
    currency: str = "CNY"
    payable_amount: float | None = None
    paid_amount: float | None = None
    discount_amount: float | None = None
    original_amount: float | None = None
    coupon_amount: float | None = None
    refund_amount: float | None = None
    arrears_amount: float | None = None
    billing_status: str | None = None
    raw_data: dict | None = None


@dataclass
class CostLineItemsResult:
    supported: bool
    items: List[CostLineItem] = field(default_factory=list)
    message: Optional[str] = None


@dataclass
class ResourceMetricSample:
    """One normalized resource-monitoring point from a provider API."""

    resource_identifier: str
    metric_name: str
    value: float
    collected_at: datetime
    unit: str = "percent"
    dimensions: dict[str, Any] | None = None


@dataclass
class ResourceMetricsResult:
    supported: bool
    items: List[ResourceMetricSample] = field(default_factory=list)
    message: Optional[str] = None


@dataclass
class ProductCatalogResult:
    """Outcome of a ``get_product_types`` query.

    The distinct cloud products this account has been billed for over the
    queried window (the closest a cloud exposes to a "product catalog").
    ``supported`` is False when billing access is unavailable.
    """

    supported: bool
    products: List[str] = field(default_factory=list)
    message: Optional[str] = None


@dataclass
class ProviderActionResult:
    """Outcome of a cloud lifecycle operation."""

    supported: bool
    success: bool = False
    message: Optional[str] = None
    request_id: Optional[str] = None
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class CollectResult:
    """Outcome of a full ``sync_resources`` run, before persistence."""

    resources: List[NormalizedResource] = field(default_factory=list)
    # resource_type value -> error message, for partial-failure reporting
    errors: Dict[str, str] = field(default_factory=dict)
    # Types with one or more deliberately skipped regions/capabilities. These
    # are not task failures, but stale inventory must not be pruned from them.
    incomplete_types: set[str] = field(default_factory=set)
    # Non-failure scope/capability information, shown separately from errors.
    notices: Dict[str, str] = field(default_factory=dict)


class CloudProvider(ABC):
    """Abstract base every cloud integration must implement."""

    cloud_type: ClassVar[CloudType]

    # Whether ``discover_regions`` returns the vendor's full, account-independent
    # region catalogue (True, e.g. Aliyun / the official-catalogue providers) or
    # only the regions a single account/credential can currently see (False,
    # e.g. account-scoped discovery like Tencent / Huawei / UCloud).
    #
    # ``CloudRegion`` is keyed by ``provider_type`` and shared across every
    # account of that cloud, so a non-authoritative account's one-off discovery
    # must not disable a shared region that still holds active inventory from
    # another account (see ``region_directory_service.record_provider_regions``).
    region_discovery_is_authoritative: ClassVar[bool] = True

    def __init__(
        self,
        access_key: str,
        secret_key: str,
        regions: Optional[List[str]] = None,
        provider_config: Optional[dict[str, Any]] = None,
    ) -> None:
        self.access_key = access_key
        self.secret_key = secret_key
        self.provider_config = provider_config or {}
        # Explicit override wins; otherwise regions are discovered lazily on
        # first access (see the ``regions`` property) and cached.
        self._regions_override = regions
        self._regions_cache: Optional[List[str]] = None
        self._region_scan_failures: list[tuple[str, str]] = []
        self._region_scan_skips: list[tuple[str, str]] = []
        self._region_scan_failures_lock = Lock()

    @property
    def region_names(self) -> dict[str, str]:
        return dict(getattr(self, "_region_names", {}))

    # --- region resolution ------------------------------------------------- #
    @property
    def regions(self) -> List[str]:
        """Regions to scan, resolved lazily.

        Explicit regions are only used by single-resource lifecycle calls.
        Inventory syncs dynamically discover the provider's complete region
        catalogue and cache it for the duration of that sync.
        """
        if self._regions_override:
            return self._regions_override
        if self._regions_cache is None:
            try:
                discovered = self.discover_regions()
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    f"{self.cloud_type.label}全部资源区获取失败: {self._format_error(exc)}"
                ) from exc
            self._regions_cache = list(dict.fromkeys(
                str(region).strip() for region in discovered if str(region).strip()
            ))
            if not self._regions_cache:
                raise RuntimeError(
                    f"{self.cloud_type.label}区域接口未返回任何资源区，请检查账号权限或云服务开通状态"
                )
            logger.info(
                "[%s] scanning %d region(s)",
                self.cloud_type.value,
                len(self._regions_cache),
            )
        return self._regions_cache

    def discover_regions(self) -> List[str]:
        """Discover every region the account can access.

        Every provider must override this with its own cloud API. Inventory
        sync intentionally has no static fallback because a stale list silently
        loses resources created in newer regions.
        """
        raise NotImplementedError(f"{self.cloud_type.label}尚未实现动态区域发现")

    def _format_error(self, exc: Exception) -> str:
        """Render an SDK exception concisely for logs.

        Default is ``str(exc)``; providers override to strip verbose SDK noise
        (e.g. Aliyun's multi-KB ``EncodedDiagnosticMessage`` blobs).
        """
        return str(exc)

    def _is_skippable_region_error(self, region: str, exc: Exception) -> bool:
        """Whether a regional capability failure should be treated as absent.

        Providers may opt in for precise vendor errors such as an unopened
        product. Skipped scans remain incomplete so reconciliation preserves
        previously collected inventory.
        """
        return False

    def _scan_regions(
        self, regions: List[str], fn: Callable[[str], List[NormalizedResource]]
    ) -> List[NormalizedResource]:
        """Run ``fn`` across regions concurrently, isolating per-region failures.

        Each region builds its own SDK client inside ``fn`` (no shared mutable
        state), so a thread pool is safe. A failure in one region is logged and
        skipped without affecting the others.
        """
        out: List[NormalizedResource] = []
        if not regions:
            return out

        def _run(region: str) -> List[NormalizedResource]:
            try:
                return fn(region) or []
            except Exception as exc:  # noqa: BLE001 - isolate per-region failures
                message = self._format_error(exc)
                skippable = self._is_skippable_region_error(region, exc)
                with self._region_scan_failures_lock:
                    if skippable:
                        self._region_scan_skips.append((region, message))
                    else:
                        self._region_scan_failures.append((region, message))
                if skippable:
                    logger.info(
                        "[%s] region %s scan skipped: %s",
                        self.cloud_type.value,
                        region,
                        message,
                    )
                else:
                    logger.warning(
                        "[%s] region %s scan failed: %s",
                        self.cloud_type.value,
                        region,
                        message,
                    )
                return []

        with ThreadPoolExecutor(max_workers=min(8, len(regions))) as pool:
            for items in pool.map(_run, regions):
                out.extend(items)
        return out

    # --- lifecycle / capability -------------------------------------------- #
    @classmethod
    def default_regions(cls) -> List[str]:
        """Legacy compatibility hook; inventory sync never uses this list."""
        return []

    @abstractmethod
    def test_connection(self) -> ConnectionTestResult:
        """Validate the credentials with a lightweight upstream call."""

    # --- per-resource collectors ------------------------------------------- #
    @abstractmethod
    def get_ecs(self) -> List[NormalizedResource]:
        """Elastic compute instances (Aliyun ECS / Tencent CVM)."""

    @abstractmethod
    def get_rds(self) -> List[NormalizedResource]:
        """Relational databases (Aliyun RDS / Tencent CDB)."""

    @abstractmethod
    def get_redis(self) -> List[NormalizedResource]:
        """Redis instances (Aliyun KVStore / Tencent Redis)."""

    @abstractmethod
    def get_lb(self) -> List[NormalizedResource]:
        """Load balancers (Aliyun SLB / Tencent CLB)."""

    @abstractmethod
    def get_eip(self) -> List[NormalizedResource]:
        """Elastic public IPs."""

    @abstractmethod
    def get_oss(self) -> List[NormalizedResource]:
        """Object storage buckets (Aliyun OSS / Tencent COS)."""

    @abstractmethod
    def get_vpc(self) -> List[NormalizedResource]:
        """Virtual private clouds."""

    @abstractmethod
    def get_security_group(self) -> List[NormalizedResource]:
        """Security groups."""

    @abstractmethod
    def get_k8s(self) -> List[NormalizedResource]:
        """Managed Kubernetes clusters (Aliyun ACK / Tencent TKE)."""

    def get_disk(self) -> List[NormalizedResource]:
        """Cloud block storage disks. Optional capability."""
        return self._unconnected_optional("云盘")

    def get_snapshot(self) -> List[NormalizedResource]:
        """Cloud disk snapshots. Optional capability."""
        return self._unconnected_optional("快照")

    def get_image(self) -> List[NormalizedResource]:
        """Cloud machine images. Optional capability."""
        return self._unconnected_optional("镜像")

    def get_dns(self) -> List[NormalizedResource]:
        """Cloud DNS domains/records. Optional capability."""
        return self._unconnected_optional("DNS")

    def get_subnet(self) -> List[NormalizedResource]:
        """Virtual-network subnets. Optional capability."""
        return self._unconnected_optional("子网")

    def _unconnected_optional(self, product: str) -> List[NormalizedResource]:
        """An unconnected API cannot establish that inventory is empty."""
        self._region_scan_skips.append(("全部区域", f"{product}接口暂未接入，未查询"))
        return []

    # --- billing (optional capability) ------------------------------------ #
    def get_monthly_cost(self) -> "CostResult":
        """Current-month spend, broken down by product.

        Optional capability: the default reports "unsupported" so providers
        without a billing integration (or accounts lacking finance permission)
        degrade gracefully instead of erroring.
        """
        return CostResult(supported=False, message="该云厂商暂不支持费用查询")

    def get_cost_line_items(self, billing_cycle: str) -> "CostLineItemsResult":
        """Resource-level bill details for a billing cycle.

        Providers implement this independently from product summaries. A cloud
        without a documented resource bill API returns unsupported instead of
        fabricating a resource allocation from product totals.
        """
        return CostLineItemsResult(supported=False, message="该云厂商暂不支持资源级账单查询")

    def get_resource_metrics(
        self,
        *,
        resources: list[dict[str, Any]],
        start_time: datetime,
        end_time: datetime,
    ) -> "ResourceMetricsResult":
        """Read provider monitoring samples for normalized CMDB resources."""
        return ResourceMetricsResult(supported=False, message="该云厂商暂不支持资源监控采集")

    def get_product_types(self, months: int = 6) -> "ProductCatalogResult":
        """Distinct cloud products billed over the trailing ``months`` window.

        Optional capability mirroring ``get_monthly_cost``: clouds expose no
        "catalog" API, so this returns the products actually billed (the best
        available proxy). Defaults to unsupported.
        """
        return ProductCatalogResult(supported=False, message="该云厂商暂不支持产品查询")

    # --- lifecycle actions (optional capability) -------------------------- #
    def start_instance(self, *, region: str, instance_id: str) -> ProviderActionResult:
        return ProviderActionResult(supported=False, message="该云厂商暂不支持启动实例")

    def stop_instance(self, *, region: str, instance_id: str, force: bool = False) -> ProviderActionResult:
        return ProviderActionResult(supported=False, message="该云厂商暂不支持停止实例")

    def restart_instance(self, *, region: str, instance_id: str, force: bool = False) -> ProviderActionResult:
        return ProviderActionResult(supported=False, message="该云厂商暂不支持重启实例")

    def tag_resource(self, *, region: str, resource_id: str, resource_type: str, tags: dict[str, str]) -> ProviderActionResult:
        return ProviderActionResult(supported=False, message="该云厂商暂不支持标签操作")

    # --- orchestration ----------------------------------------------------- #
    def collectors(self) -> Dict[ResourceType, Callable[[], List[NormalizedResource]]]:
        """Map each resource type to its collector method."""
        return {
            ResourceType.ECS: self.get_ecs,
            ResourceType.RDS: self.get_rds,
            ResourceType.REDIS: self.get_redis,
            ResourceType.LB: self.get_lb,
            ResourceType.EIP: self.get_eip,
            ResourceType.OSS: self.get_oss,
            ResourceType.VPC: self.get_vpc,
            ResourceType.SECURITY_GROUP: self.get_security_group,
            ResourceType.K8S: self.get_k8s,
            ResourceType.DISK: self.get_disk,
            ResourceType.SNAPSHOT: self.get_snapshot,
            ResourceType.IMAGE: self.get_image,
            ResourceType.DNS: self.get_dns,
            ResourceType.SUBNET: self.get_subnet,
        }

    def sync_resources(self) -> CollectResult:
        """Run every collector, accumulating resources and per-type errors.

        A failure in one resource type never aborts the others — partial results
        are still returned and the failure is recorded for the sync log.
        """
        result = CollectResult()
        for rtype, collector in self.collectors().items():
            self._region_scan_failures = []
            self._region_scan_skips = []
            try:
                items = collector() or []
                result.resources.extend(items)
                if self._region_scan_skips:
                    result.incomplete_types.add(rtype.value)
                    details = "; ".join(
                        f"{region}: {message}" for region, message in sorted(self._region_scan_skips)[:8]
                    )
                    result.notices[rtype.value] = f"部分范围未扫描，保留该类型历史库存: {details}"
                if self._region_scan_failures:
                    details = "; ".join(
                        f"{region}: {message}"
                        for region, message in sorted(self._region_scan_failures)[:8]
                    )
                    permission_tokens = (
                        "403", "accessdenied", "forbidden", "unauthorized",
                        "permission", "privilege", "未授权", "无权限", "未开通",
                    )
                    hint = (
                        "；请管理员在云厂商控制台开通对应资源区/服务权限"
                        if any(token in details.lower() for token in permission_tokens)
                        else ""
                    )
                    result.errors[rtype.value] = f"部分地域同步失败: {details}{hint}"
                logger.info(
                    "[%s] collected %d %s resources",
                    self.cloud_type.value,
                    len(items),
                    rtype.value,
                )
            except Exception as exc:  # noqa: BLE001 - intentional isolation
                msg = f"{type(exc).__name__}: {exc}"
                result.errors[rtype.value] = msg
                logger.warning(
                    "[%s] failed to collect %s: %s",
                    self.cloud_type.value,
                    rtype.value,
                    msg,
                )
        return result
