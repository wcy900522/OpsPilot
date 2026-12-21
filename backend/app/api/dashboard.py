"""Dashboard / statistics endpoints (resource overview big-screen)."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse, ok
from app.schemas.dashboard import (
    ActivityFeedOut,
    CloudDistributionItem,
    CostOut,
    GovernanceOut,
    GovernanceSummaryOut,
    OperationsSummaryOut,
    ProductsOut,
    RegionOperationItem,
    RegionStat,
    ResourceTypeStat,
    SummaryOut,
    ServiceHealthOut,
    SignalTrendsOut,
    TrendPoint,
)
from app.services import dashboard_service
from app.services.dashboard_activity_service import get_task_activity
from app.services.dashboard_cache import cached_aggregate
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/dashboard", tags=["资源总览 Dashboard"])
_view_inventory = require_permission("cloud_resource", "view")


def _inventory_total(db: Session, user: User, cache_name: str, compute):
    resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    if resource_ids is None:
        return cached_aggregate(cache_name, lambda: compute(db))
    return compute(db, resource_ids=resource_ids)



@router.get("/task-activity", summary="按结束时间聚合任务运行活动")
def task_activity(
    hours: int = Query(24, ge=6, le=48),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    return ok(get_task_activity(db, hours=hours))


@router.get("/summary", response_model=ApiResponse[SummaryOut], summary="统计卡片")
def summary(db: Session = Depends(get_db), user: User = Depends(_view_inventory)):
    return ok(_inventory_total(db, user, "summary", dashboard_service.get_summary))


@router.get("/operations-summary", response_model=ApiResponse[OperationsSummaryOut], summary="运维驾驶舱态势")
def operations_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    return ok(cached_aggregate("operations-summary", lambda: dashboard_service.get_operations_summary(db)))


@router.get("/activity-feed", response_model=ApiResponse[ActivityFeedOut], summary="跨域运营事件流")
def activity_feed(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "view")),
):
    return ok(dashboard_service.get_activity_feed(db, limit=limit, user=user))


@router.get("/service-health", response_model=ApiResponse[ServiceHealthOut], summary="平台服务健康")
def service_health(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    return ok(dashboard_service.get_service_health(db))


@router.get(
    "/governance-summary",
    response_model=ApiResponse[GovernanceSummaryOut],
    summary="成本治理信号摘要",
)
def governance_summary(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "view")),
):
    """Expose counts only; all calculations remain in the canonical FinOps service."""
    return ok(dashboard_service.get_governance_summary(db, user=user))


@router.get(
    "/signal-trends",
    response_model=ApiResponse[SignalTrendsOut],
    summary="运营信号时间趋势",
)
def signal_trends(
    hours: int = Query(24, ge=6, le=168),
    bucket_minutes: int = Query(60, ge=15, le=360),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "view")),
):
    return ok(dashboard_service.get_signal_trends(
        db, user=user, hours=hours, bucket_minutes=bucket_minutes,
    ))


@router.get(
    "/cloud",
    response_model=ApiResponse[List[CloudDistributionItem]],
    summary="云厂商占比",
)
def cloud_distribution(
    db: Session = Depends(get_db), user: User = Depends(_view_inventory)
):
    return ok(_inventory_total(db, user, "cloud", dashboard_service.get_cloud_distribution))


@router.get(
    "/types",
    response_model=ApiResponse[List[ResourceTypeStat]],
    summary="资源类型统计",
)
def type_stats(db: Session = Depends(get_db), user: User = Depends(_view_inventory)):
    return ok(_inventory_total(db, user, "types", dashboard_service.get_type_stats))


@router.get(
    "/regions",
    response_model=ApiResponse[List[RegionStat]],
    summary="地域统计",
)
def region_stats(db: Session = Depends(get_db), user: User = Depends(_view_inventory)):
    return ok(_inventory_total(db, user, "regions", dashboard_service.get_region_stats))


@router.get(
    "/regions/operations",
    response_model=ApiResponse[List[RegionOperationItem]],
    summary="地域运行矩阵",
)
def region_operations(
    stale_hours: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
    user: User = Depends(_view_inventory),
):
    ids = RBACService.accessible_resource_ids(db, user, "view")
    return ok(dashboard_service.get_region_operations(db, stale_hours=stale_hours, resource_ids=ids))


@router.get(
    "/governance",
    response_model=ApiResponse[GovernanceOut],
    summary="资产治理概览",
)
def governance(
    db: Session = Depends(get_db),
    user: User = Depends(_view_inventory),
    stale_hours: int = Query(24, ge=1, le=168),
):
    ids = RBACService.accessible_resource_ids(db, user, "view")
    return ok(dashboard_service.get_governance(db, stale_hours=stale_hours, resource_ids=ids))


@router.get(
    "/trends",
    response_model=ApiResponse[List[TrendPoint]],
    summary="近 N 天资源增长趋势",
)
def trends(
    db: Session = Depends(get_db),
    user: User = Depends(_view_inventory),
    days: int = Query(30, ge=7, le=90),
):
    ids = RBACService.accessible_resource_ids(db, user, "view")
    return ok(dashboard_service.get_trends(db, days=days, resource_ids=ids))


@router.get(
    "/cost",
    response_model=ApiResponse[CostOut],
    summary="当月费用（按云厂商/产品）",
)
def cost(response: Response, db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "cost", min_role="admin", allow_site_viewer=True))):
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/finops/cost-analytics/summary>; rel="successor-version"'
    return ok(dashboard_service.get_cost(db))


@router.get(
    "/products",
    response_model=ApiResponse[ProductsOut],
    summary="产品种类（近 N 月账单产品）",
)
def products(
    response: Response,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "cost", min_role="admin", allow_site_viewer=True)),
    months: int = Query(6, ge=1, le=12),
):
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/finops/cost-analytics/summary>; rel="successor-version"'
    return ok(dashboard_service.get_products(db, months=months))
