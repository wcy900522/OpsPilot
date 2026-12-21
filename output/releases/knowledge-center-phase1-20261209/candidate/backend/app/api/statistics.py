"""Statistics and dashboard API endpoints."""
from __future__ import annotations

import logging
from typing import Optional
from datetime import datetime, timedelta, timezone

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
from app.services.resource_visibility import resource_display_condition
from app.services.server_resource_filter import running_status_condition
from app.schemas.common import ApiResponse, ok
from app.core.exceptions import AppException
from app.services.rbac_service import RBACService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


def _resource_scope_filters(column, resource_ids: set[int] | None) -> list:
    """Return a SQL scope predicate; ``None`` represents the admin global scope."""
    return [] if resource_ids is None else [column.in_(resource_ids)]


@router.get(
    "/statistics/dashboard",
    response_model=ApiResponse[dict],
    summary="仪表盘统计",
)
def get_dashboard_statistics(
    days: int = Query(1, ge=1, le=365, description="统计天数"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get dashboard statistics."""
    cutoff_time = datetime.now(timezone.utc) - timedelta(days=days)
    view_scope = RBACService.accessible_resource_ids(db, user, "view")
    terminal_scope = RBACService.accessible_resource_ids(db, user, "terminal")
    audit_scope = RBACService.accessible_resource_ids(db, user, "audit")

    # 总资源数（与 dashboard_service.get_summary 口径一致：仅统计在册资源）
    total_resources = db.execute(
        select(func.count()).select_from(CloudResource).where(
            CloudResource.inventory_state == "active",
            resource_display_condition(),
            *_resource_scope_filters(CloudResource.id, view_scope),
        )
    ).scalar()

    # 在线资源
    online_resources = db.execute(
        select(func.count()).select_from(CloudResource).where(
            CloudResource.inventory_state == "active",
            resource_display_condition(),
            running_status_condition(),
            *_resource_scope_filters(CloudResource.id, view_scope),
        )
    ).scalar()

    # 活跃会话
    active_sessions = db.execute(
        select(func.count()).select_from(OpsSession).where(
            OpsSession.status == "online",
            *_resource_scope_filters(OpsSession.resource_id, terminal_scope),
        )
    ).scalar()

    # 今日登录数
    today_logins = db.execute(
        select(func.count()).select_from(OpsLoginLog).where(
            OpsLoginLog.login_at >= cutoff_time,
            *_resource_scope_filters(OpsLoginLog.resource_id, audit_scope),
        )
    ).scalar()

    # 今日命令数
    today_commands = db.execute(
        select(func.count()).select_from(OpsCommandLog).where(
            OpsCommandLog.created_at >= cutoff_time,
            *_resource_scope_filters(OpsCommandLog.resource_id, audit_scope),
        )
    ).scalar()

    # 今日高危命令
    today_risky_commands = db.execute(
        select(func.count()).select_from(OpsCommandLog).where(
            and_(
                OpsCommandLog.created_at >= cutoff_time,
                OpsCommandLog.risk_level == "danger",
                *_resource_scope_filters(OpsCommandLog.resource_id, audit_scope),
            )
        )
    ).scalar()

    # 异常登录
    today_anomalies = db.execute(
        select(func.count()).select_from(OpsLoginLog).where(
            and_(
                OpsLoginLog.login_at >= cutoff_time,
                OpsLoginLog.abnormal_type != None,
                *_resource_scope_filters(OpsLoginLog.resource_id, audit_scope),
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
    days: int = Query(30, ge=1, le=365, description="统计天数"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get login trend data."""
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=days - 1)
    start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    audit_scope = RBACService.accessible_resource_ids(db, user, "audit")

    # Bucket by UTC calendar day in a single query so the response never mixes
    # PostgreSQL's session-timezone date() with Python's UTC date series.
    day_expr = func.date(func.timezone("UTC", OpsLoginLog.login_at))
    rows = db.execute(
        select(day_expr.label("day"), func.count().label("count"))
        .where(OpsLoginLog.login_at >= start_dt, *_resource_scope_filters(OpsLoginLog.resource_id, audit_scope))
        .group_by(day_expr)
    ).all()
    counts = {str(row.day): int(row.count or 0) for row in rows}

    trend_data = []
    for i in range(days):
        date = start_date + timedelta(days=i)
        trend_data.append({
            "date": str(date),
            "count": counts.get(str(date), 0),
        })

    return ok(trend_data)


@router.get(
    "/statistics/command-trend",
    response_model=ApiResponse[list],
    summary="命令趋势",
)
def get_command_trend(
    days: int = Query(30, ge=1, le=365, description="统计天数"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get command trend data."""
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=days - 1)
    start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    audit_scope = RBACService.accessible_resource_ids(db, user, "audit")

    # One grouped query over UTC day + risk level instead of 3 counts per day.
    day_expr = func.date(func.timezone("UTC", OpsCommandLog.created_at))
    rows = db.execute(
        select(day_expr.label("day"), OpsCommandLog.risk_level, func.count().label("count"))
        .where(OpsCommandLog.created_at >= start_dt, *_resource_scope_filters(OpsCommandLog.resource_id, audit_scope))
        .group_by(day_expr, OpsCommandLog.risk_level)
    ).all()
    buckets: dict[str, dict[str, int]] = {}
    for day, risk_level, count in rows:
        bucket = buckets.setdefault(str(day), {"normal": 0, "warning": 0, "danger": 0})
        if risk_level in bucket:
            bucket[risk_level] = int(count or 0)

    trend_data = []
    for i in range(days):
        date = start_date + timedelta(days=i)
        bucket = buckets.get(str(date), {"normal": 0, "warning": 0, "danger": 0})
        trend_data.append({
            "date": str(date),
            "normal_count": bucket["normal"],
            "risky_count": bucket["warning"],
            "danger_count": bucket["danger"],
        })

    return ok(trend_data)


@router.get(
    "/statistics/top-active-users",
    response_model=ApiResponse[list],
    summary="Top 活跃用户",
)
def get_top_active_users(
    limit: int = Query(10, ge=1, le=100),
    days: int = Query(30, ge=1, le=365, description="统计天数"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get top active users."""
    cutoff_time = datetime.now(timezone.utc) - timedelta(days=days)
    audit_scope = RBACService.accessible_resource_ids(db, user, "audit")

    from sqlalchemy import func as sqla_func

    top_users = db.execute(
        select(
            OpsLoginLog.user_id,
            sqla_func.count().label("login_count"),
        ).where(
            OpsLoginLog.login_at >= cutoff_time,
            *_resource_scope_filters(OpsLoginLog.resource_id, audit_scope),
        ).group_by(
            OpsLoginLog.user_id
        ).order_by(
            desc(sqla_func.count())
        ).limit(limit)
    ).all()

    user_ids = [user_id for user_id, _ in top_users if user_id is not None]

    # Batch the name and command-count lookups to avoid a query-per-row N+1.
    usernames = dict(
        db.execute(select(User.id, User.username).where(User.id.in_(user_ids))).all()
    ) if user_ids else {}
    command_counts = dict(
        db.execute(
            select(OpsCommandLog.user_id, func.count())
            .where(
                OpsCommandLog.user_id.in_(user_ids),
                OpsCommandLog.created_at >= cutoff_time,
                *_resource_scope_filters(OpsCommandLog.resource_id, audit_scope),
            )
            .group_by(OpsCommandLog.user_id)
        ).all()
    ) if user_ids else {}

    result = [
        {
            "user_id": user_id,
            "username": usernames.get(user_id) or f"User {user_id}",
            "login_count": login_count or 0,
            "command_count": int(command_counts.get(user_id, 0) or 0),
        }
        for user_id, login_count in top_users
    ]

    return ok(result)


@router.get(
    "/statistics/top-accessed-resources",
    response_model=ApiResponse[list],
    summary="Top 访问资源",
)
def get_top_accessed_resources(
    limit: int = Query(10, ge=1, le=100),
    days: int = Query(30, ge=1, le=365, description="统计天数"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get top accessed resources."""
    cutoff_time = datetime.now(timezone.utc) - timedelta(days=days)
    audit_scope = RBACService.accessible_resource_ids(db, user, "audit")

    from sqlalchemy import func as sqla_func

    top_resources = db.execute(
        select(
            OpsLoginLog.resource_id,
            sqla_func.count().label("login_count"),
        ).where(
            OpsLoginLog.login_at >= cutoff_time,
            *_resource_scope_filters(OpsLoginLog.resource_id, audit_scope),
        ).group_by(
            OpsLoginLog.resource_id
        ).order_by(
            desc(sqla_func.count())
        ).limit(limit)
    ).all()

    resource_ids = [resource_id for resource_id, _ in top_resources if resource_id is not None]

    # Batch the name and command-count lookups to avoid a query-per-row N+1.
    names = dict(
        db.execute(
            select(CloudResource.id, CloudResource.instance_name).where(CloudResource.id.in_(resource_ids))
        ).all()
    ) if resource_ids else {}
    command_counts = dict(
        db.execute(
            select(OpsCommandLog.resource_id, func.count())
            .where(
                OpsCommandLog.resource_id.in_(resource_ids),
                OpsCommandLog.created_at >= cutoff_time,
                *_resource_scope_filters(OpsCommandLog.resource_id, audit_scope),
            )
            .group_by(OpsCommandLog.resource_id)
        ).all()
    ) if resource_ids else {}

    result = [
        {
            "resource_id": resource_id,
            "instance_name": names.get(resource_id) or f"Resource {resource_id}",
            "login_count": login_count or 0,
            "command_count": int(command_counts.get(resource_id, 0) or 0),
        }
        for resource_id, login_count in top_resources
    ]

    return ok(result)


@router.get(
    "/statistics/top-risky-commands",
    response_model=ApiResponse[list],
    summary="Top 高危命令",
)
def get_top_risky_commands(
    limit: int = Query(10, ge=1, le=100),
    days: int = Query(30, ge=1, le=365, description="统计天数"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get top risky commands."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)
    audit_scope = RBACService.accessible_resource_ids(db, user, "audit")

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
                *_resource_scope_filters(OpsCommandLog.resource_id, audit_scope),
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
