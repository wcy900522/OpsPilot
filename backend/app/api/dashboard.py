"""Dashboard / statistics endpoints (resource overview big-screen)."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse, ok
from app.schemas.dashboard import (
    CloudDistributionItem,
    CostOut,
    GovernanceOut,
    ProductsOut,
    RegionStat,
    ResourceTypeStat,
    SummaryOut,
    TrendPoint,
)
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["资源总览 Dashboard"])


@router.get("/summary", response_model=ApiResponse[SummaryOut], summary="统计卡片")
def summary(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return ok(dashboard_service.get_summary(db))


@router.get(
    "/cloud",
    response_model=ApiResponse[List[CloudDistributionItem]],
    summary="云厂商占比",
)
def cloud_distribution(
    db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    return ok(dashboard_service.get_cloud_distribution(db))


@router.get(
    "/types",
    response_model=ApiResponse[List[ResourceTypeStat]],
    summary="资源类型统计",
)
def type_stats(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return ok(dashboard_service.get_type_stats(db))


@router.get(
    "/regions",
    response_model=ApiResponse[List[RegionStat]],
    summary="地域统计",
)
def region_stats(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return ok(dashboard_service.get_region_stats(db))


@router.get(
    "/governance",
    response_model=ApiResponse[GovernanceOut],
    summary="资产治理概览",
)
def governance(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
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
    _: User = Depends(get_current_user),
    days: int = Query(30, ge=7, le=90),
):
    return ok(dashboard_service.get_trends(db, days=days))


@router.get(
    "/cost",
    response_model=ApiResponse[CostOut],
    summary="当月费用（按云厂商/产品）",
)
def cost(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return ok(dashboard_service.get_cost(db))


@router.get(
    "/products",
    response_model=ApiResponse[ProductsOut],
    summary="产品种类（近 N 月账单产品）",
)
def products(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
    months: int = Query(6, ge=1, le=12),
):
    return ok(dashboard_service.get_products(db, months=months))
