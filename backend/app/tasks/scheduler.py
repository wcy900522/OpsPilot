"""APScheduler-based automatic resource synchronisation.

Every ``settings.sync_interval_hours`` (default 6h) the scheduler walks every
configured cloud account and runs a full sync. Each run uses its own DB session
and isolates per-account failures so one bad account never blocks the rest.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.enums import SyncTrigger
from app.services import sync_service

logger = logging.getLogger("opspilot.scheduler")

_scheduler: BackgroundScheduler | None = None
AUTO_SYNC_JOB_ID = "auto_sync_all_accounts"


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


def start_scheduler() -> None:
    global _scheduler
    if not settings.scheduler_enabled:
        logger.info("scheduler disabled via configuration")
        return
    if _scheduler is not None:
        return

    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        auto_sync_all_accounts,
        trigger=IntervalTrigger(hours=settings.sync_interval_hours),
        id=AUTO_SYNC_JOB_ID,
        name="Auto sync all cloud accounts",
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
