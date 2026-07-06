"""Synchronisation orchestration.

Ties a :class:`CloudProvider` to persistence: records a ``SyncTask``, upserts
every discovered resource into the unified table, prunes resources that have
disappeared from the cloud (only for resource types that synced cleanly), and
writes back success/failure counts plus per-type error detail.

Two execution paths share the same core:

* :func:`run_sync` — synchronous, used by the APScheduler job.
* :func:`start_sync` — creates the task row immediately and runs the heavy
  collection in a background task (its own DB session) so the API returns fast.

Kept provider-agnostic on purpose — it never imports a concrete cloud.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, Optional, Set

from fastapi import BackgroundTasks
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import AccountStatus, ResourceType, SyncStatus, SyncTrigger
from app.models.sync_task import SyncTask
from app.services.providers import provider_from_account
from app.services.providers.base import NormalizedResource

logger = logging.getLogger("opspilot.sync")


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# persistence helpers
# --------------------------------------------------------------------------- #
def _resource_values(account: CloudAccount, nr: NormalizedResource) -> dict:
    if not nr.instance_id:
        raise ValueError("resource without instance_id")
    return dict(
        account_id=account.id,
        cloud_type=account.cloud_type,
        resource_type=nr.resource_type.value,
        instance_id=nr.instance_id,
        instance_name=nr.instance_name,
        region=nr.region,
        zone=nr.zone,
        status=nr.status,
        public_ip=nr.public_ip,
        private_ip=nr.private_ip,
        tags=nr.tags,
        raw_data=nr.raw_data,
        created_time=nr.created_time,
        sync_time=_now(),
    )


def _upsert(db: Session, account: CloudAccount, nr: NormalizedResource) -> None:
    values = _resource_values(account, nr)
    existing = db.execute(
        select(CloudResource).where(
            CloudResource.account_id == account.id,
            CloudResource.resource_type == nr.resource_type.value,
            CloudResource.instance_id == nr.instance_id,
        )
    ).scalar_one_or_none()

    if existing is None:
        db.add(CloudResource(**values))
    else:
        for key, val in values.items():
            setattr(existing, key, val)


def _bulk_upsert(
    db: Session,
    account: CloudAccount,
    resources: list[NormalizedResource],
    seen: Dict[str, Set[str]],
    *,
    chunk_size: int = 500,
) -> tuple[int, int]:
    """Persist resources in PostgreSQL batches, falling back per-row on errors."""
    success = 0
    failed = 0
    valid: list[tuple[NormalizedResource, dict]] = []

    for nr in resources:
        try:
            values = _resource_values(account, nr)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            logger.warning("resource validation failed: %s", exc)
            continue
        valid.append((nr, values))

    for start in range(0, len(valid), chunk_size):
        chunk = valid[start : start + chunk_size]
        values = [row[1] for row in chunk]
        stmt = insert(CloudResource).values(values)
        update_columns = {
            column.name: getattr(stmt.excluded, column.name)
            for column in CloudResource.__table__.columns
            if column.name
            not in {
                "id",
                "account_id",
                "resource_type",
                "instance_id",
            }
        }
        stmt = stmt.on_conflict_do_update(
            constraint="uq_resource_identity",
            set_=update_columns,
        )
        try:
            with db.begin_nested():
                db.execute(stmt)
            for nr, _ in chunk:
                seen[nr.resource_type.value].add(nr.instance_id)
            success += len(chunk)
        except Exception as exc:  # noqa: BLE001
            logger.warning("bulk upsert chunk failed, falling back to per-row: %s", exc)
            for nr, _ in chunk:
                try:
                    with db.begin_nested():
                        _upsert(db, account, nr)
                    seen[nr.resource_type.value].add(nr.instance_id)
                    success += 1
                except Exception as row_exc:  # noqa: BLE001
                    failed += 1
                    logger.warning("upsert failed: %s", row_exc)

    return success, failed


def _prune_stale(
    db: Session,
    account: CloudAccount,
    seen: Dict[str, Set[str]],
    errored_types: Set[str],
) -> int:
    """Delete resources no longer present upstream.

    Only prunes resource types that synced without error this run, so a
    transient API failure never wipes good data.
    """
    removed = 0
    for rtype in ResourceType:
        if rtype.value in errored_types:
            continue
        seen_ids = seen.get(rtype.value, set())
        stmt = select(CloudResource.id).where(
            CloudResource.account_id == account.id,
            CloudResource.resource_type == rtype.value,
        )
        if seen_ids:
            stmt = stmt.where(CloudResource.instance_id.notin_(seen_ids))
        stale_ids = [row[0] for row in db.execute(stmt).all()]
        if stale_ids:
            db.execute(delete(CloudResource).where(CloudResource.id.in_(stale_ids)))
            removed += len(stale_ids)
    return removed


# --------------------------------------------------------------------------- #
# task lifecycle
# --------------------------------------------------------------------------- #
def _create_task(db: Session, account: CloudAccount, trigger: SyncTrigger) -> SyncTask:
    task = SyncTask(
        account_id=account.id,
        trigger_type=trigger.value,
        status=SyncStatus.RUNNING.value,
        start_time=_now(),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _execute(db: Session, account: CloudAccount, task: SyncTask) -> SyncTask:
    logger.info("sync start account=%s (%s)", account.name, account.cloud_type)
    success = 0
    failed = 0
    seen: Dict[str, Set[str]] = defaultdict(set)

    try:
        provider = provider_from_account(account)
        collected = provider.sync_resources()

        success, failed = _bulk_upsert(db, account, collected.resources, seen)
        db.commit()

        errored_types = set(collected.errors.keys())
        pruned = _prune_stale(db, account, seen, errored_types)
        db.commit()

        total = len(collected.resources)
        if collected.errors and total == 0:
            status = SyncStatus.FAILED.value
        elif collected.errors or failed:
            status = SyncStatus.PARTIAL.value
        else:
            status = SyncStatus.SUCCESS.value

        error_message = None
        if collected.errors:
            error_message = "; ".join(
                f"{k}: {v}" for k, v in collected.errors.items()
            )[:4000]

        task.status = status
        task.resource_count = total
        task.success_count = success
        task.failed_count = failed + len(collected.errors)
        task.error_message = error_message
        task.end_time = _now()
        if status in (SyncStatus.SUCCESS.value, SyncStatus.PARTIAL.value):
            account.status = AccountStatus.ACTIVE.value
        db.commit()
        db.refresh(task)
        logger.info(
            "sync done account=%s status=%s total=%d pruned=%d",
            account.name,
            status,
            total,
            pruned,
        )
    except Exception as exc:  # noqa: BLE001 - top-level safety net
        db.rollback()
        refreshed = db.get(SyncTask, task.id)
        if refreshed is not None:
            refreshed.status = SyncStatus.FAILED.value
            refreshed.error_message = f"{type(exc).__name__}: {exc}"[:4000]
            refreshed.end_time = _now()
            db.commit()
            db.refresh(refreshed)
            task = refreshed
        logger.exception("sync failed account=%s: %s", account.name, exc)
    return task


def run_sync(
    db: Session, account: CloudAccount, trigger: SyncTrigger = SyncTrigger.MANUAL
) -> SyncTask:
    """Synchronous full sync (used by the scheduler)."""
    task = _create_task(db, account, trigger)
    return _execute(db, account, task)


def _background_execute(account_id: int, task_id: int) -> None:
    """Runs in a background task with its own DB session."""
    with SessionLocal() as db:
        account = db.get(CloudAccount, account_id)
        task = db.get(SyncTask, task_id)
        if account is None or task is None:
            logger.warning("background sync skipped: account/task missing")
            return
        _execute(db, account, task)


def start_sync(
    db: Session,
    account: CloudAccount,
    background_tasks: Optional[BackgroundTasks] = None,
    trigger: SyncTrigger = SyncTrigger.MANUAL,
) -> SyncTask:
    """Create the task row now, run the heavy collection in the background."""
    task = _create_task(db, account, trigger)
    if background_tasks is not None:
        background_tasks.add_task(_background_execute, account.id, task.id)
    else:  # no background runner available -> run inline
        _execute(db, account, task)
    return task


def sync_account_by_id(
    db: Session, account_id: int, trigger: SyncTrigger = SyncTrigger.MANUAL
) -> SyncTask:
    account = db.get(CloudAccount, account_id)
    if account is None:
        raise ValueError(f"account {account_id} not found")
    return run_sync(db, account, trigger)
