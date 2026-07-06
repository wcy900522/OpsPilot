"""Dashboard aggregation service (feeds the home overview / big-screen)."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import List

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.application_resource import ApplicationResource
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import CloudType, ResourceStatus, ResourceType
from app.schemas.dashboard import (
    CloudDistributionItem,
    CostByCloud,
    CostItemOut,
    CostOut,
    GovernanceMetric,
    GovernanceOut,
    ProductByCloud,
    ProductsOut,
    RegionStat,
    ResourceTypeStat,
    SummaryOut,
    TrendPoint,
)
from app.services.providers import provider_from_account
from app.utils.regions import region_label


def _cloud_label(code: str) -> str:
    try:
        return CloudType(code).label
    except ValueError:
        return code


def _type_label(code: str) -> str:
    try:
        return ResourceType(code).label
    except ValueError:
        return code


def get_summary(db: Session) -> SummaryOut:
    total = db.execute(select(func.count(CloudResource.id))).scalar_one()
    running = db.execute(
        select(func.count(CloudResource.id)).where(
            CloudResource.status == ResourceStatus.RUNNING.value
        )
    ).scalar_one()
    stopped = db.execute(
        select(func.count(CloudResource.id)).where(
            CloudResource.status == ResourceStatus.STOPPED.value
        )
    ).scalar_one()
    accounts = db.execute(select(func.count(CloudAccount.id))).scalar_one()
    regions = db.execute(
        select(func.count(func.distinct(CloudResource.region))).where(
            CloudResource.region.isnot(None)
        )
    ).scalar_one()
    types = db.execute(
        select(func.count(func.distinct(CloudResource.resource_type)))
    ).scalar_one()

    return SummaryOut(
        total_resources=total,
        running_resources=running,
        stopped_resources=stopped,
        account_count=accounts,
        region_count=regions,
        resource_type_count=types,
    )


def get_cloud_distribution(db: Session) -> List[CloudDistributionItem]:
    rows = db.execute(
        select(CloudResource.cloud_type, func.count(CloudResource.id)).group_by(
            CloudResource.cloud_type
        )
    ).all()
    return [
        CloudDistributionItem(
            cloud_type=code, name=_cloud_label(code), value=count
        )
        for code, count in rows
    ]


def get_type_stats(db: Session) -> List[ResourceTypeStat]:
    rows = db.execute(
        select(CloudResource.resource_type, func.count(CloudResource.id)).group_by(
            CloudResource.resource_type
        )
    ).all()
    counts: dict[str, int] = defaultdict(int)
    for code, count in rows:
        if code:
            counts[str(code).upper()] += count
    # Preserve a stable, meaningful ordering using the enum declaration order.
    result: List[ResourceTypeStat] = []
    for rtype in ResourceType:
        if rtype.value in counts:
            result.append(
                ResourceTypeStat(
                    resource_type=rtype.value,
                    name=rtype.label,
                    value=counts[rtype.value],
                )
            )
    known = {rtype.value for rtype in ResourceType}
    for code in sorted(c for c in counts if c not in known):
        result.append(
            ResourceTypeStat(
                resource_type=code,
                name=_type_label(code),
                value=counts[code],
            )
        )
    return result


def get_region_stats(db: Session) -> List[RegionStat]:
    rows = db.execute(
        select(CloudResource.region, func.count(CloudResource.id))
        .where(CloudResource.region.isnot(None))
        .group_by(CloudResource.region)
    ).all()
    # Merge provider-specific region codes that share a friendly label
    # (e.g. Aliyun cn-beijing + Tencent ap-beijing -> 北京). The raw codes are
    # preserved so the frontend map can geo-resolve them reliably.
    merged: dict[str, dict] = {}
    for code, count in rows:
        label = region_label(code)
        bucket = merged.setdefault(label, {"value": 0, "codes": []})
        bucket["value"] += count
        if code:
            bucket["codes"].append(code)
    items = [
        RegionStat(region=label, name=label, value=b["value"], codes=b["codes"])
        for label, b in merged.items()
    ]
    items.sort(key=lambda x: x.value, reverse=True)
    return items


def _count_resources(db: Session, *conditions) -> int:
    stmt = select(func.count(CloudResource.id))
    for condition in conditions:
        stmt = stmt.where(condition)
    return db.execute(stmt).scalar_one()


def get_governance(db: Session, stale_hours: int = 24) -> GovernanceOut:
    total = _count_resources(db)
    stale_before = datetime.now(timezone.utc) - timedelta(hours=stale_hours)
    healthy_statuses = {
        ResourceStatus.RUNNING.value,
        ResourceStatus.AVAILABLE.value,
        ResourceStatus.STOPPED.value,
    }

    public_ip = _count_resources(
        db,
        CloudResource.public_ip.isnot(None),
        CloudResource.public_ip != "",
    )
    untagged = _count_resources(
        db,
        or_(CloudResource.tags.is_(None), CloudResource.tags == {}),
    )
    stale = _count_resources(db, CloudResource.sync_time < stale_before)
    no_region = _count_resources(
        db,
        or_(CloudResource.region.is_(None), CloudResource.region == ""),
    )
    unknown_status = _count_resources(
        db,
        or_(
            CloudResource.status.is_(None),
            CloudResource.status.notin_(healthy_statuses),
        ),
    )
    unbound_application = _count_resources(
        db,
        ~select(ApplicationResource.id)
        .where(ApplicationResource.resource_id == CloudResource.id)
        .exists(),
    )

    return GovernanceOut(
        total=total,
        stale_hours=stale_hours,
        items=[
            GovernanceMetric(
                key="public_ip",
                label="公网暴露资产",
                description="存在公网 IP 的资源",
                value=public_ip,
                level="warning" if public_ip else "info",
            ),
            GovernanceMetric(
                key="untagged",
                label="无标签资产",
                description="未同步到标签或标签为空",
                value=untagged,
                level="warning" if untagged else "info",
            ),
            GovernanceMetric(
                key="stale",
                label="同步滞后资产",
                description=f"超过 {stale_hours} 小时未更新",
                value=stale,
                level="danger" if stale else "info",
            ),
            GovernanceMetric(
                key="no_region",
                label="无地域资产",
                description="缺少地域信息",
                value=no_region,
                level="warning" if no_region else "info",
            ),
            GovernanceMetric(
                key="unknown_status",
                label="状态未知资产",
                description="状态为空或未归一化",
                value=unknown_status,
                level="danger" if unknown_status else "info",
            ),
            GovernanceMetric(
                key="unbound_application",
                label="未归属应用",
                description="尚未绑定到应用环境",
                value=unbound_application,
                level="warning" if unbound_application else "info",
            ),
        ],
    )


def get_trends(db: Session, days: int = 30) -> List[TrendPoint]:
    """Cumulative resource count per day over the trailing ``days`` window."""
    today = datetime.now(timezone.utc).date()
    window_start = today - timedelta(days=days - 1)

    rows = db.execute(
        select(func.date(CloudResource.created_time), func.count(CloudResource.id))
        .where(CloudResource.created_time.isnot(None))
        .group_by(func.date(CloudResource.created_time))
    ).all()

    daily: dict[date, int] = {}
    baseline = 0
    for day, count in rows:
        if day is None:
            continue
        # SQLite/older drivers may return a string; normalise to date.
        if isinstance(day, str):
            day = date.fromisoformat(day)
        if day < window_start:
            baseline += count
        else:
            daily[day] = daily.get(day, 0) + count

    points: List[TrendPoint] = []
    running_total = baseline
    for offset in range(days):
        d = window_start + timedelta(days=offset)
        running_total += daily.get(d, 0)
        points.append(TrendPoint(date=d.isoformat(), count=running_total))
    return points


def get_cost(db: Session) -> CostOut:
    """Aggregate current-month spend across every account.

    Each provider's ``get_monthly_cost`` is best-effort: a missing SDK, lack of
    finance permission, or an unsupported vendor yields ``supported=False`` with
    a message rather than aborting the whole dashboard widget.
    """
    accounts = db.execute(select(CloudAccount)).scalars().all()

    # Per-cloud rollup (one card per vendor) + cross-account product totals.
    cloud_total: dict[str, float] = defaultdict(float)
    cloud_supported: dict[str, bool] = defaultdict(bool)
    cloud_message: dict[str, str | None] = {}
    product_total: dict[str, float] = defaultdict(float)
    grand_total = 0.0

    for account in accounts:
        try:
            provider = provider_from_account(account)
            result = provider.get_monthly_cost()
        except Exception as exc:  # noqa: BLE001 - never let one account break the widget
            cloud_message.setdefault(account.cloud_type, f"{type(exc).__name__}: {exc}")
            continue

        if result.supported:
            cloud_supported[account.cloud_type] = True
            cloud_total[account.cloud_type] += result.total
            grand_total += result.total
            for item in result.items:
                product_total[item.name] += item.amount
        else:
            # Keep the first explanatory message for this cloud.
            cloud_message.setdefault(account.cloud_type, result.message)

    by_cloud: List[CostByCloud] = []
    for code in supported_clouds_order():
        if code not in {a.cloud_type for a in accounts}:
            continue
        supported = cloud_supported.get(code, False)
        by_cloud.append(
            CostByCloud(
                cloud_type=code,
                name=_cloud_label(code),
                supported=supported,
                total=round(cloud_total.get(code, 0.0), 2),
                message=None if supported else cloud_message.get(code),
            )
        )

    by_product = [
        CostItemOut(name=name, value=round(amount, 2))
        for name, amount in sorted(
            product_total.items(), key=lambda kv: kv[1], reverse=True
        )
    ]

    month = datetime.now(timezone.utc).date().strftime("%Y-%m")
    return CostOut(
        month=month,
        total=round(grand_total, 2),
        by_cloud=by_cloud,
        by_product=by_product,
    )


def supported_clouds_order() -> List[str]:
    """Stable cloud ordering for the cost cards (declaration order)."""
    return [c.value for c in CloudType]


def get_products(db: Session, months: int = 6) -> ProductsOut:
    """Distinct cloud products billed across all accounts over ``months``.

    Clouds expose no product catalog, so this aggregates the products each
    account was actually billed for (best-effort, like ``get_cost``). Per-cloud
    results merge across accounts of the same vendor; failures degrade to
    ``supported=False`` with a message instead of breaking the widget.
    """
    accounts = db.execute(select(CloudAccount)).scalars().all()

    cloud_products: dict[str, list[str]] = {}
    cloud_seen: dict[str, set[str]] = defaultdict(set)
    cloud_supported: dict[str, bool] = defaultdict(bool)
    cloud_message: dict[str, str | None] = {}

    for account in accounts:
        ct = account.cloud_type
        cloud_products.setdefault(ct, [])
        try:
            provider = provider_from_account(account)
            result = provider.get_product_types(months=months)
        except Exception as exc:  # noqa: BLE001 - isolate per-account failures
            cloud_message.setdefault(ct, f"{type(exc).__name__}: {exc}")
            continue

        if result.supported:
            cloud_supported[ct] = True
            for name in result.products:
                if name not in cloud_seen[ct]:
                    cloud_seen[ct].add(name)
                    cloud_products[ct].append(name)
        else:
            cloud_message.setdefault(ct, result.message)

    present = {a.cloud_type for a in accounts}
    distinct_all: set[str] = set()
    by_cloud: List[ProductByCloud] = []
    for code in supported_clouds_order():
        if code not in present:
            continue
        supported = cloud_supported.get(code, False)
        products = cloud_products.get(code, [])
        distinct_all.update(products)
        by_cloud.append(
            ProductByCloud(
                cloud_type=code,
                name=_cloud_label(code),
                supported=supported,
                products=products,
                message=None if supported else cloud_message.get(code),
            )
        )

    return ProductsOut(months=months, total=len(distinct_all), by_cloud=by_cloud)
