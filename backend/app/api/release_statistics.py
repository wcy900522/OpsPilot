"""发布统计 API"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime, timedelta

from app.api.deps import get_db
from app.api.deps import get_current_user
from app.schemas.base import ApiResponse
from app.models.release_stats import ReleaseMetrics, ReleaseStats

stats_router = APIRouter(prefix="/release-stats", tags=["发布统计"])

@stats_router.get("/summary", summary="获取统计摘要")
async def get_stats_summary(
    days: int = 30,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=days)

    metrics = db.query(ReleaseMetrics).filter(
        ReleaseMetrics.metric_date >= start_date,
        ReleaseMetrics.metric_date <= end_date
    ).all()

    total_releases = sum(m.total_releases for m in metrics)
    total_success = sum(m.successful_releases for m in metrics)
    total_failed = sum(m.failed_releases for m in metrics)
    total_rollback = sum(m.rollback_count for m in metrics)
    avg_time = sum(m.avg_release_time for m in metrics) / len(metrics) if metrics else 0

    success_rate = (total_success / total_releases * 100) if total_releases > 0 else 0

    return ApiResponse(data={
        "total_releases": total_releases,
        "success_count": total_success,
        "failed_count": total_failed,
        "rollback_count": total_rollback,
        "success_rate": round(success_rate, 2),
        "avg_duration": round(avg_time, 2)
    })

@stats_router.get("/trend", summary="获取发布趋势")
async def get_release_trend(
    days: int = 30,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=days)

    metrics = db.query(ReleaseMetrics).filter(
        ReleaseMetrics.metric_date >= start_date,
        ReleaseMetrics.metric_date <= end_date
    ).order_by(ReleaseMetrics.metric_date).all()

    return ApiResponse(data={
        "dates": [m.metric_date.isoformat() for m in metrics],
        "releases": [m.total_releases for m in metrics],
        "success": [m.successful_releases for m in metrics],
        "failed": [m.failed_releases for m in metrics]
    })

@stats_router.get("/top-apps", summary="获取 TOP 应用")
async def get_top_apps(
    days: int = 30,
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    from sqlalchemy import func

    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=days)

    top_apps = db.query(
        ReleaseStats.app_id,
        func.sum(ReleaseStats.release_count).label('total')
    ).filter(
        ReleaseStats.stats_date >= start_date,
        ReleaseStats.stats_date <= end_date
    ).group_by(ReleaseStats.app_id).order_by(func.sum(ReleaseStats.release_count).desc()).limit(limit).all()

    return ApiResponse(data={
        "apps": [{"app_id": app[0], "count": app[1]} for app in top_apps]
    })

@stats_router.get("/success-rate", summary="获取成功率")
async def get_success_rate(
    days: int = 30,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=days)

    metrics = db.query(ReleaseMetrics).filter(
        ReleaseMetrics.metric_date >= start_date,
        ReleaseMetrics.metric_date <= end_date
    ).all()

    total_success = sum(m.successful_releases for m in metrics)
    total = sum(m.total_releases for m in metrics)
    rate = (total_success / total * 100) if total > 0 else 0

    return ApiResponse(data={
        "success_rate": round(rate, 2),
        "total": total,
        "success": total_success
    })
