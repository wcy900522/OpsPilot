"""Dashboard aggregation service (feeds the home overview / big-screen)."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import logging
from typing import List

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.models.automation import AutomationExecution
from app.models.ci_platform import CIPlatform
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudResourceOperation, CloudResourceTask
from app.models.enums import CloudType, ResourceStatus, ResourceType
from app.models.k8s import K8sCluster
from app.models.kubernetes_event import KubernetesEventRecord
from app.models.monitoring import MonitorAlert, MonitorDatasource
from app.models.platform_health import PlatformHealthSnapshot
from app.models.finops import ApplicationResourceBinding
from app.models.release_process import ReleaseProcess
from app.models.sync_task import SyncTask
from app.models.user import User
from app.schemas.dashboard import (
    CloudDistributionItem,
    CostByCloud,
    CostItemOut,
    CostOut,
    GovernanceMetric,
    GovernanceOut,
    ProductByCloud,
    ProductsOut,
    RegionOperationItem,
    RegionStat,
    ResourceTypeStat,
    SummaryOut,
    TrendPoint,
)
from app.services.providers import provider_from_account
from app.services.platform_health_service import SERVICE_CATALOG
from app.services.finops_service import FinOpsService
from app.services.kubernetes_access_service import KubernetesAccessService
from app.utils.regions import region_label


logger = logging.getLogger(__name__)


def _count(db: Session, model, *conditions) -> int:
    return int(db.scalar(select(func.count(model.id)).where(*conditions)) or 0)


def _as_iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _service_state(*, configured: int, healthy: int, failed: int = 0) -> str:
    if configured <= 0:
        return "unconfigured"
    if healthy <= 0:
        return "unavailable"
    if failed > 0 or healthy < configured:
        return "degraded"
    return "healthy"


def get_operations_summary(db: Session) -> dict:
    """Cross-domain operator summary used by the home cockpit.

    This endpoint deliberately exposes operational signals only. Inventory
    composition and financial amounts remain owned by Cloud Resources and
    FinOps respectively.
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)
    active_alerts = _count(
        db,
        MonitorAlert,
        MonitorAlert.is_deleted.is_(False),
        MonitorAlert.status.in_(["firing", "active"]),
    )
    critical_alerts = _count(
        db,
        MonitorAlert,
        MonitorAlert.is_deleted.is_(False),
        MonitorAlert.status.in_(["firing", "active"]),
        MonitorAlert.severity.in_(["critical", "fatal"]),
    )
    sync_failures = _count(
        db,
        SyncTask,
        SyncTask.status == "failed",
        SyncTask.start_time >= cutoff,
    )
    cloud_task_backlog = _count(
        db,
        CloudResourceTask,
        CloudResourceTask.status.in_(["queued", "running"]),
    )
    cloud_operation_failures = _count(
        db,
        CloudResourceOperation,
        CloudResourceOperation.status == "failed",
        CloudResourceOperation.created_at >= cutoff,
    )
    automation_failures = _count(
        db,
        AutomationExecution,
        AutomationExecution.status == "failed",
        AutomationExecution.created_at >= cutoff,
    )
    release_failures = _count(
        db,
        ReleaseProcess,
        ReleaseProcess.status == "failed",
        ReleaseProcess.created_at >= cutoff,
    )
    rollbacks = _count(
        db,
        ReleaseProcess,
        ReleaseProcess.rollback_status.notin_(["none", "pending"]),
        ReleaseProcess.created_at >= cutoff,
    )
    health_rows = {
        row.service_key: row
        for row in db.execute(select(PlatformHealthSnapshot).where(
            PlatformHealthSnapshot.service_key.in_(["kubernetes", "monitoring"])
        )).scalars().all()
    }
    k8s_health = health_rows.get("kubernetes")
    monitoring_health = health_rows.get("monitoring")
    k8s_payload = (k8s_health.payload or {}) if k8s_health else {}
    monitoring_payload = (monitoring_health.payload or {}) if monitoring_health else {}
    configured_clusters = int(k8s_payload.get("configured") or 0)
    k8s_fresh = bool(k8s_health and _aware_health_time(k8s_health.expires_at) > now)
    monitoring_fresh = bool(monitoring_health and _aware_health_time(monitoring_health.expires_at) > now)
    healthy_clusters = int(k8s_payload.get("healthy") or 0) if k8s_fresh else 0
    enabled_datasources = int(monitoring_payload.get("configured") or 0)
    active_datasources = int(monitoring_payload.get("healthy") or 0) if monitoring_fresh else 0
    return {
        "observed_at": now.isoformat(),
        "window_hours": 24,
        "alerts": {"active": active_alerts, "critical": critical_alerts},
        "cloud_sync": {"failed": sync_failures},
        "cloud_operations": {
            "backlog": cloud_task_backlog,
            "failed": cloud_operation_failures,
        },
        "automation": {"failed": automation_failures},
        "delivery": {"failed": release_failures, "rollback": rollbacks},
        "kubernetes": {
            "configured": configured_clusters,
            "unhealthy": max(configured_clusters - healthy_clusters, 0),
            "health_source": "active_ttl_snapshot",
            "status": ("degraded" if not k8s_fresh and k8s_health and k8s_health.status != "unconfigured" else k8s_health.status) if k8s_health else "unknown",
        },
        "monitoring": {
            "configured": enabled_datasources,
            "healthy": active_datasources,
            "health_source": "active_ttl_snapshot",
            "status": ("degraded" if not monitoring_fresh and monitoring_health and monitoring_health.status != "unconfigured" else monitoring_health.status) if monitoring_health else "unknown",
        },
    }


def get_activity_feed(db: Session, limit: int = 30, user: User | None = None) -> dict:
    """Return a bounded, source-linked operational timeline."""
    per_source = max(5, min(limit, 50))
    items: list[dict] = []
    for row in db.execute(
        select(MonitorAlert)
        .where(MonitorAlert.is_deleted.is_(False))
        .order_by(MonitorAlert.starts_at.desc(), MonitorAlert.id.desc())
        .limit(per_source)
    ).scalars():
        occurred_at = row.starts_at or row.created_at
        items.append({
            "source_type": "alert",
            "source_id": row.id,
            "title": row.name,
            "summary": row.summary or row.description,
            "status": row.status,
            "severity": row.severity,
            "occurred_at": _as_iso(occurred_at),
            "route": "/monitoring/alerts",
            "target": {"path": "/monitoring/alerts", "query": {"status": row.status}},
        })
    for row in db.execute(
        select(SyncTask).order_by(SyncTask.start_time.desc(), SyncTask.id.desc()).limit(per_source)
    ).scalars():
        items.append({
            "source_type": "cloud_sync",
            "source_id": row.id,
            "title": f"云账号 #{row.account_id} 资源同步",
            "summary": row.error_message or f"发现 {row.resource_count} 项，成功 {row.success_count} 项",
            "status": row.status,
            "severity": "danger" if row.status == "failed" else "info",
            "occurred_at": _as_iso(row.start_time),
            "route": "/cmdb/sync-tasks",
            "target": {"path": "/cmdb/sync-tasks", "query": {"status": row.status}},
        })
    for row in db.execute(
        select(CloudResourceOperation)
        .order_by(CloudResourceOperation.created_at.desc(), CloudResourceOperation.id.desc())
        .limit(per_source)
    ).scalars():
        items.append({
            "source_type": "cloud_operation",
            "source_id": row.id,
            "title": f"云资源操作 · {row.operation}",
            "summary": row.error_message or row.resource_type or row.cloud_type,
            "status": row.status,
            "severity": "danger" if row.status == "failed" else "info",
            "occurred_at": _as_iso(row.created_at),
            "route": "/cloud-resource-center/operations",
            "target": {"path": "/cloud-resource-center/operations", "query": {"status": row.status}},
        })
    for row in db.execute(
        select(AutomationExecution)
        .order_by(AutomationExecution.created_at.desc(), AutomationExecution.id.desc())
        .limit(per_source)
    ).scalars():
        items.append({
            "source_type": "automation",
            "source_id": row.id,
            "title": f"自动化执行 · {row.execution_id}",
            "summary": row.error_message or row.trigger_type,
            "status": row.status,
            "severity": "danger" if row.status == "failed" else "info",
            "occurred_at": _as_iso(row.created_at),
            "route": "/automation/history",
            "target": {"path": "/automation/executions", "query": {"status": row.status, "view": "history"}},
        })
    for row in db.execute(
        select(ReleaseProcess)
        .order_by(ReleaseProcess.created_at.desc(), ReleaseProcess.id.desc())
        .limit(per_source)
    ).scalars():
        items.append({
            "source_type": "delivery",
            "source_id": row.id,
            "title": f"发布流程 · {row.version or row.build_number or row.id}",
            "summary": row.release_notes or row.branch or row.release_type,
            "status": row.status,
            "severity": "danger" if row.status == "failed" else "info",
            "occurred_at": _as_iso(row.created_at),
            "route": "/cicd/history",
            "target": {"path": "/cicd/history", "query": {"status": row.status}},
        })
    if user is not None:
        k8s_filters = []
        scope_filter = KubernetesAccessService.sql_scope_filter(
            db, user, KubernetesEventRecord.cluster_id, KubernetesEventRecord.namespace,
        )
        if scope_filter is not None:
            k8s_filters.append(scope_filter)
        for row in db.execute(
            select(KubernetesEventRecord)
            .where(*k8s_filters)
            .order_by(KubernetesEventRecord.last_event_at.desc(), KubernetesEventRecord.id.desc())
            .limit(per_source)
        ).scalars():
            items.append({
                "source_type": "kubernetes",
                "source_id": row.id,
                "title": f"{row.reason or row.event_type} · {row.regarding_name or row.event_name}",
                "summary": row.message,
                "status": "warning" if row.event_type.lower() == "warning" else "active",
                "severity": "warning" if row.event_type.lower() == "warning" else "info",
                "occurred_at": _as_iso(row.last_event_at),
                "route": "/kubernetes/events",
                "target": {
                    "path": "/kubernetes/events",
                    "query": {
                        "cluster_id": row.cluster_id,
                        **({"namespace": row.namespace} if row.namespace else {}),
                    },
                },
            })
    items.sort(key=lambda item: item.get("occurred_at") or "", reverse=True)
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "items": items[:limit],
    }


def _aware_health_time(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def get_service_health(db: Session) -> dict:
    """Read active health facts only; external probes never run in requests."""
    now = datetime.now(timezone.utc)
    rows = {
        row.service_key: row
        for row in db.execute(select(PlatformHealthSnapshot)).scalars().all()
    }
    services = []
    for key, metadata in SERVICE_CATALOG.items():
        row = rows.get(key)
        if row is None:
            services.append({
                "key": key,
                "name": metadata["name"],
                "status": "unknown",
                "detail": "等待后台主动健康探测",
                "observed_at": None,
                "expires_at": None,
                "latency_ms": None,
                "source": "active_ttl_snapshot",
                "freshness": "missing",
                "error": None,
                "route": metadata["route"],
            })
            continue
        stale = _aware_health_time(row.expires_at) <= now
        services.append({
            "key": key,
            "name": row.service_name,
            "status": "degraded" if stale and row.status != "unconfigured" else row.status,
            "detail": f"健康快照已过期；{row.detail or '等待下一次探测'}" if stale else row.detail,
            "observed_at": row.observed_at.isoformat(),
            "expires_at": row.expires_at.isoformat(),
            "latency_ms": row.latency_ms,
            "source": row.source,
            "freshness": "stale" if stale else "fresh",
            "error": row.error,
            "route": metadata["route"],
        })
    return {"observed_at": now.isoformat(), "source": "active_ttl_snapshot", "items": services}


def get_governance_summary(db: Session, *, user: User) -> dict:
    """Return decision counts only while delegating all cost logic to FinOps."""
    now = datetime.now(timezone.utc)
    try:
        system_ids, application_ids = FinOpsService.data_scope(
            db, user_id=user.id, role=user.role,
        )
        summary = FinOpsService.executive_summary(
            db, system_ids=system_ids, application_ids=application_ids,
        )
        recommendation_stats = summary.get("recommendations") or {}
        optimization_count = sum(
            int(recommendation_stats.get(status) or 0)
            for status in ("open", "approved")
        )
        return {
            "observed_at": now.isoformat(),
            "source": "finops_canonical_fact",
            "available": True,
            "budget_warning_count": int(summary.get("budget_warning_count") or 0),
            "cost_anomaly_count": len(summary.get("cost_anomalies") or []),
            "optimization_count": optimization_count,
            "error": None,
        }
    except Exception:  # noqa: BLE001 - cockpit degrades without leaking financial internals
        logger.exception("Failed to build scoped FinOps governance summary")
        return {
            "observed_at": now.isoformat(),
            "source": "finops_canonical_fact",
            "available": False,
            "budget_warning_count": None,
            "cost_anomaly_count": None,
            "optimization_count": None,
            "error": "成本治理摘要暂不可用",
        }


def _aware_signal_time(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _trend_points(
    timestamps: list[datetime | None], *, bucket_starts: list[datetime], bucket_minutes: int,
) -> list[dict]:
    counts = [0 for _ in bucket_starts]
    first = bucket_starts[0]
    step_seconds = bucket_minutes * 60
    for raw in timestamps:
        value = _aware_signal_time(raw)
        if value is None or value < first:
            continue
        index = int((value - first).total_seconds() // step_seconds)
        if 0 <= index < len(counts):
            counts[index] += 1
    return [
        {"bucket": bucket.isoformat(), "value": counts[index]}
        for index, bucket in enumerate(bucket_starts)
    ]


def get_signal_trends(
    db: Session,
    *,
    user: User,
    hours: int = 24,
    bucket_minutes: int = 60,
) -> dict:
    """Build bounded occurrence trends from canonical operational event times."""
    now = datetime.now(timezone.utc)
    bucket_count = max(1, (hours * 60 + bucket_minutes - 1) // bucket_minutes)
    latest_bucket = now.replace(
        minute=(now.minute // bucket_minutes) * bucket_minutes if bucket_minutes < 60 else 0,
        second=0,
        microsecond=0,
    )
    if bucket_minutes >= 60:
        total_minutes = latest_bucket.hour * 60 + now.minute
        floored_minutes = total_minutes - (total_minutes % bucket_minutes)
        latest_bucket = latest_bucket.replace(hour=0) + timedelta(minutes=floored_minutes)
    first_bucket = latest_bucket - timedelta(minutes=bucket_minutes * (bucket_count - 1))
    bucket_starts = [
        first_bucket + timedelta(minutes=bucket_minutes * index)
        for index in range(bucket_count)
    ]

    alert_times = list(db.execute(
        select(MonitorAlert.starts_at).where(
            MonitorAlert.is_deleted.is_(False),
            MonitorAlert.severity.in_(["critical", "fatal"]),
            MonitorAlert.starts_at >= first_bucket,
        )
    ).scalars().all())
    sync_times = list(db.execute(
        select(SyncTask.start_time).where(
            SyncTask.status == "failed", SyncTask.start_time >= first_bucket,
        )
    ).scalars().all())
    execution_times = list(db.execute(
        select(CloudResourceOperation.created_at).where(
            CloudResourceOperation.status == "failed",
            CloudResourceOperation.created_at >= first_bucket,
        )
    ).scalars().all())
    execution_times.extend(db.execute(
        select(AutomationExecution.created_at).where(
            AutomationExecution.status == "failed",
            AutomationExecution.created_at >= first_bucket,
        )
    ).scalars().all())
    execution_times.extend(db.execute(
        select(ReleaseProcess.created_at).where(
            ReleaseProcess.status == "failed",
            ReleaseProcess.created_at >= first_bucket,
        )
    ).scalars().all())

    k8s_filters = [
        KubernetesEventRecord.event_type == "Warning",
        KubernetesEventRecord.last_event_at >= first_bucket,
    ]
    scope_filter = KubernetesAccessService.sql_scope_filter(
        db, user, KubernetesEventRecord.cluster_id, KubernetesEventRecord.namespace,
    )
    if scope_filter is not None:
        k8s_filters.append(scope_filter)
    k8s_times = list(db.execute(
        select(KubernetesEventRecord.last_event_at).where(*k8s_filters)
    ).scalars().all())

    definitions = [
        ("critical_alerts", "严重告警", "danger", alert_times),
        ("failed_executions", "失败执行", "warning", execution_times),
        ("failed_syncs", "同步失败", "info", sync_times),
        ("kubernetes_warnings", "K8s Warning", "neutral", k8s_times),
    ]
    return {
        "observed_at": now.isoformat(),
        "window_hours": hours,
        "bucket_minutes": bucket_minutes,
        "series": [
            {
                "key": key,
                "label": label,
                "tone": tone,
                "points": _trend_points(
                    list(timestamps), bucket_starts=bucket_starts, bucket_minutes=bucket_minutes,
                ),
            }
            for key, label, tone, timestamps in definitions
        ],
    }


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
    active = CloudResource.inventory_state == "active"
    total = db.execute(select(func.count(CloudResource.id)).where(active)).scalar_one()
    running = db.execute(
        select(func.count(CloudResource.id)).where(
            active, CloudResource.status == ResourceStatus.RUNNING.value
        )
    ).scalar_one()
    stopped = db.execute(
        select(func.count(CloudResource.id)).where(
            active, CloudResource.status == ResourceStatus.STOPPED.value
        )
    ).scalar_one()
    accounts = db.execute(select(func.count(CloudAccount.id))).scalar_one()
    regions = db.execute(
        select(func.count(func.distinct(CloudResource.region))).where(
            active, CloudResource.region.isnot(None)
        )
    ).scalar_one()
    types = db.execute(
        select(func.count(func.distinct(CloudResource.resource_type))).where(active)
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
        select(CloudResource.cloud_type, func.count(CloudResource.id)).where(CloudResource.inventory_state == "active").group_by(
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
        select(CloudResource.resource_type, func.count(CloudResource.id)).where(CloudResource.inventory_state == "active").group_by(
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
        select(CloudResource.cloud_type, CloudResource.region, func.count(CloudResource.id))
        .where(CloudResource.inventory_state == "active", CloudResource.region.isnot(None))
        .group_by(CloudResource.cloud_type, CloudResource.region)
    ).all()
    items = [
        RegionStat(
            region=f"{cloud_type}:{code}",
            name=f"{_cloud_label(cloud_type)} · {region_label(code)}",
            value=int(count or 0),
            codes=[code],
        )
        for cloud_type, code, count in rows
    ]
    items.sort(key=lambda x: x.value, reverse=True)
    return items


def get_region_operations(
    db: Session, stale_hours: int = 24
) -> List[RegionOperationItem]:
    """Return region-level health that can drive an operator decision.

    Regions stay provider-specific here. Unlike a geographic chart, an
    operator can filter directly by the exact region code from this output.
    """
    stale_before = datetime.now(timezone.utc) - timedelta(hours=stale_hours)
    healthy_statuses = {
        ResourceStatus.RUNNING.value,
        ResourceStatus.AVAILABLE.value,
        ResourceStatus.STOPPED.value,
    }
    active = CloudResource.inventory_state == "active"
    rows = db.execute(
        select(
            CloudResource.cloud_type,
            CloudResource.region,
            func.count(CloudResource.id),
            func.count(func.distinct(CloudResource.account_id)),
            func.coalesce(
                func.sum(
                    case(
                        (CloudResource.status == ResourceStatus.RUNNING.value, 1),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            or_(
                                CloudResource.status.is_(None),
                                CloudResource.status.notin_(healthy_statuses),
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case((CloudResource.sync_time < stale_before, 1), else_=0)
                ),
                0,
            ),
            func.max(CloudResource.sync_time),
        )
        .where(active, CloudResource.region.isnot(None), CloudResource.region != "")
        .group_by(CloudResource.cloud_type, CloudResource.region)
        .order_by(func.count(CloudResource.id).desc(), CloudResource.region.asc())
        .limit(50)
    ).all()
    return [
        RegionOperationItem(
            region=f"{cloud_type}:{region}",
            name=f"{_cloud_label(cloud_type)} · {region_label(region)}",
            resource_count=int(resource_count or 0),
            account_count=int(account_count or 0),
            running_count=int(running_count or 0),
            abnormal_count=int(abnormal_count or 0),
            stale_count=int(stale_count or 0),
            last_sync_time=last_sync_time,
        )
        for (
            cloud_type,
            region,
            resource_count,
            account_count,
            running_count,
            abnormal_count,
            stale_count,
            last_sync_time,
        ) in rows
    ]


def _count_resources(db: Session, *conditions) -> int:
    stmt = select(func.count(CloudResource.id)).where(CloudResource.inventory_state == "active")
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
        ~select(ApplicationResourceBinding.id)
        .where(
            ApplicationResourceBinding.cloud_resource_id == CloudResource.id,
            ApplicationResourceBinding.valid_to.is_(None),
            ApplicationResourceBinding.confidence == "confirmed",
        )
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
        .where(CloudResource.inventory_state == "active", CloudResource.created_time.isnot(None))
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
