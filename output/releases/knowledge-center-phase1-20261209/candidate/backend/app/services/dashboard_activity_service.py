"""Completed task activity for the dashboard's existing aggregate permission scope.

Cloud tasks are counted once; their operation audit rows are not counted again.
No creation timestamp is substituted for a missing completion timestamp.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.models.automation import AutomationExecution
from app.models.cloud_resource_center import CloudResourceTask
from app.models.release_process import ReleaseProcess
from app.models.sync_task import SyncTask


def get_task_activity(db: Session, *, hours: int = 24, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    # Include the current, explicitly partial hour. Window is bounded by bucket edges.
    last = now.replace(minute=0, second=0, microsecond=0)
    start = last - timedelta(hours=hours - 1)
    buckets = [start + timedelta(hours=i) for i in range(hours)]
    success_execution = [0] * hours
    success_sync = [0] * hours
    failures = [0] * hours
    partials = [0] * hours
    sources = []
    for key, model, ended, created in (
        ("cloud_tasks", CloudResourceTask, CloudResourceTask.ended_at, CloudResourceTask.created_at),
        ("automation", AutomationExecution, AutomationExecution.ended_at, AutomationExecution.created_at),
        ("delivery", ReleaseProcess, ReleaseProcess.completed_at, ReleaseProcess.created_at),
        ("sync", SyncTask, SyncTask.end_time, SyncTask.start_time),
    ):
        filters = [model.status.in_(["success", "failed", "partial"])]
        if hasattr(model, "is_deleted"):
            filters.append(model.is_deleted.is_(False))
        columns = []
        for bucket in buckets:
            window = and_(ended >= bucket, ended < bucket + timedelta(hours=1), ended <= now)
            for status in ("success", "failed", "partial"):
                columns.append(func.coalesce(func.sum(case((and_(window, model.status == status), 1), else_=0)), 0))
        unclassified = ended.is_(None)
        columns.append(func.coalesce(func.sum(case((unclassified, 1), else_=0)), 0))
        row = db.execute(select(*columns).where(
            *filters,
            or_(and_(ended >= start, ended <= now), and_(ended.is_(None), created >= start, created <= now)),
        )).one()
        successful = success_sync if key == "sync" else success_execution
        for index in range(hours):
            successful[index] += int(row[index * 3])
            failures[index] += int(row[index * 3 + 1])
            partials[index] += int(row[index * 3 + 2])
        sources.append({"key": key, "unclassified": int(row[-1])})
    unclassified_count = sum(item["unclassified"] for item in sources)
    success = sum(success_execution) + sum(success_sync)
    failed = sum(failures)
    partial = sum(partials)
    completed = success + failed + partial
    return {
        "observed_at": now.isoformat(), "expires_at": (now + timedelta(minutes=3)).isoformat(),
        "window_start": start.isoformat(), "window_end": now.isoformat(),
        "scope": "dashboard_aggregate", "completeness": "partial" if unclassified_count else "complete",
        "unclassified": unclassified_count, "sources": sources,
        "success": success, "failed": failed, "partial": partial,
        "completed": completed,
        "success_rate": round(success / completed * 100, 1) if completed and not unclassified_count else None,
        "series": [
            {"key": key, "label": label, "tone": tone, "points": [
                {"bucket": bucket.isoformat(), "bucket_end": min(bucket + timedelta(hours=1), now).isoformat(), "value": values[i]}
                for i, bucket in enumerate(buckets)
            ]}
            for key, label, tone, values in (
                ("successful_executions", "成功执行", "success", success_execution),
                ("successful_syncs", "成功同步", "info", success_sync),
                ("failed_tasks", "失败任务", "danger", failures),
                ("partial_tasks", "部分完成", "warning", partials),
            )
        ],
    }
