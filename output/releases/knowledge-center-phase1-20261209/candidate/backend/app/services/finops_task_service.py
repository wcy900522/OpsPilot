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
from app.services.rbac_service import RBACService
from app.services.finops_service import FinOpsService
from app.services.providers.sdk_utils import json_value

logger = logging.getLogger("opspilot.finops_tasks")

ACTIVE_STATUSES = ("queued", "running")

# Lease window for a claimed task before recovery treats it as a crashed worker.
RUNNING_LEASE_MINUTES = 180
ACTION_PERMISSIONS = {
    "cost_line_items_sync": "cost_sync",
    "resource_metrics_sync": "metrics_sync",
    "allocation_recalculate": "allocation_manage",
    "recommendation_generate": "governance_manage",
    "budget_notify": "governance_manage",
}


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
    # Use the same logical-key lock as enqueue_task. An older failed task
    # cannot be retried alongside a newer active task for the same work.
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext(task.dedupe_key))))
    task = db.scalar(
        select(FinOpsTask).where(FinOpsTask.id == task_id)
        .with_for_update().execution_options(populate_existing=True)
    )
    if task is None:
        db.rollback()
        raise NotFoundError("FinOps 任务不存在")
    if task.status not in {"failed", "success"}:
        db.rollback()
        raise ValidationError("只有已完成或失败的任务可以重新执行")
    active = db.scalar(
        select(FinOpsTask.id).where(
            FinOpsTask.dedupe_key == task.dedupe_key,
            FinOpsTask.id != task_id,
            FinOpsTask.status.in_(ACTIVE_STATUSES),
        ).limit(1)
    )
    if active is not None:
        db.rollback()
        raise ValidationError("相同范围的 FinOps 任务仍在执行，请先等待完成")
    updated = db.execute(
        update(FinOpsTask)
        .where(FinOpsTask.id == task_id, FinOpsTask.status.in_(("failed", "success")))
        .values(
            status="queued", result=None, error_message=None,
            started_at=None, lease_id=None, ended_at=None,
            retry_count=FinOpsTask.retry_count + 1,
            payload={**(task.payload or {}), "user_id": user_id},
        )
        .execution_options(synchronize_session=False)
    )
    if updated.rowcount != 1:
        db.rollback()
        raise ValidationError("任务状态已变更，请刷新后重试")
    db.commit()
    db.refresh(task)
    return task


def _run(task_id: int) -> None:
    """Claim, execute and finalize in separate sessions.

    FinOps service methods commit their own business facts. Keeping the queue
    row in a separate transaction guarantees a task cannot remain ``running``
    because an inner service commit/rollback expired its ORM state.
    """
    lease_id = uuid.uuid4().hex
    with SessionLocal() as db:
        claimed = db.execute(
            update(FinOpsTask)
            .where(FinOpsTask.id == task_id, FinOpsTask.status == "queued")
            .values(status="running", started_at=_now(), lease_id=lease_id, error_message=None)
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
            actor_id = int(payload["user_id"])
            permission = ACTION_PERMISSIONS.get(action)
            if permission is None or not RBACService.check_permission(work_db, actor_id, "finops", permission):
                raise PermissionError("任务触发身份已失效或权限已撤销")
            if action == "cost_line_items_sync":
                result = FinOpsService.sync_cost_line_items(
                    work_db, billing_cycle=str(payload["billing_cycle"]),
                    cloud_types=set(payload.get("cloud_types") or []) or None,
                    user_id=int(payload["user_id"]),
                )
                failed = [str(row["account_id"]) for row in result["items"] if row.get("status") == "failed"]
                if payload.get("refresh_product_summary") and payload.get("execution_source") == "scheduler":
                    from app.services.cloud_resource_center_service import CloudResourceCenterService

                    summary = CloudResourceCenterService.sync_costs(work_db, user_id=actor_id)
                    result["product_summary"] = summary
                    failed.extend(str(row["account_id"]) for row in summary["items"] if not row["supported"])
                if failed:
                    error_message = "账单同步失败的账号：" + "、".join(failed)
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
        finalized = db.execute(
            update(FinOpsTask)
            .where(FinOpsTask.id == task_id, FinOpsTask.status == "running", FinOpsTask.lease_id == lease_id)
            .values(
                status="failed" if error_message else "success",
                result=json_value(result) if result is not None else None,
                error_message=error_message,
                ended_at=_now(),
                lease_id=None,
            )
        )
        db.commit()
        if finalized.rowcount != 1:
            logger.warning("finops task %s finished after losing its lease", task_id)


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
    # A timed-out provider call may still be running. Mark it failed for manual
    # reconciliation; automatic retry could duplicate an external side effect.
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
                status="failed",
                lease_id=None,
                error_message="运行租约超时；核对外部结果后人工重试",
                ended_at=_now(),
            )
        )
        db.commit()
        return int(result.rowcount or 0)
