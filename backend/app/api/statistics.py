"""Statistics and dashboard API endpoints."""
from __future__ import annotations

import logging
from typing import Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select, and_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.models.operations import (
    OpsSession,
    OpsCommandLog,
    OpsLoginLog,
)
from app.models.cloud_resource import CloudResource
from app.services.server_resource_filter import running_status_condition
from app.schemas.common import ApiResponse, ok
from app.core.exceptions import AppException

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


@router.get(
    "/statistics/dashboard",
    response_model=ApiResponse[dict],
    summary="仪表盘统计",
)
def get_dashboard_statistics(
    days: int = Query(1, description="统计天数"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Get dashboard statistics."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)

    # 总资源数
    total_resources = db.execute(
        select(func.count()).select_from(CloudResource)
    ).scalar()

    # 在线资源
    online_resources = db.execute(
        select(func.count()).select_from(CloudResource).where(
            running_status_condition()
        )
    ).scalar()

    # 活跃会话
    active_sessions = db.execute(
        select(func.count()).select_from(OpsSession).where(
            OpsSession.status == "online"
        )
    ).scalar()

    # 今日登录数
    today_logins = db.execute(
        select(func.count()).select_from(OpsLoginLog).where(
            OpsLoginLog.login_at >= cutoff_time
        )
    ).scalar()

    # 今日命令数
    today_commands = db.execute(
        select(func.count()).select_from(OpsCommandLog).where(
            OpsCommandLog.created_at >= cutoff_time
        )
    ).scalar()

    # 今日高危命令
    today_risky_commands = db.execute(
        select(func.count()).select_from(OpsCommandLog).where(
            and_(
                OpsCommandLog.created_at >= cutoff_time,
                OpsCommandLog.risk_level == "danger",
            )
        )
    ).scalar()

    # 异常登录
    today_anomalies = db.execute(
        select(func.count()).select_from(OpsLoginLog).where(
            and_(
                OpsLoginLog.login_at >= cutoff_time,
                OpsLoginLog.abnormal_type != None,
            )
        )
    ).scalar()

    return ok({
        "totalResources": total_resources or 0,
        "onlineResources": online_resources or 0,
        "activeSessions": active_sessions or 0,
        "todayLogins": today_logins or 0,
        "todayCommands": today_commands or 0,
        "todayRiskyCommands": today_risky_commands or 0,
        "todayAnomalies": today_anomalies or 0,
    })


@router.get(
    "/statistics/login-trend",
    response_model=ApiResponse[list],
    summary="登录趋势",
)
def get_login_trend(
    days: int = Query(30, description="统计天数"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Get login trend data."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)

    trend_data = []
    for i in range(days):
        date = (datetime.utcnow() - timedelta(days=days - i - 1)).date()
        count = db.execute(
            select(func.count()).select_from(OpsLoginLog).where(
                and_(
                    func.date(OpsLoginLog.login_at) == date,
                    OpsLoginLog.login_at >= cutoff_time,
                )
            )
        ).scalar()
        trend_data.append({
            "date": str(date),
            "count": count or 0,
        })

    return ok(trend_data)


@router.get(
    "/statistics/command-trend",
    response_model=ApiResponse[list],
    summary="命令趋势",
)
def get_command_trend(
    days: int = Query(30, description="统计天数"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Get command trend data."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)

    trend_data = []
    for i in range(days):
        date = (datetime.utcnow() - timedelta(days=days - i - 1)).date()

        normal_count = db.execute(
            select(func.count()).select_from(OpsCommandLog).where(
                and_(
                    func.date(OpsCommandLog.created_at) == date,
                    OpsCommandLog.risk_level == "normal",
                    OpsCommandLog.created_at >= cutoff_time,
                )
            )
        ).scalar()

        risky_count = db.execute(
            select(func.count()).select_from(OpsCommandLog).where(
                and_(
                    func.date(OpsCommandLog.created_at) == date,
                    OpsCommandLog.risk_level == "warning",
                    OpsCommandLog.created_at >= cutoff_time,
                )
            )
        ).scalar()

        danger_count = db.execute(
            select(func.count()).select_from(OpsCommandLog).where(
                and_(
                    func.date(OpsCommandLog.created_at) == date,
                    OpsCommandLog.risk_level == "danger",
                    OpsCommandLog.created_at >= cutoff_time,
                )
            )
        ).scalar()

        trend_data.append({
            "date": str(date),
            "normal_count": normal_count or 0,
            "risky_count": risky_count or 0,
            "danger_count": danger_count or 0,
        })

    return ok(trend_data)


@router.get(
    "/statistics/top-active-users",
    response_model=ApiResponse[list],
    summary="Top 活跃用户",
)
def get_top_active_users(
    limit: int = Query(10, ge=1, le=100),
    days: int = Query(30, description="统计天数"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Get top active users."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)

    from sqlalchemy import func as sqla_func

    top_users = db.execute(
        select(
            OpsLoginLog.user_id,
            sqla_func.count().label("login_count"),
        ).where(
            OpsLoginLog.login_at >= cutoff_time
        ).group_by(
            OpsLoginLog.user_id
        ).order_by(
            desc(sqla_func.count())
        ).limit(limit)
    ).all()

    result = []
    for user_id, login_count in top_users:
        user = db.query(User).filter_by(id=user_id).first()
        command_count = db.execute(
            select(func.count()).select_from(OpsCommandLog).where(
                and_(
                    OpsCommandLog.user_id == user_id,
                    OpsCommandLog.created_at >= cutoff_time,
                )
            )
        ).scalar()

        result.append({
            "user_id": user_id,
            "username": user.username if user else f"User {user_id}",
            "login_count": login_count or 0,
            "command_count": command_count or 0,
        })

    return ok(result)


@router.get(
    "/statistics/top-accessed-resources",
    response_model=ApiResponse[list],
    summary="Top 访问资源",
)
def get_top_accessed_resources(
    limit: int = Query(10, ge=1, le=100),
    days: int = Query(30, description="统计天数"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Get top accessed resources."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)

    from sqlalchemy import func as sqla_func

    top_resources = db.execute(
        select(
            OpsLoginLog.resource_id,
            sqla_func.count().label("login_count"),
        ).where(
            OpsLoginLog.login_at >= cutoff_time
        ).group_by(
            OpsLoginLog.resource_id
        ).order_by(
            desc(sqla_func.count())
        ).limit(limit)
    ).all()

    result = []
    for resource_id, login_count in top_resources:
        resource = db.query(CloudResource).filter_by(id=resource_id).first()
        command_count = db.execute(
            select(func.count()).select_from(OpsCommandLog).where(
                and_(
                    OpsCommandLog.resource_id == resource_id,
                    OpsCommandLog.created_at >= cutoff_time,
                )
            )
        ).scalar()

        result.append({
            "resource_id": resource_id,
            "instance_name": resource.instance_name if resource else f"Resource {resource_id}",
            "login_count": login_count or 0,
            "command_count": command_count or 0,
        })

    return ok(result)


@router.get(
    "/statistics/top-risky-commands",
    response_model=ApiResponse[list],
    summary="Top 高危命令",
)
def get_top_risky_commands(
    limit: int = Query(10, ge=1, le=100),
    days: int = Query(30, description="统计天数"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Get top risky commands."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)

    from sqlalchemy import func as sqla_func

    top_commands = db.execute(
        select(
            OpsCommandLog.command,
            OpsCommandLog.risk_level,
            sqla_func.count().label("count"),
        ).where(
            and_(
                OpsCommandLog.created_at >= cutoff_time,
                OpsCommandLog.risk_level != "normal",
            )
        ).group_by(
            OpsCommandLog.command,
            OpsCommandLog.risk_level,
        ).order_by(
            desc(sqla_func.count())
        ).limit(limit)
    ).all()

    result = [
        {
            "command": cmd,
            "risk_level": risk_level,
            "count": count or 0,
        }
        for cmd, risk_level, count in top_commands
    ]

    return ok(result)
