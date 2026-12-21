"""Audit API endpoints for command and login logs."""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, case, desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.user import User
from app.models.operations import OpsCommandLog, OpsLoginLog
from app.schemas.common import ApiResponse, Page, ok
from app.core.audit_change import record_audit_change
from app.services.audit_detector import RiskyCommandDetector
from app.services.rbac_service import RBACService
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


def _audit_resource_scope(
    db: Session, user: User, resource_id: int | None = None
) -> set[int] | None:
    if resource_id is not None:
        RBACService.require_resource_access(db, user, resource_id, "audit")
        return {resource_id}
    return RBACService.accessible_resource_ids(db, user, "audit")


def _command_log_with_audit_access(db: Session, user: User, log_id: int) -> OpsCommandLog:
    log = db.get(OpsCommandLog, log_id)
    if not log:
        from app.core.exceptions import AppException
        raise AppException("Log not found", status_code=404)
    RBACService.require_resource_access(db, user, log.resource_id, "audit")
    return log


def _audit_command_risk_snapshot(log: OpsCommandLog) -> dict:
    """Allowlisted state for risk-classification changes, excluding output."""
    return {
        "id": log.id,
        "session_id": log.session_id,
        "user_id": log.user_id,
        "resource_id": log.resource_id,
        "risk_level": log.risk_level,
        "risk_reason": log.risk_reason,
        "exit_code": log.exit_code,
    }


@router.get(
    "/command-logs-v2",
    response_model=ApiResponse[Page[dict]],
    summary="命令审计日志",
)
def list_command_logs_v2(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="搜索命令"),
    user_id: Optional[int] = Query(None),
    resource_id: Optional[int] = Query(None),
    risk_level: Optional[str] = Query(None),
    start_time: Optional[str] = Query(None),
    end_time: Optional[str] = Query(None),
):
    """List command audit logs with filtering."""
    query = select(OpsCommandLog)
    resource_ids = _audit_resource_scope(db, user, resource_id)
    if resource_ids is not None:
        query = query.where(OpsCommandLog.resource_id.in_(resource_ids))

    # 应用筛选
    if keyword:
        query = query.where(OpsCommandLog.command.ilike(f"%{keyword}%"))
    if user_id:
        query = query.where(OpsCommandLog.user_id == user_id)
    if resource_id:
        query = query.where(OpsCommandLog.resource_id == resource_id)
    if risk_level:
        query = query.where(OpsCommandLog.risk_level == risk_level)
    if start_time:
        start = datetime.fromisoformat(start_time)
        query = query.where(OpsCommandLog.created_at >= start)
    if end_time:
        end = datetime.fromisoformat(end_time)
        query = query.where(OpsCommandLog.created_at <= end)

    # 计数
    count_query = select(func.count()).select_from(OpsCommandLog)
    if resource_ids is not None:
        count_query = count_query.where(OpsCommandLog.resource_id.in_(resource_ids))
    if keyword:
        count_query = count_query.where(OpsCommandLog.command.ilike(f"%{keyword}%"))
    if user_id:
        count_query = count_query.where(OpsCommandLog.user_id == user_id)
    if resource_id:
        count_query = count_query.where(OpsCommandLog.resource_id == resource_id)
    if risk_level:
        count_query = count_query.where(OpsCommandLog.risk_level == risk_level)
    if start_time:
        count_query = count_query.where(OpsCommandLog.created_at >= datetime.fromisoformat(start_time))
    if end_time:
        count_query = count_query.where(OpsCommandLog.created_at <= datetime.fromisoformat(end_time))
    total = db.execute(count_query).scalar()

    # 分页和排序
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(desc(OpsCommandLog.created_at))

    logs = db.execute(query).scalars().all()

    items = [
        {
            "id": log.id,
            "command": log.command,
            "user_id": log.user_id,
            "resource_id": log.resource_id,
            "result": log.result,
            "exit_code": log.exit_code,
            "risk_level": log.risk_level,
            "risk_reason": log.risk_reason,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in logs
    ]

    return ok(Page.create(items=items, total=total or 0, page=page, page_size=page_size))


@router.get(
    "/command-logs/statistics",
    response_model=ApiResponse[dict],
    summary="命令统计",
)
def get_command_statistics(
    days: int = Query(30, ge=1, le=365, description="天数"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Get command statistics before dynamic log-id routes are matched."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)
    resource_ids = _audit_resource_scope(db, user)
    filters = [OpsCommandLog.created_at >= cutoff_time]
    if resource_ids is not None:
        filters.append(OpsCommandLog.resource_id.in_(resource_ids))

    total, risky, danger = db.execute(
        select(
            func.count(OpsCommandLog.id),
            func.count(case((OpsCommandLog.risk_level != "normal", OpsCommandLog.id))),
            func.count(case((OpsCommandLog.risk_level == "danger", OpsCommandLog.id))),
        ).where(*filters)
    ).one()
    total = total or 0
    risky = risky or 0
    danger = danger or 0

    return ok({
        "total_commands": total,
        "risky_commands": risky,
        "danger_commands": danger,
        "danger_percentage": round((risky / total * 100) if total > 0 else 0, 2),
        "normal_percentage": round(((total - risky) / total * 100) if total > 0 else 0, 2),
    })


@router.get(
    "/command-logs/risky-rules",
    response_model=ApiResponse[dict],
    summary="获取高危规则",
)
def get_risky_rules(
    _: User = Depends(require_permission("ops", "audit_read")),
):
    """Get risky command detection rules before dynamic log-id routes."""
    return ok({
        "rules": [
            {"pattern": pattern, "risk_level": level, "reason": reason}
            for pattern, level, reason in RiskyCommandDetector.DEFAULT_RISKY_PATTERNS
        ]
    })


@router.get(
    "/command-logs-v2/risky-rules",
    response_model=ApiResponse[dict],
    summary="获取高危规则",
)
def get_v2_risky_rules(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "audit_read")),
):
    """Get risky command detection rules before dynamic log-id routes."""
    from app.services.command_audit_service import CommandAuditService

    service = CommandAuditService(db)
    rules = service.get_risky_rules()

    return ok({"rules": rules})


@router.get(
    "/command-logs-v2/statistics",
    response_model=ApiResponse[dict],
    summary="命令统计",
)
def get_v2_command_statistics(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
    days: int = Query(30, ge=1, le=365),
):
    """Get command statistics before dynamic log-id routes."""
    from app.services.command_audit_service import CommandAuditService

    service = CommandAuditService(db)
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(days=days)

    stats = service.get_statistics(start_time, end_time, _audit_resource_scope(db, user))

    return ok(stats)


@router.get(
    "/command-logs-v2/{log_id}",
    response_model=ApiResponse[dict],
    summary="命令日志详情",
)
def get_command_log(
    log_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Get command log details."""
    log = _command_log_with_audit_access(db, user, log_id)

    return ok({
        "id": log.id,
        "command": log.command,
        "result": log.result,
        "exit_code": log.exit_code,
        "risk_level": log.risk_level,
        "risk_reason": log.risk_reason,
        "created_at": log.created_at.isoformat() if log.created_at else None,
    })


@router.get(
    "/login-logs",
    response_model=ApiResponse[Page[dict]],
    summary="登录审计日志",
)
def list_login_logs(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user_id: Optional[int] = Query(None),
    resource_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None, description="success|failed"),
    anomaly_type: Optional[str] = Query(None),
    start_time: Optional[str] = Query(None),
    end_time: Optional[str] = Query(None),
):
    """List login audit logs."""
    query = select(OpsLoginLog).options(joinedload(OpsLoginLog.user))
    resource_ids = _audit_resource_scope(db, user, resource_id)
    if resource_ids is not None:
        query = query.where(OpsLoginLog.resource_id.in_(resource_ids))

    if user_id:
        query = query.where(OpsLoginLog.user_id == user_id)
    if resource_id:
        query = query.where(OpsLoginLog.resource_id == resource_id)
    if status:
        query = query.where(OpsLoginLog.status == status)
    if anomaly_type:
        query = query.where(OpsLoginLog.abnormal_type == anomaly_type)
    if start_time:
        start = datetime.fromisoformat(start_time)
        query = query.where(OpsLoginLog.login_at >= start)
    if end_time:
        end = datetime.fromisoformat(end_time)
        query = query.where(OpsLoginLog.login_at <= end)

    # 计数
    count_query = select(func.count()).select_from(OpsLoginLog)
    if resource_ids is not None:
        count_query = count_query.where(OpsLoginLog.resource_id.in_(resource_ids))
    if user_id:
        count_query = count_query.where(OpsLoginLog.user_id == user_id)
    if resource_id:
        count_query = count_query.where(OpsLoginLog.resource_id == resource_id)
    if status:
        count_query = count_query.where(OpsLoginLog.status == status)
    if anomaly_type:
        count_query = count_query.where(OpsLoginLog.abnormal_type == anomaly_type)
    if start_time:
        count_query = count_query.where(OpsLoginLog.login_at >= datetime.fromisoformat(start_time))
    if end_time:
        count_query = count_query.where(OpsLoginLog.login_at <= datetime.fromisoformat(end_time))
    total = db.execute(count_query).scalar()

    # 分页
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(desc(OpsLoginLog.login_at))

    logs = db.execute(query).scalars().all()

    items = [
        {
            "id": log.id,
            "user_id": log.user_id,
            "resource_id": log.resource_id,
            "username": log.user.username if log.user else None,
            "status": log.status,
            "login_at": log.login_at.isoformat() if log.login_at else None,
            "logout_at": log.logout_at.isoformat() if log.logout_at else None,
            "duration_seconds": log.duration_seconds,
            "client_ip": log.client_ip,
            "anomaly_type": log.abnormal_type,
        }
        for log in logs
    ]

    return ok(Page.create(items=items, total=total or 0, page=page, page_size=page_size))


@router.post(
    "/login-logs/detect-anomalies",
    response_model=ApiResponse[dict],
    summary="检测异常登录",
)
def detect_login_anomalies(
    lookback_days: int = Query(30, description="回溯天数"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Detect anomalous login patterns."""
    anomalies = []

    cutoff_time = datetime.utcnow() - timedelta(days=lookback_days)
    resource_ids = _audit_resource_scope(db, user)
    scope_filters = [] if resource_ids is None else [OpsLoginLog.resource_id.in_(resource_ids)]
    logs = db.execute(select(OpsLoginLog).where(
        OpsLoginLog.login_at >= cutoff_time, *scope_filters
    )).scalars().all()

    # The legacy implementation called three aggregate queries for every log
    # examined. These aggregates have a common, request-wide time window, so
    # compute them once and preserve the same priority of anomaly types.
    now = datetime.utcnow()
    failed_users = set(db.execute(
        select(OpsLoginLog.user_id)
        .where(
            OpsLoginLog.status == "failed",
            OpsLoginLog.login_at >= now - timedelta(minutes=10),
            *scope_filters,
        )
        .group_by(OpsLoginLog.user_id)
        .having(func.count(OpsLoginLog.id) >= 3)
    ).scalars())
    known_locations = set(db.execute(
        select(OpsLoginLog.user_id, OpsLoginLog.client_ip)
        .where(OpsLoginLog.login_at >= now - timedelta(days=30), *scope_filters)
        .group_by(OpsLoginLog.user_id, OpsLoginLog.client_ip)
    ).all())
    frequent_users = set(db.execute(
        select(OpsLoginLog.user_id)
        .where(
            OpsLoginLog.status == "success",
            OpsLoginLog.login_at >= now - timedelta(minutes=60),
            *scope_filters,
        )
        .group_by(OpsLoginLog.user_id)
        .having(func.count(OpsLoginLog.id) >= 10)
    ).scalars())

    for log in logs:
        anomaly = None
        if log.user_id in failed_users:
            anomaly = "failed_attempts"
        elif (log.user_id, log.client_ip) not in known_locations:
            anomaly = "unusual_location"
        elif log.user_id in frequent_users:
            anomaly = "high_frequency"
        elif log.login_at and (
            log.login_at.hour < 9
            or log.login_at.hour >= 18
            or log.login_at.weekday() >= 5
        ):
            anomaly = "off_hours"
        if anomaly:
            anomalies.append({
                "log_id": log.id,
                "user_id": log.user_id,
                "anomaly_type": anomaly,
                "risk_score": 0.8,
            })

    return ok({"anomalies": anomalies, "total": len(anomalies)})


@router.get(
    "/command-logs/statistics-legacy",
    response_model=ApiResponse[dict],
    summary="命令统计",
)
def get_legacy_command_statistics(
    days: int = Query(30, description="天数"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Get command statistics."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)
    resource_ids = _audit_resource_scope(db, user)
    filters = [OpsCommandLog.created_at >= cutoff_time]
    if resource_ids is not None:
        filters.append(OpsCommandLog.resource_id.in_(resource_ids))

    total, risky, danger = db.execute(
        select(
            func.count(OpsCommandLog.id),
            func.count(case((OpsCommandLog.risk_level != "normal", OpsCommandLog.id))),
            func.count(case((OpsCommandLog.risk_level == "danger", OpsCommandLog.id))),
        ).where(*filters)
    ).one()
    total = total or 0
    risky = risky or 0
    danger = danger or 0

    return ok({
        "total_commands": total,
        "risky_commands": risky,
        "danger_commands": danger,
        "danger_percentage": round((risky / total * 100) if total > 0 else 0, 2),
        "normal_percentage": round(((total - risky) / total * 100) if total > 0 else 0, 2),
    })


@router.get(
    "/login-logs/statistics",
    response_model=ApiResponse[dict],
    summary="登录统计",
)
def get_login_statistics(
    days: int = Query(30, description="天数"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Get login statistics."""
    cutoff_time = datetime.utcnow() - timedelta(days=days)
    resource_ids = _audit_resource_scope(db, user)
    filters = [OpsLoginLog.login_at >= cutoff_time]
    if resource_ids is not None:
        filters.append(OpsLoginLog.resource_id.in_(resource_ids))

    total, success = db.execute(
        select(
            func.count(OpsLoginLog.id),
            func.count(case((OpsLoginLog.status == "success", OpsLoginLog.id))),
        ).where(*filters)
    ).one()
    total = total or 0
    success = success or 0

    failed = total - success

    return ok({
        "total_logins": total,
        "success_logins": success,
        "failed_logins": failed,
        "success_rate": round((success / total * 100) if total > 0 else 0, 2),
    })


# ============================================================================
# Command Audit Endpoints
# ============================================================================


@router.get(
    "/command-logs",
    response_model=ApiResponse[Page],
    summary="命令审计日志列表",
)
def list_command_logs(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="搜索命令"),
    user_id: Optional[int] = Query(None),
    resource_id: Optional[int] = Query(None),
    risk_level: Optional[str] = Query(None),
    start_time: Optional[str] = Query(None),
    end_time: Optional[str] = Query(None),
    sort_by: str = Query("created_at"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
):
    """List command logs."""
    from app.services.command_audit_service import CommandAuditService
    from datetime import datetime

    service = CommandAuditService(db)
    resource_ids = _audit_resource_scope(db, user, resource_id)

    # Parse timestamps
    start = None
    end = None
    if start_time:
        try:
            start = datetime.fromisoformat(start_time)
        except ValueError:
            pass
    if end_time:
        try:
            end = datetime.fromisoformat(end_time)
        except ValueError:
            pass

    result = service.list_command_logs(
        page=page,
        page_size=page_size,
        resource_ids=resource_ids,
        keyword=keyword,
        user_id=user_id,
        resource_id=resource_id,
        risk_level=risk_level,
        start_time=start,
        end_time=end,
        sort_by=sort_by,
        order=order,
    )

    result.items = [
        {
            "id": log.id,
            "session_id": log.session_id,
            "user_id": log.user_id,
            "resource_id": log.resource_id,
            "command": log.command,
            "result": log.result,
            "exit_code": log.exit_code,
            "risk_level": log.risk_level,
            "risk_reason": log.risk_reason,
            "client_ip": log.client_ip,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in result.items
    ]

    return ok(result)


@router.get(
    "/command-logs/{log_id}",
    response_model=ApiResponse[dict],
    summary="命令日志详情",
)
def get_command_log(
    log_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Get command log details."""
    from app.services.command_audit_service import CommandAuditService

    service = CommandAuditService(db)
    log = _command_log_with_audit_access(db, user, log_id)

    return ok({
        "id": log.id,
        "session_id": log.session_id,
        "user_id": log.user_id,
        "resource_id": log.resource_id,
        "command": log.command,
        "result": log.result,
        "exit_code": log.exit_code,
        "risk_level": log.risk_level,
        "risk_reason": log.risk_reason,
        "client_ip": log.client_ip,
        "created_at": log.created_at.isoformat() if log.created_at else None,
    })


@router.post(
    "/command-logs-v2/{log_id}/mark-risky",
    response_model=ApiResponse[dict],
    summary="标记高危命令",
)
def mark_risky(
    log_id: int,
    request: Request,
    risk_level: str = Query("warning"),
    risk_reason: str = Query(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Mark command as risky."""
    from app.services.command_audit_service import CommandAuditService

    service = CommandAuditService(db)
    before = _audit_command_risk_snapshot(_command_log_with_audit_access(db, user, log_id))
    log = service.mark_risky(log_id, risk_level, risk_reason)
    record_audit_change(
        request,
        entity="command_audit_risk",
        entity_id=log.id,
        before=before,
        after=_audit_command_risk_snapshot(log),
    )

    return ok({"message": "Command marked as risky"})


@router.post(
    "/command-logs-v2/{log_id}/unmark-risky",
    response_model=ApiResponse[dict],
    summary="取消高危标记",
)
def unmark_risky(
    log_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Remove risky marking."""
    from app.services.command_audit_service import CommandAuditService

    service = CommandAuditService(db)
    before = _audit_command_risk_snapshot(_command_log_with_audit_access(db, user, log_id))
    log = service.unmark_risky(log_id)
    record_audit_change(
        request,
        entity="command_audit_risk",
        entity_id=log.id,
        before=before,
        after=_audit_command_risk_snapshot(log),
    )

    return ok({"message": "Risky marking removed"})
