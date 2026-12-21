"""APScheduler-based automatic resource synchronisation.

Every ``settings.sync_interval_hours`` (default 6h) the scheduler walks every
configured cloud account and runs a full sync. Each run uses its own DB session
and isolates per-account failures so one bad account never blocks the rest.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.enums import SyncTrigger
from app.models.user import User
from app.models.k8s import K8sCluster
from app.models.kubernetes_discovery import KubernetesDiscoveryRun
from app.services import sync_service
from app.services import finops_task_service
from app.services.cloud_resource_center_service import CloudResourceCenterService
from app.services.region_directory_service import refresh_all_regions
from app.services.kubernetes_discovery_service import KubernetesDiscoveryService
from app.services.kubernetes_event_service import KubernetesEventService
from app.services.kubernetes_export_service import KubernetesExportService
from app.services.automation_service import AutomationService
from app.services.platform_health_service import refresh_platform_health

logger = logging.getLogger("opspilot.scheduler")

_scheduler: BackgroundScheduler | None = None
AUTO_SYNC_JOB_ID = "auto_sync_all_accounts"
SYNC_QUEUE_JOB_ID = "process_cloud_sync_queue"
LIFECYCLE_QUEUE_JOB_ID = "process_cloud_lifecycle_queue"
FINOPS_QUEUE_JOB_ID = "process_finops_queue"
FINOPS_DAILY_JOB_ID = "enqueue_daily_finops_governance"
REGION_REFRESH_JOB_ID = "refresh_all_cloud_regions"
KUBERNETES_DISCOVERY_JOB_ID = "discover_kubernetes_resources"
KUBERNETES_EVENT_JOB_ID = "collect_kubernetes_events"
KUBERNETES_EXPORT_JOB_ID = "process_kubernetes_export_queue"
AUTOMATION_SCHEDULE_JOB_ID = "process_automation_schedules"
PLATFORM_HEALTH_JOB_ID = "refresh_platform_health"
HEARTBEAT_JOB_ID = "scheduler_heartbeat"
HEARTBEAT_PATH = Path("/tmp/opspilot-scheduler-heartbeat")


def write_scheduler_heartbeat() -> None:
    """Updated by APScheduler itself so a stalled scheduler stops the pulse."""
    HEARTBEAT_PATH.write_text(str(time.time()), encoding="ascii")


def _in_discovery_maintenance_window(cluster: K8sCluster, now: datetime) -> bool:
    """Return whether auto discovery is paused in the configured Shanghai window."""
    start = cluster.discovery_maintenance_start
    end = cluster.discovery_maintenance_end
    if not start or not end or start == end:
        return False
    local = now.astimezone(ZoneInfo("Asia/Shanghai"))
    minute = local.hour * 60 + local.minute
    start_minute = int(start[:2]) * 60 + int(start[3:])
    end_minute = int(end[:2]) * 60 + int(end[3:])
    if start_minute < end_minute:
        return start_minute <= minute < end_minute
    return minute >= start_minute or minute < end_minute


def _discovery_is_due(
    cluster: K8sCluster,
    last_started_at: datetime | None,
    now: datetime,
) -> bool:
    if not cluster.discovery_enabled or _in_discovery_maintenance_window(cluster, now):
        return False
    if last_started_at is None:
        return True
    if last_started_at.tzinfo is None:
        last_started_at = last_started_at.replace(tzinfo=timezone.utc)
    interval = timedelta(minutes=max(5, cluster.discovery_interval_minutes))
    return now >= last_started_at + interval


def auto_sync_all_accounts() -> None:
    """Scheduled job: synchronise every account sequentially."""
    with SessionLocal() as db:
        accounts = db.execute(select(CloudAccount)).scalars().all()
        logger.info("auto-sync tick: %d account(s)", len(accounts))
        for account in accounts:
            try:
                sync_service.run_sync(db, account, trigger=SyncTrigger.AUTO)
            except Exception as exc:  # noqa: BLE001
                logger.exception("auto-sync failed for %s: %s", account.name, exc)


def auto_discover_kubernetes_resources() -> None:
    """Refresh resource counts and discovery health without caching live objects."""
    import asyncio

    async def run() -> None:
        with SessionLocal() as db:
            clusters = db.scalars(
                select(K8sCluster)
                .where(K8sCluster.discovery_enabled.is_(True))
                .order_by(K8sCluster.id)
            ).all()
            logger.info("Kubernetes discovery scheduler tick: %d enabled cluster(s)", len(clusters))
            for cluster in clusters:
                now = datetime.now(timezone.utc)
                last_started_at = db.scalar(
                    select(KubernetesDiscoveryRun.started_at)
                    .where(
                        KubernetesDiscoveryRun.cluster_id == cluster.id,
                        KubernetesDiscoveryRun.trigger == "auto",
                    )
                    .order_by(KubernetesDiscoveryRun.started_at.desc())
                    .limit(1)
                )
                if not _discovery_is_due(cluster, last_started_at, now):
                    continue
                try:
                    await KubernetesDiscoveryService.run(
                        db,
                        cluster,
                        trigger="auto",
                        timeout_seconds=cluster.discovery_timeout_seconds,
                    )
                except Exception as exc:  # noqa: BLE001
                    db.rollback()
                    logger.exception("Kubernetes discovery failed for %s: %s", cluster.name, exc)

    asyncio.run(run())


def auto_collect_kubernetes_events() -> None:
    """Persist the short-lived Event stream for 24-hour and 7-day investigations."""
    import asyncio

    async def run() -> None:
        with SessionLocal() as db:
            clusters = db.scalars(select(K8sCluster).order_by(K8sCluster.id)).all()
            logger.info("Kubernetes Event collection tick: %d cluster(s)", len(clusters))
            for cluster in clusters:
                try:
                    result = await KubernetesEventService.collect(
                        db,
                        cluster,
                        retention_days=settings.kubernetes_event_retention_days,
                    )
                    logger.info("Kubernetes Event collection complete for %s: %s", cluster.name, result)
                except Exception as exc:  # noqa: BLE001
                    db.rollback()
                    logger.exception("Kubernetes Event collection failed for %s: %s", cluster.name, exc)

    asyncio.run(run())


def process_kubernetes_export_queue() -> None:
    processed = KubernetesExportService.process_queued_tasks()
    expired = KubernetesExportService.cleanup_expired()
    if processed or expired:
        logger.info("Kubernetes export queue: processed=%d expired=%d", processed, expired)


def process_automation_schedules() -> None:
    with SessionLocal() as db:
        result = AutomationService.process_due_schedules(db)
        if result["due"]:
            logger.info("automation schedules: %s", result)


def enqueue_daily_finops_governance() -> None:
    """Queue daily FinOps work under an explicitly configured accountable actor."""
    from app.services.finops_schedule_service import configured_actor, record_dispatch

    with SessionLocal() as db:
        actor, reason = configured_actor(db)
        if actor is None:
            record_dispatch(db, status="skipped", detail=reason)
            logger.warning("daily FinOps jobs skipped: %s", reason)
            return
        today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
        cycle = today.strftime("%Y-%m")
        cycles = [cycle]
        if today.day <= 7:
            cycles.append((today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"))
        actions = [("cost_line_items_sync", {
            "billing_cycle": c, "cloud_types": [], "refresh_product_summary": c == cycle,
        }) for c in cycles]
        if actor.role == "admin":
            actions.extend((
                ("resource_metrics_sync", {"hours": 24, "cloud_types": []}),
                ("allocation_recalculate", {"billing_cycle": cycle, "note": "每日自动重算"}),
                ("recommendation_generate", {}),
                ("budget_notify", {"billing_cycle": cycle}),
            ))
        tasks = []
        try:
            for action, payload in actions:
                task, created = finops_task_service.enqueue_task(
                    db, action=action,
                    payload={**payload, "execution_source": "scheduler", "scheduled_actor_id": actor.id},
                    user_id=actor.id,
                )
                tasks.append({"id": task.id, "action": action, "created": created})
        except Exception:
            db.rollback()
            record_dispatch(db, status="failed", detail=f"每日计划入队未完成，已处理 {len(tasks)}/{len(actions)} 项；请核对后台任务。", tasks=tasks)
            raise
        created_count = sum(task["created"] for task in tasks)
        record_dispatch(db, status="enqueued", detail=f"每日计划已触发：新增 {created_count} 项任务，复用 {len(tasks) - created_count} 项进行中的任务；执行结果请查看后台任务。", tasks=tasks)


def refresh_cloud_region_catalogues() -> None:
    """Refresh each cloud provider's independent region catalogue at midnight."""
    with SessionLocal() as db:
        result = refresh_all_regions(db)
        logger.info("daily cloud region refresh complete: %s", result)


def start_scheduler() -> None:
    global _scheduler
    if not settings.scheduler_enabled:
        logger.info("scheduler disabled via configuration")
        return
    if _scheduler is not None:
        return

    _scheduler = BackgroundScheduler(timezone="UTC")
    from app.services.ssl_certificate_service import run_due_checks

    _scheduler.add_job(
        run_due_checks,
        trigger=IntervalTrigger(minutes=1),
        id="ssl_certificate_checks",
        name="Inspect domain SSL certificates and send expiry reminders",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    recovered = sync_service.recover_interrupted_tasks()
    if recovered:
        logger.warning("marked %d interrupted cloud sync task(s) failed for reconciliation", recovered)
    lifecycle_recovered = CloudResourceCenterService.recover_interrupted_tasks()
    if lifecycle_recovered:
        logger.warning(
            "marked %d interrupted cloud lifecycle task(s) failed for reconciliation", lifecycle_recovered
        )
    finops_recovered = finops_task_service.recover_interrupted_tasks()
    if finops_recovered:
        logger.warning("marked %d interrupted FinOps task(s) failed for reconciliation", finops_recovered)
    export_recovered = KubernetesExportService.recover_interrupted_tasks()
    if export_recovered:
        logger.warning("marked %d interrupted Kubernetes export task(s) terminal for reconciliation", export_recovered)
    _scheduler.add_job(
        auto_sync_all_accounts,
        trigger=IntervalTrigger(hours=settings.sync_interval_hours),
        id=AUTO_SYNC_JOB_ID,
        name="Auto sync all cloud accounts",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        auto_discover_kubernetes_resources,
        trigger=IntervalTrigger(minutes=1),
        id=KUBERNETES_DISCOVERY_JOB_ID,
        name="Discover Kubernetes resource inventory",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        auto_collect_kubernetes_events,
        trigger=IntervalTrigger(minutes=max(1, settings.kubernetes_event_collection_minutes)),
        id=KUBERNETES_EVENT_JOB_ID,
        name="Collect Kubernetes Event history",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        process_kubernetes_export_queue,
        trigger=IntervalTrigger(seconds=5),
        id=KUBERNETES_EXPORT_JOB_ID,
        name="Process Kubernetes resource export queue",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        process_automation_schedules,
        trigger=IntervalTrigger(seconds=30),
        id=AUTOMATION_SCHEDULE_JOB_ID,
        name="Process automation schedules",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        refresh_platform_health,
        trigger=IntervalTrigger(seconds=settings.platform_health_probe_interval_seconds),
        id=PLATFORM_HEALTH_JOB_ID,
        name="Refresh active platform health snapshots",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        next_run_time=datetime.now(timezone.utc),
    )
    _scheduler.add_job(
        write_scheduler_heartbeat,
        trigger=IntervalTrigger(seconds=10),
        id=HEARTBEAT_JOB_ID,
        name="Scheduler liveness heartbeat",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        next_run_time=datetime.now(timezone.utc),
    )
    _scheduler.add_job(
        sync_service.process_queued_tasks,
        trigger=IntervalTrigger(seconds=15),
        id=SYNC_QUEUE_JOB_ID,
        name="Process persisted cloud sync tasks",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        CloudResourceCenterService.process_queued_tasks,
        trigger=IntervalTrigger(seconds=10),
        id=LIFECYCLE_QUEUE_JOB_ID,
        name="Process persisted cloud lifecycle tasks",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        finops_task_service.process_queued_tasks,
        trigger=IntervalTrigger(seconds=15),
        id=FINOPS_QUEUE_JOB_ID,
        name="Process persisted FinOps tasks",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        refresh_cloud_region_catalogues,
        trigger=CronTrigger(hour=0, minute=0, timezone="Asia/Shanghai"),
        id=REGION_REFRESH_JOB_ID,
        name="Refresh provider-scoped cloud region catalogues",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.add_job(
        enqueue_daily_finops_governance,
        trigger=CronTrigger(hour=2, minute=15, timezone="UTC"),
        id=FINOPS_DAILY_JOB_ID,
        name="Enqueue daily FinOps governance refresh",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    _scheduler.start()
    logger.info(
        "scheduler started: auto-sync every %d hour(s)", settings.sync_interval_hours
    )


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("scheduler stopped")


def trigger_now() -> None:
    """Manually invoke the auto-sync job once (used for ops/debugging)."""
    auto_sync_all_accounts()
