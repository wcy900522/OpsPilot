"""Persistent, bounded background exports of live Kubernetes resource summaries."""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppException
from app.database.session import SessionLocal
from app.models.k8s import K8sCluster
from app.models.kubernetes_export import KubernetesExportTask
from app.services.kubernetes_gateway import KubernetesGateway


logger = logging.getLogger("opspilot.kubernetes_export")
ACTIVE_STATUSES = ("queued", "running", "cancelling")
RETRYABLE_STATUSES = ("failed", "cancelled", "expired")
QUEUE_CAPACITY_LOCK = "opspilot:kubernetes-export:queue-capacity"
CSV_COLUMNS = (
    "cluster_id", "resource_type", "namespace", "name", "status", "uid",
    "resource_version", "created_at", "labels", "annotations", "details_json",
)


class ExportCancellationRequested(Exception):
    """Internal cooperative-cancellation signal; never exposed as a failure."""


def export_root() -> Path:
    configured = Path(settings.kubernetes_export_dir).expanduser()
    root = configured if configured.is_absolute() else Path(__file__).resolve().parents[2] / configured
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(root, 0o700)
    return root.resolve()


def _safe_csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    else:
        text = str(value)
    # Prevent spreadsheet formula execution when an exported file is opened.
    if text.startswith(("=", "+", "-", "@")):
        return f"'{text}"
    return text


def _dedupe_key(*, cluster_id: int, resource_key: str, created_by: int, filters: dict[str, Any]) -> str:
    raw = json.dumps(
        {"cluster_id": cluster_id, "resource_key": resource_key, "created_by": created_by, **filters},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class KubernetesExportService:
    @staticmethod
    def serialize(task: KubernetesExportTask) -> dict[str, Any]:
        return {
            "task_no": task.task_no,
            "cluster_id": task.cluster_id,
            "resource_key": task.resource_key,
            "namespace": task.namespace,
            "keyword": task.keyword,
            "label_selector": task.label_selector,
            "field_selector": task.field_selector,
            "retry_of_task_id": task.retry_of_task_id,
            "status": task.status,
            "scanned_items": task.scanned_items,
            "exported_items": task.exported_items,
            "file_size": task.file_size,
            "file_sha256": task.file_sha256,
            "error_message": task.error_message,
            "created_by": task.created_by,
            "cancelled_by": task.cancelled_by,
            "started_at": task.started_at.isoformat() if task.started_at else None,
            "cancel_requested_at": (
                task.cancel_requested_at.isoformat() if task.cancel_requested_at else None
            ),
            "finished_at": task.finished_at.isoformat() if task.finished_at else None,
            "expires_at": task.expires_at.isoformat() if task.expires_at else None,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "download_available": task.status == "succeeded" and bool(task.file_name),
        }

    @staticmethod
    def enqueue(
        db: Session,
        *,
        cluster_id: int,
        resource_key: str,
        created_by: int,
        namespace: str | None = None,
        keyword: str | None = None,
        label_selector: str | None = None,
        field_selector: str | None = None,
        retry_of_task_id: int | None = None,
    ) -> tuple[KubernetesExportTask, bool]:
        filters = {
            "namespace": namespace or None,
            "keyword": (keyword or "").strip() or None,
            "label_selector": (label_selector or "").strip() or None,
            "field_selector": (field_selector or "").strip() or None,
        }
        dedupe = _dedupe_key(
            cluster_id=cluster_id, resource_key=resource_key, created_by=created_by, filters=filters
        )
        # Serialize capacity decisions across API processes. The same lock also
        # makes the active-task deduplication deterministic before insertion.
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(select(func.pg_advisory_xact_lock(func.hashtext(QUEUE_CAPACITY_LOCK))))
        existing = db.scalar(
            select(KubernetesExportTask)
            .where(
                KubernetesExportTask.dedupe_key == dedupe,
                KubernetesExportTask.status.in_(ACTIVE_STATUSES),
            )
            .order_by(KubernetesExportTask.id.desc())
        )
        if existing:
            return existing, False
        active_for_user = db.scalar(
            select(func.count())
            .select_from(KubernetesExportTask)
            .where(
                KubernetesExportTask.created_by == created_by,
                KubernetesExportTask.status.in_(ACTIVE_STATUSES),
            )
        ) or 0
        if active_for_user >= settings.kubernetes_export_max_active_per_user:
            raise AppException(
                f"每个用户最多可同时保留{settings.kubernetes_export_max_active_per_user}个导出任务",
                status_code=429,
                code="k8s_export_user_quota_exceeded",
            )
        queued_global = db.scalar(
            select(func.count())
            .select_from(KubernetesExportTask)
            .where(KubernetesExportTask.status == "queued")
        ) or 0
        if queued_global >= settings.kubernetes_export_max_queued_global:
            raise AppException(
                "Kubernetes导出队列已满，请稍后重试",
                status_code=503,
                code="k8s_export_queue_full",
            )
        task = KubernetesExportTask(
            task_no=f"kex-{uuid4().hex[:24]}",
            dedupe_key=dedupe,
            cluster_id=cluster_id,
            resource_key=resource_key,
            created_by=created_by,
            retry_of_task_id=retry_of_task_id,
            status="queued",
            **filters,
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        return task, True

    @staticmethod
    def cancel(
        db: Session,
        task: KubernetesExportTask,
        *,
        cancelled_by: int,
    ) -> KubernetesExportTask:
        """Request cancellation without killing a scheduler thread."""
        now = datetime.now(timezone.utc)
        # The API may have loaded ``task`` before a worker published its file.
        # Change state only if the persisted status still permits cancellation.
        queued = db.execute(
            update(KubernetesExportTask)
            .where(KubernetesExportTask.id == task.id, KubernetesExportTask.status == "queued")
            .values(
                status="cancelled", finished_at=now,
                cancel_requested_at=now, cancelled_by=cancelled_by, error_message=None,
            )
            .execution_options(synchronize_session=False)
        )
        if queued.rowcount != 1:
            running = db.execute(
                update(KubernetesExportTask)
                .where(KubernetesExportTask.id == task.id, KubernetesExportTask.status == "running")
                .values(
                    status="cancelling", cancel_requested_at=now,
                    cancelled_by=cancelled_by, error_message=None,
                )
                .execution_options(synchronize_session=False)
            )
            if running.rowcount != 1:
                db.rollback()
                db.refresh(task)
                if task.status in {"cancelled", "cancelling"}:
                    return task
                raise AppException("当前状态的导出任务不可取消", status_code=409)
        db.commit()
        db.refresh(task)
        return task

    @staticmethod
    def retry(
        db: Session,
        task: KubernetesExportTask,
        *,
        created_by: int,
    ) -> tuple[KubernetesExportTask, bool]:
        """Create a new linked task, preserving the terminal task as audit history."""
        if task.status not in RETRYABLE_STATUSES:
            raise AppException("仅失败、已取消或已过期的导出任务可重试", status_code=409)
        return KubernetesExportService.enqueue(
            db,
            cluster_id=task.cluster_id,
            resource_key=task.resource_key,
            created_by=created_by,
            namespace=task.namespace,
            keyword=task.keyword,
            label_selector=task.label_selector,
            field_selector=task.field_selector,
            retry_of_task_id=task.id,
        )

    @staticmethod
    async def generate_file(
        task: KubernetesExportTask,
        cluster: K8sCluster,
        path: Path,
        *,
        progress: Callable[[int, int], None] | None = None,
    ) -> tuple[int, int]:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        scanned = exported = 0
        with os.fdopen(descriptor, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            async with KubernetesGateway(cluster, timeout=60) as gateway:
                async for page in gateway.iter_resource_pages(
                    task.resource_key,
                    namespace=task.namespace,
                    keyword=task.keyword,
                    label_selector=task.label_selector,
                    field_selector=task.field_selector,
                    max_items=settings.kubernetes_export_max_items,
                ):
                    scanned = page["scanned_items"]
                    for item in page["items"]:
                        row = {
                            "cluster_id": cluster.id,
                            "resource_type": task.resource_key,
                            "namespace": item.get("namespace"),
                            "name": item.get("name"),
                            "status": item.get("status"),
                            "uid": item.get("uid"),
                            "resource_version": item.get("resource_version"),
                            "created_at": item.get("created_at"),
                            "labels": item.get("labels") or {},
                            "annotations": item.get("annotations") or {},
                            "details_json": item,
                        }
                        writer.writerow({key: _safe_csv_value(value) for key, value in row.items()})
                        exported += 1
                    handle.flush()
                    if path.stat().st_size > settings.kubernetes_export_max_bytes:
                        raise AppException("CSV导出文件超过安全大小限制", status_code=413)
                    if progress:
                        progress(scanned, exported)
        return scanned, exported

    @staticmethod
    async def execute_task(task_id: int) -> None:
        with SessionLocal() as db:
            claimed = db.execute(
                update(KubernetesExportTask)
                .where(KubernetesExportTask.id == task_id, KubernetesExportTask.status == "queued")
                .values(status="running", started_at=datetime.now(timezone.utc), error_message=None)
            )
            db.commit()
            if claimed.rowcount != 1:
                return
            task = db.get(KubernetesExportTask, task_id)
            cluster = db.get(K8sCluster, task.cluster_id) if task else None
            if not task or not cluster:
                return
            db.expunge(task)
            db.expunge(cluster)

        root = export_root()
        partial = root / f"{task.task_no}.csv.part"
        final = root / f"{task.task_no}.csv"

        def update_progress(scanned: int, exported: int) -> None:
            with SessionLocal() as progress_db:
                current = progress_db.get(KubernetesExportTask, task_id)
                if current is None:
                    raise ExportCancellationRequested()
                if current.status in {"cancelling", "cancelled"}:
                    raise ExportCancellationRequested()
                if current.status != "running":
                    raise AppException("导出任务状态已变更，文件生成已停止", status_code=409)
                current.scanned_items = scanned
                current.exported_items = exported
                progress_db.commit()

        error_message: str | None = None
        cancelled = False
        scanned = exported = 0
        try:
            update_progress(0, 0)
            scanned, exported = await KubernetesExportService.generate_file(
                task, cluster, partial, progress=update_progress
            )
            digest = _sha256_file(partial)
            file_size = partial.stat().st_size
            finished = datetime.now(timezone.utc)
            with SessionLocal() as db:
                current = db.scalar(
                    select(KubernetesExportTask)
                    .where(KubernetesExportTask.id == task_id)
                    .with_for_update()
                )
                if current is None or current.status in {"cancelling", "cancelled"}:
                    raise ExportCancellationRequested()
                if current.status != "running":
                    raise AppException("导出任务状态已变更，文件发布已停止", status_code=409)
                os.replace(partial, final)
                current.status = "succeeded"
                current.scanned_items = scanned
                current.exported_items = exported
                current.file_name = final.name
                current.file_size = file_size
                current.file_sha256 = digest
                current.finished_at = finished
                current.expires_at = finished + timedelta(hours=settings.kubernetes_export_retention_hours)
                try:
                    db.commit()
                except Exception:
                    final.unlink(missing_ok=True)
                    raise
            return
        except ExportCancellationRequested:
            cancelled = True
        except AppException as exc:
            error_message = exc.message[:1000]
        except Exception:  # noqa: BLE001 - do not persist arbitrary upstream details
            error_message = "Kubernetes资源导出发生未预期错误"
            logger.exception("Kubernetes export task %s failed", task.task_no)
        finally:
            if partial.exists():
                partial.unlink(missing_ok=True)
            if cancelled and final.exists():
                final.unlink(missing_ok=True)

        with SessionLocal() as db:
            current = db.get(KubernetesExportTask, task_id)
            if current and current.status in {"running", "cancelling"}:
                current.status = "cancelled" if cancelled or current.status == "cancelling" else "failed"
                current.error_message = None if current.status == "cancelled" else error_message
                current.finished_at = datetime.now(timezone.utc)
                db.commit()

    @staticmethod
    def process_queued_tasks(limit: int | None = None) -> int:
        import asyncio

        batch_size = limit if limit is not None else settings.kubernetes_export_worker_batch_size
        with SessionLocal() as db:
            ids = list(db.scalars(
                select(KubernetesExportTask.id)
                .where(KubernetesExportTask.status == "queued")
                .order_by(KubernetesExportTask.id)
                .limit(batch_size)
            ).all())
        for task_id in ids:
            asyncio.run(KubernetesExportService.execute_task(task_id))
        return len(ids)

    @staticmethod
    def recover_interrupted_tasks(max_age_minutes: int = 60) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=max_age_minutes)
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            # Conditional updates serialize with the final publish lock. A
            # worker that completed after an earlier read must not be reset,
            # and a worker still writing must never be replayed into the same
            # task_no / .part file by another process.
            failed = db.scalars(
                update(KubernetesExportTask)
                .where(
                    KubernetesExportTask.status == "running",
                    KubernetesExportTask.started_at < cutoff,
                )
                .values(
                    status="failed",
                    finished_at=now,
                    error_message="任务可能已中断；请核对后手动重试导出",
                )
                .returning(KubernetesExportTask.task_no)
            ).all()
            cancelled = db.scalars(
                update(KubernetesExportTask)
                .where(
                    KubernetesExportTask.status == "cancelling",
                    KubernetesExportTask.started_at < cutoff,
                )
                .values(status="cancelled", finished_at=now, error_message=None)
                .returning(KubernetesExportTask.task_no)
            ).all()
            db.commit()
        root = export_root()
        for task_no in (*failed, *cancelled):
            (root / f"{task_no}.csv.part").unlink(missing_ok=True)
        return len(failed) + len(cancelled)

    @staticmethod
    def cleanup_expired() -> int:
        now = datetime.now(timezone.utc)
        root = export_root()
        with SessionLocal() as db:
            tasks = list(db.scalars(
                select(KubernetesExportTask).where(
                    KubernetesExportTask.status == "succeeded",
                    KubernetesExportTask.expires_at <= now,
                )
            ).all())
            for task in tasks:
                if task.file_name:
                    candidate = (root / Path(task.file_name).name).resolve()
                    if candidate.parent == root:
                        candidate.unlink(missing_ok=True)
                task.status = "expired"
                task.file_name = None
            db.commit()
            return len(tasks)

    @staticmethod
    def file_path(task: KubernetesExportTask) -> Path:
        if task.status != "succeeded" or not task.file_name:
            raise AppException("导出文件尚不可下载", status_code=409)
        root = export_root()
        candidate = (root / Path(task.file_name).name).resolve()
        if candidate.parent != root or not candidate.is_file():
            raise AppException("导出文件不存在或已过期", status_code=410)
        return candidate
