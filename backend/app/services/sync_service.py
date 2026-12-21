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
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Set

import httpx
from fastapi import BackgroundTasks
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.secret_redaction import redact_secret_fields
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudRegion, CloudResourceHistory
from app.models.enums import AccountStatus, ResourceType, SyncStatus, SyncTrigger
from app.models.sync_task import SyncTask
from app.services.providers import provider_from_account
from app.services.providers.base import NormalizedResource
from app.services.providers.inventory_api import safe_error, safe_message
from app.services.region_directory_service import record_provider_regions
from app.utils.sync_messages import join_sync_messages

logger = logging.getLogger("opspilot.sync")

_COLLECTION_RETRY_ATTEMPTS = 3
_COLLECTION_RETRY_DELAY_SECONDS = 0.25
_RETRYABLE_COLLECTION_ERRORS = (TimeoutError, ConnectionError, OSError, httpx.TransportError)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _collect_provider_snapshot(provider):
    """Read regions and inventory with bounded retry before any DB mutation."""
    for attempt in range(_COLLECTION_RETRY_ATTEMPTS):
        try:
            return provider.regions, provider.sync_resources()
        except _RETRYABLE_COLLECTION_ERRORS:
            if attempt + 1 == _COLLECTION_RETRY_ATTEMPTS:
                raise
            delay = _COLLECTION_RETRY_DELAY_SECONDS * (attempt + 1)
            logger.warning(
                "cloud inventory collection transient failure; retrying attempt=%d delay_seconds=%.2f",
                attempt + 2,
                delay,
            )
            time.sleep(delay)
    raise AssertionError("unreachable")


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
        tags=redact_secret_fields(nr.tags),
        raw_data=redact_secret_fields(nr.raw_data),
        created_time=nr.created_time,
        sync_time=_now(),
        inventory_state="active",
        missing_since=None,
    )


def _history_data(resource: CloudResource) -> dict:
    return {
        "instance_name": resource.instance_name,
        "region": resource.region,
        "zone": resource.zone,
        "status": resource.status,
        "public_ip": resource.public_ip,
        "private_ip": resource.private_ip,
        "tags": redact_secret_fields(resource.tags),
        "raw_data": redact_secret_fields(resource.raw_data),
        "created_time": resource.created_time.isoformat() if resource.created_time else None,
        "inventory_state": resource.inventory_state,
        "missing_since": resource.missing_since.isoformat() if resource.missing_since else None,
    }


def _add_history(
    db: Session,
    resource: CloudResource,
    event_type: str,
    before_data: dict | None,
    after_data: dict | None,
) -> None:
    db.add(CloudResourceHistory(
        resource_id=resource.id,
        event_type=event_type,
        before_data=before_data,
        after_data=after_data,
    ))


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
        existing = CloudResource(**values)
        db.add(existing)
        db.flush()
        _add_history(db, existing, "sync.created", None, _history_data(existing))
    else:
        before = _history_data(existing)
        for key, val in values.items():
            setattr(existing, key, val)
        after = _history_data(existing)
        if before != after:
            event = "sync.reactivated" if before.get("inventory_state") == "missing" else "sync.updated"
            _add_history(db, existing, event, before, after)


def _bulk_upsert(
    db: Session,
    account: CloudAccount,
    resources: list[NormalizedResource],
    seen: Dict[str, Set[str]],
    *,
    chunk_size: int = 500,
) -> tuple[int, int, Set[str]]:
    """Persist resources in PostgreSQL batches, falling back per-row on errors."""
    success = 0
    failed = 0
    failed_types: Set[str] = set()
    valid: list[tuple[NormalizedResource, dict]] = []

    for nr in resources:
        try:
            values = _resource_values(account, nr)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            failed_types.add(nr.resource_type.value)
            logger.warning("resource validation failed (%s)", type(exc).__name__)
            continue
        valid.append((nr, values))

    for start in range(0, len(valid), chunk_size):
        chunk = valid[start : start + chunk_size]
        values = [row[1] for row in chunk]
        instance_ids = {nr.instance_id for nr, _ in chunk}
        resource_types = {nr.resource_type.value for nr, _ in chunk}
        existing_rows = db.execute(
            select(CloudResource).where(
                CloudResource.account_id == account.id,
                CloudResource.instance_id.in_(instance_ids),
                CloudResource.resource_type.in_(resource_types),
            )
        ).scalars().all()
        before_by_key = {
            (row.resource_type, row.instance_id): _history_data(row)
            for row in existing_rows
        }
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
                # ``first_seen_at`` records first discovery and ``os_type`` its
                # (default) classification; neither is part of the collected
                # payload. Excluding them keeps the bulk path identical to the
                # single-row ``_upsert`` (which never touches these two) — the
                # excluded values default to now()/"linux", so leaving them in
                # would reset both on every sync.
                "first_seen_at",
                "os_type",
            }
        }
        stmt = stmt.on_conflict_do_update(
            constraint="uq_resource_identity",
            set_=update_columns,
        )
        try:
            with db.begin_nested():
                db.execute(stmt)
            refreshed_rows = db.execute(
                select(CloudResource).where(
                    CloudResource.account_id == account.id,
                    CloudResource.instance_id.in_(instance_ids),
                    CloudResource.resource_type.in_(resource_types),
                ).execution_options(populate_existing=True)
            ).scalars().all()
            for resource in refreshed_rows:
                key = (resource.resource_type, resource.instance_id)
                before = before_by_key.get(key)
                after = _history_data(resource)
                if before is None:
                    _add_history(db, resource, "sync.created", None, after)
                elif before != after:
                    event = "sync.reactivated" if before.get("inventory_state") == "missing" else "sync.updated"
                    _add_history(db, resource, event, before, after)
            for nr, _ in chunk:
                seen[nr.resource_type.value].add(nr.instance_id)
            success += len(chunk)
        except Exception as exc:  # noqa: BLE001
            logger.warning("bulk upsert chunk failed, falling back to per-row (%s)", type(exc).__name__)
            for nr, _ in chunk:
                try:
                    with db.begin_nested():
                        _upsert(db, account, nr)
                    seen[nr.resource_type.value].add(nr.instance_id)
                    success += 1
                except Exception as row_exc:  # noqa: BLE001
                    failed += 1
                    failed_types.add(nr.resource_type.value)
                    logger.warning("upsert failed (%s)", type(row_exc).__name__)

    return success, failed, failed_types


def _prune_stale(
    db: Session,
    account: CloudAccount,
    seen: Dict[str, Set[str]],
    errored_types: Set[str],
    scanned_regions: Set[str] | None = None,
) -> int:
    """Mark resources missing without deleting CMDB relationships.

    Only prunes resource types that synced without error this run, so a
    transient API failure never wipes good data.
    """
    removed = 0
    for rtype in ResourceType:
        if rtype.value in errored_types:
            continue
        seen_ids = seen.get(rtype.value, set())
        stmt = select(CloudResource).where(
            CloudResource.account_id == account.id,
            CloudResource.resource_type == rtype.value,
            CloudResource.inventory_state == "active",
        )
        if scanned_regions is not None:
            # Account-scoped discovery cannot confirm absence outside its scope.
            stmt = stmt.where(CloudResource.region.in_(scanned_regions))
        if seen_ids:
            stmt = stmt.where(CloudResource.instance_id.notin_(seen_ids))
        stale_resources = db.execute(stmt).scalars().all()
        for resource in stale_resources:
            before = _history_data(resource)
            resource.inventory_state = "missing"
            resource.missing_since = _now()
            resource.status = "Missing"
            _add_history(db, resource, "sync.missing", before, _history_data(resource))
        removed += len(stale_resources)
    return removed


def _prune_disabled_regions(
    db: Session, account: CloudAccount, *,
    confirmed_retired: frozenset[str] = frozenset(), include_disabled: bool = True,
) -> int:
    """Mark inventory from regions removed from today's catalogue as missing.

    This is independent of per-product partial failures: an outage in one
    current region must preserve its inventory, but it must not keep assets
    from an overseas or retired region active forever.
    """
    disabled_regions = set(confirmed_retired)
    if include_disabled:
        disabled_regions.update(db.scalars(select(CloudRegion.region_id).where(
            CloudRegion.provider_type == account.cloud_type,
            CloudRegion.enabled.is_(False),
        )))
    if not disabled_regions:
        return 0
    resources = db.execute(
        select(CloudResource).where(
            CloudResource.account_id == account.id,
            CloudResource.inventory_state == "active",
            CloudResource.region.in_(disabled_regions),
            CloudResource.region != "global",
        )
    ).scalars().all()
    for resource in resources:
        before = _history_data(resource)
        resource.inventory_state = "missing"
        resource.missing_since = _now()
        resource.status = "Missing"
        _add_history(db, resource, "sync.missing", before, _history_data(resource))
    return len(resources)


# --------------------------------------------------------------------------- #
# task lifecycle
# --------------------------------------------------------------------------- #
def _create_task(
    db: Session,
    account: CloudAccount,
    trigger: SyncTrigger,
    *,
    status: SyncStatus,
) -> tuple[SyncTask, bool]:
    active_statuses = [SyncStatus.QUEUED.value, SyncStatus.RUNNING.value]
    existing = db.scalar(
        select(SyncTask).where(
            SyncTask.account_id == account.id,
            SyncTask.status.in_(active_statuses),
        ).order_by(SyncTask.id.desc())
    )
    if existing is not None:
        return existing, False
    task = SyncTask(
        account_id=account.id,
        trigger_type=trigger.value,
        status=status.value,
        start_time=_now(),
    )
    db.add(task)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(SyncTask).where(
                SyncTask.account_id == account.id,
                SyncTask.status.in_(active_statuses),
            ).order_by(SyncTask.id.desc())
        )
        if existing is None:
            raise
        return existing, False
    db.refresh(task)
    return task, True


def _execute(db: Session, account: CloudAccount, task: SyncTask) -> SyncTask:
    logger.info("sync start account=%s (%s)", account.name, account.cloud_type)
    success = 0
    failed = 0
    seen: Dict[str, Set[str]] = defaultdict(set)
    provider = None

    try:
        provider = provider_from_account(account)
        # Collect external state before mutating the local region/resource
        # inventory. Retrying cannot duplicate persistence because writes begin
        # only after one complete successful read.
        regions, collected = _collect_provider_snapshot(provider)
        # Collection can outlive the scheduler's recovery window. Lock the
        # task before applying the snapshot, and keep the lock until all
        # inventory, history and task-status changes commit together. A stale
        # worker must not write after recovery has marked its run failed.
        db.rollback()
        current = db.scalar(
            select(SyncTask).where(SyncTask.id == task.id)
            .with_for_update().execution_options(populate_existing=True)
        )
        if current is None or current.status != SyncStatus.RUNNING.value:
            db.rollback()
            return current or task
        task = current
        record_provider_regions(
            db,
            account.cloud_type,
            regions,
            disable_missing=True,
            authoritative=provider.region_discovery_is_authoritative,
            region_names=getattr(provider, "region_names", {}),
        )
        success, failed, failed_types = _bulk_upsert(db, account, collected.resources, seen)
        from app.services.resource_catalog_service import record_scan_catalog
        if collected.type_catalog:
            record_scan_catalog(db, account, collected.type_catalog)

        errored_types = (
            set(collected.errors.keys())
            | collected.incomplete_types
            | failed_types
        )
        pruned = _prune_disabled_regions(
            db, account, confirmed_retired=provider.retired_regions,
            include_disabled=provider.region_discovery_is_authoritative,
        )
        pruned += _prune_stale(
            db, account, seen, errored_types,
            scanned_regions=None if provider.region_discovery_is_authoritative else set(regions) | {"global"},
        )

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
                f"{k}: {safe_message(provider, v)}" for k, v in collected.errors.items()
            )[:4000]

        task.status = status
        task.resource_count = total
        task.success_count = success
        task.failed_count = failed + len(collected.errors)
        notices = {key: safe_message(provider, value) for key, value in getattr(collected, 'notices', {}).items()}
        names = getattr(provider, 'region_names', {})
        scope = ', '.join(f'{names.get(region, region)} [{region}]' if names.get(region, region) != region else region for region in regions)
        notices['扫描区域'] = f'{len(regions)} 个区域: {scope}'
        counts = defaultdict(int)
        for resource in collected.resources:
            counts[resource.resource_type.value] += 1
        notices['资源结果'] = '; '.join(
            f'{rtype.value}: '
            + (f'已获取 {counts[rtype.value]} 项（读取失败或范围不完整）'
               if rtype.value in errored_types else f'{counts[rtype.value]} 项')
            for rtype in ResourceType if rtype != ResourceType.CLOUD_NATIVE
        )
        task.error_message = join_sync_messages(error_message, notices)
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
        if refreshed is not None and refreshed.status == SyncStatus.RUNNING.value:
            refreshed.status = SyncStatus.FAILED.value
            refreshed.failed_count = max(refreshed.failed_count or 0, 1)
            refreshed.error_message = f"{type(exc).__name__}: {safe_error(provider, exc)}"
            refreshed.end_time = _now()
            db.commit()
            db.refresh(refreshed)
            task = refreshed
        logger.warning("sync failed account_id=%s (%s)", account.id, type(exc).__name__)
    return task


def run_sync(
    db: Session, account: CloudAccount, trigger: SyncTrigger = SyncTrigger.MANUAL
) -> SyncTask:
    """Synchronous full sync (used by the scheduler)."""
    task, created = _create_task(
        db, account, trigger, status=SyncStatus.RUNNING
    )
    if not created:
        logger.info("sync skipped account=%s: task %s already active", account.name, task.id)
        return task
    return _execute(db, account, task)


def _background_execute(account_id: int, task_id: int) -> None:
    """Claim and execute a durable queued task in its own DB session."""
    with SessionLocal() as db:
        claimed = db.execute(
            update(SyncTask)
            .where(
                SyncTask.id == task_id,
                SyncTask.account_id == account_id,
                SyncTask.status == SyncStatus.QUEUED.value,
            )
            .values(status=SyncStatus.RUNNING.value, start_time=_now())
        )
        db.commit()
        if claimed.rowcount != 1:
            return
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
    """Persist a queued task; an in-process worker may claim it immediately."""
    task, created = _create_task(
        db, account, trigger, status=SyncStatus.QUEUED
    )
    if created and background_tasks is not None:
        background_tasks.add_task(_background_execute, account.id, task.id)
    elif created and background_tasks is None:
        _background_execute(account.id, task.id)
        db.expire_all()
        task = db.get(SyncTask, task.id) or task
    return task


def process_queued_tasks(limit: int = 10) -> int:
    """Process persisted tasks left behind by API/process restarts."""
    with SessionLocal() as db:
        rows = db.execute(
            select(SyncTask.id, SyncTask.account_id)
            .where(SyncTask.status == SyncStatus.QUEUED.value)
            .order_by(SyncTask.id.asc())
            .limit(limit)
        ).all()
    for task_id, account_id in rows:
        _background_execute(account_id, task_id)
    return len(rows)


def recover_interrupted_tasks(max_age_minutes: int = 60) -> int:
    """Flag stale runs for review instead of replaying an uncertain inventory write."""
    cutoff = _now() - timedelta(minutes=max_age_minutes)
    with SessionLocal() as db:
        result = db.execute(
            update(SyncTask)
            .where(
                SyncTask.status == SyncStatus.RUNNING.value,
                SyncTask.start_time < cutoff,
            )
            .values(
                status=SyncStatus.FAILED.value,
                error_message="任务可能已中断；请核对资源后手动重新同步",
                end_time=_now(),
            )
        )
        db.commit()
        return int(result.rowcount or 0)


def sync_account_by_id(
    db: Session, account_id: int, trigger: SyncTrigger = SyncTrigger.MANUAL
) -> SyncTask:
    account = db.get(CloudAccount, account_id)
    if account is None:
        raise ValueError(f"account {account_id} not found")
    return run_sync(db, account, trigger)
