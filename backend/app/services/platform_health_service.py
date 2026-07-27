"""Active, TTL-bound health probes for the operations cockpit."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from time import perf_counter
from typing import Any, Awaitable, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import decrypt
from app.models.automation import AutomationExecution, AutomationSchedule
from app.models.ci_platform import CIPlatform
from app.models.cloud_account import CloudAccount
from app.models.k8s import K8sCluster
from app.models.monitoring import MonitorDatasource
from app.models.platform_health import PlatformHealthSnapshot
from app.models.sync_task import SyncTask
from app.providers.ci.factory import ProviderFactory
from app.services.kubernetes_gateway import KubernetesGateway
from app.services.monitoring_service import MonitoringService


SERVICE_CATALOG = {
    "cloud_sync": {"name": "多云资源同步", "route": "/cmdb/sync-tasks"},
    "monitoring": {"name": "监控数据源", "route": "/monitoring/settings"},
    "kubernetes": {"name": "Kubernetes 接入", "route": "/kubernetes/clusters"},
    "delivery": {"name": "交付平台", "route": "/cicd/platforms"},
    "automation": {"name": "自动化执行", "route": "/automation/history"},
}


def _safe_error(exc: BaseException) -> str:
    text = " ".join(str(exc).split()) or exc.__class__.__name__
    return text[:1000]


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _aggregate_status(results: list[dict[str, Any]]) -> str:
    if not results:
        return "unconfigured"
    healthy = sum(1 for item in results if item["status"] == "healthy")
    if healthy == len(results):
        return "healthy"
    if healthy == 0:
        return "unavailable"
    return "degraded"


def _aggregate_result(
    *,
    key: str,
    source: str,
    results: list[dict[str, Any]],
    unconfigured_detail: str,
) -> dict[str, Any]:
    status = _aggregate_status(results)
    healthy = sum(1 for item in results if item["status"] == "healthy")
    errors = [item["error"] for item in results if item.get("error")]
    return {
        "key": key,
        "name": SERVICE_CATALOG[key]["name"],
        "status": status,
        "source": source,
        "detail": unconfigured_detail if not results else f"主动探测 {healthy}/{len(results)} 个目标正常",
        "latency_ms": max((item.get("latency_ms") or 0 for item in results), default=None),
        "error": "; ".join(errors[:3]) or None,
        "payload": {"configured": len(results), "healthy": healthy, "targets": results},
    }


async def _timed_probe(
    identity: dict[str, Any],
    operation: Callable[[], Awaitable[Any]],
    *,
    timeout: float,
) -> dict[str, Any]:
    started = perf_counter()
    try:
        value = await asyncio.wait_for(operation(), timeout=timeout)
        if value is False:
            raise RuntimeError("连接测试返回失败")
        return {
            **identity,
            "status": "healthy",
            "latency_ms": round((perf_counter() - started) * 1000),
            "error": None,
            **({"version": value} if isinstance(value, str) else {}),
        }
    except Exception as exc:  # noqa: BLE001 - per-target isolation is intentional
        return {
            **identity,
            "status": "unavailable",
            "latency_ms": round((perf_counter() - started) * 1000),
            "error": _safe_error(exc),
        }


async def _probe_kubernetes(clusters: list[K8sCluster]) -> dict[str, Any]:
    semaphore = asyncio.Semaphore(5)

    async def one(cluster: K8sCluster) -> dict[str, Any]:
        async def operation() -> str | None:
            async with semaphore:
                async with KubernetesGateway(cluster, timeout=8) as gateway:
                    return await gateway.version()

        return await _timed_probe(
            {"id": cluster.id, "name": cluster.name},
            operation,
            timeout=10,
        )

    results = await asyncio.gather(*(one(cluster) for cluster in clusters))
    return _aggregate_result(
        key="kubernetes",
        source="kubernetes_api/version",
        results=list(results),
        unconfigured_detail="未接入 Kubernetes 集群",
    )


def _monitoring_path(datasource_type: str) -> str:
    normalized = datasource_type.lower()
    if normalized in {"prometheus", "victoriametrics"}:
        return "/api/v1/status/runtimeinfo"
    if normalized == "alertmanager":
        return "/api/v2/status"
    if normalized == "loki":
        return "/ready"
    return "/"


async def _probe_monitoring(datasources: list[MonitorDatasource]) -> dict[str, Any]:
    semaphore = asyncio.Semaphore(5)

    async def one(datasource: MonitorDatasource) -> dict[str, Any]:
        async def operation() -> bool:
            async with semaphore:
                def request() -> bool:
                    with MonitoringService._http_client(datasource, timeout=8) as client:
                        response = client.get(_monitoring_path(datasource.datasource_type))
                        response.raise_for_status()
                    return True

                return await asyncio.to_thread(request)

        return await _timed_probe(
            {"id": datasource.id, "name": datasource.name, "type": datasource.datasource_type},
            operation,
            timeout=10,
        )

    results = await asyncio.gather(*(one(datasource) for datasource in datasources))
    return _aggregate_result(
        key="monitoring",
        source="monitoring_runtime_api",
        results=list(results),
        unconfigured_detail="未配置监控数据源",
    )


async def _probe_delivery(platforms: list[CIPlatform]) -> dict[str, Any]:
    semaphore = asyncio.Semaphore(5)

    async def one(platform: CIPlatform) -> dict[str, Any]:
        async def operation() -> bool:
            async with semaphore:
                provider = ProviderFactory.create_provider(
                    platform.platform_type,
                    name=platform.name,
                    base_url=platform.base_url,
                    api_token=decrypt(platform.api_token) or "",
                    webhook_secret=decrypt(platform.webhook_secret),
                )
                return await provider.test_connection()

        return await _timed_probe(
            {"id": platform.id, "name": platform.name, "type": platform.platform_type},
            operation,
            timeout=12,
        )

    results = await asyncio.gather(*(one(platform) for platform in platforms))
    return _aggregate_result(
        key="delivery",
        source="ci_provider/test_connection",
        results=list(results),
        unconfigured_detail="未配置 CI/CD 交付平台",
    )


async def _probe_external_services(
    clusters: list[K8sCluster],
    datasources: list[MonitorDatasource],
    platforms: list[CIPlatform],
) -> list[dict[str, Any]]:
    return list(await asyncio.gather(
        _probe_kubernetes(clusters),
        _probe_monitoring(datasources),
        _probe_delivery(platforms),
    ))


def _cloud_sync_health(db: Session, now: datetime) -> dict[str, Any]:
    accounts = db.execute(select(CloudAccount).order_by(CloudAccount.id)).scalars().all()
    targets: list[dict[str, Any]] = []
    stale_after = timedelta(hours=max(settings.sync_interval_hours * 2, 12))
    for account in accounts:
        latest = db.scalar(
            select(SyncTask)
            .where(SyncTask.account_id == account.id)
            .order_by(SyncTask.start_time.desc(), SyncTask.id.desc())
            .limit(1)
        )
        observed = _aware(latest.end_time or latest.start_time) if latest else None
        if latest is None:
            status, error = "unavailable", "尚未执行资源同步"
        elif latest.status == "failed":
            status, error = "unavailable", latest.error_message or "最近一次资源同步失败"
        elif observed is None or now - observed > stale_after:
            status, error = "unavailable", "最近同步事实已过期"
        else:
            status, error = "healthy", None
        targets.append({
            "id": account.id,
            "name": account.name,
            "type": account.cloud_type,
            "status": status,
            "observed_at": observed.isoformat() if observed else None,
            "last_result": latest.status if latest else None,
            "error": error,
        })
    result = _aggregate_result(
        key="cloud_sync",
        source="scheduler_heartbeat+sync_task",
        results=targets,
        unconfigured_detail="未配置云账号",
    )
    if targets:
        result["detail"] = f"同步 Worker 心跳正常；{result['payload']['healthy']}/{len(targets)} 个账号事实新鲜"
    return result


def _automation_health(db: Session) -> dict[str, Any]:
    enabled_schedules = int(db.scalar(select(func.count(AutomationSchedule.id)).where(
        AutomationSchedule.enabled.is_(True),
        AutomationSchedule.is_deleted.is_(False),
    )) or 0)
    last_execution = db.scalar(
        select(AutomationExecution)
        .order_by(AutomationExecution.created_at.desc(), AutomationExecution.id.desc())
        .limit(1)
    )
    return {
        "key": "automation",
        "name": SERVICE_CATALOG["automation"]["name"],
        "status": "healthy",
        "source": "scheduler_heartbeat",
        "detail": f"调度 Worker 心跳正常；{enabled_schedules} 个启用计划",
        "latency_ms": 0,
        "error": None,
        "payload": {
            "enabled_schedules": enabled_schedules,
            "last_execution_status": last_execution.status if last_execution else None,
            "last_execution_at": _aware(last_execution.created_at).isoformat() if last_execution else None,
        },
    }


def _upsert(db: Session, item: dict[str, Any], observed_at: datetime) -> PlatformHealthSnapshot:
    row = db.scalar(select(PlatformHealthSnapshot).where(
        PlatformHealthSnapshot.service_key == item["key"]
    ))
    if row is None:
        row = PlatformHealthSnapshot(service_key=item["key"])
        db.add(row)
    row.service_name = item["name"]
    row.status = item["status"]
    row.source = item["source"]
    row.detail = item.get("detail")
    row.observed_at = observed_at
    row.expires_at = observed_at + timedelta(seconds=settings.platform_health_snapshot_ttl_seconds)
    row.latency_ms = item.get("latency_ms")
    row.error = item.get("error")
    row.payload = item.get("payload")
    return row


def refresh_platform_health() -> dict[str, Any]:
    """Probe configured integrations and atomically persist the latest facts."""
    from app.database.session import SessionLocal

    observed_at = datetime.now(timezone.utc)
    with SessionLocal() as db:
        clusters = db.execute(select(K8sCluster).order_by(K8sCluster.id)).scalars().all()
        datasources = db.execute(select(MonitorDatasource).where(
            MonitorDatasource.enabled.is_(True),
            MonitorDatasource.is_deleted.is_(False),
        ).order_by(MonitorDatasource.id)).scalars().all()
        platforms = db.execute(select(CIPlatform).order_by(CIPlatform.id)).scalars().all()
        external = asyncio.run(_probe_external_services(clusters, datasources, platforms))
        items = [
            _cloud_sync_health(db, observed_at),
            *external,
            _automation_health(db),
        ]
        for item in items:
            _upsert(db, item, observed_at)
        db.commit()
        return {
            "observed_at": observed_at.isoformat(),
            "items": [{"key": item["key"], "status": item["status"]} for item in items],
        }
