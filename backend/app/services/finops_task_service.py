"""Persistent execution queue for long-running FinOps operations."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.database.session import SessionLocal
from app.models.finops import FinOpsTask
from app.services.finops_service import FinOpsService
from app.services.providers.sdk_utils import json_value

logger = logging.getLogger("opspilot.finops_tasks")

ACTIVE_STATUSES = ("queued", "running")

# Lease window for a claimed task before recovery treats it as a crashed worker.
RUNNING_LEASE_MINUTES = 180


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def enqueue_task(
    db: Session,
    *,
    action: str,
    payload: dict[str, Any],
    user_id: int,
) -> tuple[FinOpsTask, bool]:
    """Deduplicate an active logical task while preserving completed history."""
    dedupe_key = f"{action}:{payload.get('billing_cycle') or payload.get('hours') or 'all'}:{','.join(sorted(payload.get('cloud_types') or []))}"
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext(dedupe_key))))
    existing = db.scalar(
        select(FinOpsTask)
        .where(FinOpsTask.dedupe_key == dedupe_key, FinOpsTask.status.in_(ACTIVE_STATUSES))
        .order_by(FinOpsTask.id.desc())
    )
    if existing:
        return existing, False
    task = FinOpsTask(
        task_no=f"fot-{uuid.uuid4().hex[:20]}",
        action=action,
        dedupe_key=dedupe_key,
        payload={**payload, "user_id": user_id},
        status="queued",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task, True


def task_item(task: FinOpsTask) -> dict[str, Any]:
    return {
        "id": task.id, "task_no": task.task_no, "action": task.action,
        "status": task.status, "payload": {key: value for key, value in (task.payload or {}).items() if key != "user_id"},
        "result": task.result, "error_message": task.error_message,
        "started_at": task.started_at, "ended_at": task.ended_at,
        "retry_count": task.retry_count, "created_at": task.created_at,
    }


def list_tasks(db: Session, *, limit: int = 100) -> list[dict[str, Any]]:
    rows = db.execute(select(FinOpsTask).order_by(FinOpsTask.id.desc()).limit(limit)).scalars().all()
    return [task_item(row) for row in rows]


def retry_task(db: Session, *, task_id: int, user_id: int) -> FinOpsTask:
    task = db.get(FinOpsTask, task_id)
    if not task:
        raise NotFoundError("FinOps 任务不存在")
    if task.status not in {"failed", "success"}:
        raise ValidationError("只有已完成或失败的任务可以重新执行")
    task.status = "queued"
    task.result = None
    task.error_message = None
    task.started_at = None
    task.ended_at = None
    task.retry_count += 1
    task.payload = {**(task.payload or {}), "user_id": user_id}
    db.commit()
    db.refresh(task)
    return task


def _run(task_id: int) -> None:
    """Claim, execute and finalize in separate sessions.

    FinOps service methods commit their own business facts. Keeping the queue
    row in a separate transaction guarantees a task cannot remain ``running``
    because an inner service commit/rollback expired its ORM state.
    """
    with SessionLocal() as db:
        claimed = db.execute(
            update(FinOpsTask)
            .where(FinOpsTask.id == task_id, FinOpsTask.status == "queued")
            .values(status="running", started_at=_now(), error_message=None)
        )
        db.commit()
        if claimed.rowcount != 1:
            return
        task = db.get(FinOpsTask, task_id)
        if not task:
            return
        action = task.action
        payload = task.payload or {}

    result: dict[str, Any] | None = None
    error_message: str | None = None
    try:
        with SessionLocal() as work_db:
            if action == "cost_line_items_sync":
                result = FinOpsService.sync_cost_line_items(
                    work_db, billing_cycle=str(payload["billing_cycle"]),
                    cloud_types=set(payload.get("cloud_types") or []) or None,
                    user_id=int(payload["user_id"]),
                )
            elif action == "resource_metrics_sync":
                result = FinOpsService.sync_resource_metrics(
                    work_db, cloud_types=set(payload.get("cloud_types") or []) or None,
                    hours=int(payload.get("hours") or 24), user_id=int(payload["user_id"]),
                )
            elif action == "allocation_recalculate":
                result = FinOpsService.recalculate_allocations(
                    work_db, billing_cycle=str(payload["billing_cycle"]), user_id=int(payload["user_id"]), note=payload.get("note")
                )
            elif action == "recommendation_generate":
                result = FinOpsService.generate_recommendations(work_db, user_id=int(payload["user_id"]))
            elif action == "budget_notify":
                result = FinOpsService.dispatch_budget_alerts(
                    work_db, billing_cycle=payload.get("billing_cycle"), user_id=int(payload["user_id"])
                )
            else:
                raise ValueError(f"unsupported FinOps task action: {action}")
    except Exception as exc:  # noqa: BLE001
        error_message = f"{type(exc).__name__}: {exc}"[:4000]
        logger.exception("finops task %s failed", task_id)

    with SessionLocal() as db:
        task = db.get(FinOpsTask, task_id)
        if not task or task.status != "running":
            return
        task.status = "failed" if error_message else "success"
        task.result = json_value(result) if result is not None else None
        task.error_message = error_message
        task.ended_at = _now()
        db.commit()


def run_task(task_id: int) -> None:
    _run(task_id)


def process_queued_tasks(limit: int = 10) -> int:
    with SessionLocal() as db:
        ids = db.execute(
            select(FinOpsTask.id).where(FinOpsTask.status == "queued").order_by(FinOpsTask.id).limit(limit)
        ).scalars().all()
    for task_id in ids:
        _run(task_id)
    return len(ids)


def recover_interrupted_tasks(max_age_minutes: int = RUNNING_LEASE_MINUTES) -> int:
    # FinOps bill/allocation jobs can legitimately run far longer than a normal
    # request, so a short threshold would reset a task that is still making
    # progress and let a second worker run it again. ``started_at`` acts as a
    # lease: only a run whose lease has clearly lapsed is treated as crashed.
    # The requeue is one atomic UPDATE (idempotent across concurrent recovery
    # passes) and ``_run`` only finalizes a task it still owns (status ==
    # "running"), so a late-returning worker never overwrites the requeued row.
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=max_age_minutes)
    with SessionLocal() as db:
        result = db.execute(
            update(FinOpsTask)
            .where(
                FinOpsTask.status == "running",
                FinOpsTask.started_at.is_not(None),
                FinOpsTask.started_at < cutoff.isoformat(),
            )
            .values(
                status="queued",
                error_message="任务进程中断，已自动重新入队",
                ended_at=None,
            )
        )
        db.commit()
        return int(result.rowcount or 0)
