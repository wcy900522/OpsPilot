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
    CloudDistributionItem,
    CostOut,
    GovernanceOut,
    ProductsOut,
    RegionOperationItem,
    RegionStat,
    ResourceTypeStat,
    SummaryOut,
    TrendPoint,
)
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["资源总览 Dashboard"])


@router.get("/summary", response_model=ApiResponse[SummaryOut], summary="统计卡片")
def summary(db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "view"))):
    return ok(dashboard_service.get_summary(db))


@router.get("/operations-summary", response_model=ApiResponse[dict], summary="运维驾驶舱态势")
def operations_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    return ok(dashboard_service.get_operations_summary(db))


@router.get("/activity-feed", response_model=ApiResponse[dict], summary="跨域运营事件流")
def activity_feed(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    return ok(dashboard_service.get_activity_feed(db, limit=limit))


@router.get("/service-health", response_model=ApiResponse[dict], summary="平台服务健康")
def service_health(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    return ok(dashboard_service.get_service_health(db))


@router.get(
    "/cloud",
    response_model=ApiResponse[List[CloudDistributionItem]],
    summary="云厂商占比",
)
def cloud_distribution(
    db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "view"))
):
    return ok(dashboard_service.get_cloud_distribution(db))


@router.get(
    "/types",
    response_model=ApiResponse[List[ResourceTypeStat]],
    summary="资源类型统计",
)
def type_stats(db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "view"))):
    return ok(dashboard_service.get_type_stats(db))


@router.get(
    "/regions",
    response_model=ApiResponse[List[RegionStat]],
    summary="地域统计",
)
def region_stats(db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "view"))):
    return ok(dashboard_service.get_region_stats(db))


@router.get(
    "/regions/operations",
    response_model=ApiResponse[List[RegionOperationItem]],
    summary="地域运行矩阵",
)
def region_operations(
    stale_hours: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(dashboard_service.get_region_operations(db, stale_hours=stale_hours))


@router.get(
    "/governance",
    response_model=ApiResponse[GovernanceOut],
    summary="资产治理概览",
)
def governance(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
    stale_hours: int = Query(24, ge=1, le=168),
):
    return ok(dashboard_service.get_governance(db, stale_hours=stale_hours))


@router.get(
    "/trends",
    response_model=ApiResponse[List[TrendPoint]],
    summary="近 N 天资源增长趋势",
)
def trends(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
    days: int = Query(30, ge=7, le=90),
):
    return ok(dashboard_service.get_trends(db, days=days))


@router.get(
    "/cost",
    response_model=ApiResponse[CostOut],
    summary="当月费用（按云厂商/产品）",
)
def cost(response: Response, db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "cost"))):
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
    _: User = Depends(require_permission("cloud_resource", "cost")),
    months: int = Query(6, ge=1, le=12),
):
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/finops/cost-analytics/summary>; rel="successor-version"'
    return ok(dashboard_service.get_products(db, months=months))
