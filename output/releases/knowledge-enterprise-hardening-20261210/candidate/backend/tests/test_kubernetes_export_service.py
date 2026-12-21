"""Kubernetes background CSV export safety and persistence tests."""
from __future__ import annotations

import asyncio
import csv
import os
from datetime import datetime, timedelta, timezone

import app.models  # noqa: F401
import pytest
from sqlalchemy import update
from sqlalchemy.orm.attributes import set_committed_value
from app.core.config import settings
from app.core.exceptions import AppException
from app.api.kubernetes_center import _export_task
from app.models.k8s import K8sCluster
from app.models.kubernetes_export import KubernetesExportTask
from app.models.user import User
from app.services import kubernetes_export_service as export_module
from app.services.kubernetes_export_service import KubernetesExportService


def test_enqueue_deduplicates_only_active_identical_exports(db):
    user = User(username="exporter", password_hash="x", role="admin")
    cluster = K8sCluster(name="export-cluster", api_server="https://k8s.example.test", status="active")
    db.add_all([user, cluster])
    db.commit()

    first, created = KubernetesExportService.enqueue(
        db, cluster_id=cluster.id, resource_key="pods", created_by=user.id, namespace="prod"
    )
    duplicate, duplicate_created = KubernetesExportService.enqueue(
        db, cluster_id=cluster.id, resource_key="pods", created_by=user.id, namespace="prod"
    )
    different, different_created = KubernetesExportService.enqueue(
        db, cluster_id=cluster.id, resource_key="pods", created_by=user.id, namespace="dev"
    )

    assert created is True
    assert duplicate_created is False
    assert duplicate.id == first.id
    assert different_created is True
    assert different.id != first.id


def test_enqueue_applies_user_quota_after_active_deduplication(db, monkeypatch):
    user = User(username="quota-user", password_hash="x", role="admin")
    cluster = K8sCluster(name="quota-cluster", api_server="https://k8s.example.test", status="active")
    db.add_all([user, cluster])
    db.commit()
    monkeypatch.setattr(settings, "kubernetes_export_max_active_per_user", 1)

    first, created = KubernetesExportService.enqueue(
        db, cluster_id=cluster.id, resource_key="pods", created_by=user.id, namespace="prod"
    )
    duplicate, duplicate_created = KubernetesExportService.enqueue(
        db, cluster_id=cluster.id, resource_key="pods", created_by=user.id, namespace="prod"
    )

    assert created is True
    assert duplicate_created is False
    assert duplicate.id == first.id
    with pytest.raises(AppException) as raised:
        KubernetesExportService.enqueue(
            db, cluster_id=cluster.id, resource_key="pods", created_by=user.id, namespace="dev"
        )
    assert raised.value.status_code == 429
    assert raised.value.code == "k8s_export_user_quota_exceeded"


def test_enqueue_rejects_new_work_when_global_queue_is_full(db, monkeypatch):
    first_user = User(username="queue-user-1", password_hash="x", role="admin")
    second_user = User(username="queue-user-2", password_hash="x", role="admin")
    cluster = K8sCluster(name="queue-cluster", api_server="https://k8s.example.test", status="active")
    db.add_all([first_user, second_user, cluster])
    db.commit()
    monkeypatch.setattr(settings, "kubernetes_export_max_active_per_user", 10)
    monkeypatch.setattr(settings, "kubernetes_export_max_queued_global", 1)

    KubernetesExportService.enqueue(
        db, cluster_id=cluster.id, resource_key="pods", created_by=first_user.id
    )
    with pytest.raises(AppException) as raised:
        KubernetesExportService.enqueue(
            db, cluster_id=cluster.id, resource_key="services", created_by=second_user.id
        )
    assert raised.value.status_code == 503
    assert raised.value.code == "k8s_export_queue_full"


def test_cancel_and_retry_preserve_terminal_task_audit_link(db):
    user = User(username="retry-user", password_hash="x", role="admin")
    cluster = K8sCluster(name="retry-cluster", api_server="https://k8s.example.test", status="active")
    db.add_all([user, cluster])
    db.commit()
    original, _ = KubernetesExportService.enqueue(
        db, cluster_id=cluster.id, resource_key="pods", created_by=user.id, namespace="prod"
    )

    cancelled = KubernetesExportService.cancel(db, original, cancelled_by=user.id)
    retried, created = KubernetesExportService.retry(db, cancelled, created_by=user.id)

    assert cancelled.status == "cancelled"
    assert cancelled.cancelled_by == user.id
    assert cancelled.cancel_requested_at is not None
    assert cancelled.finished_at is not None
    assert created is True
    assert retried.status == "queued"
    assert retried.retry_of_task_id == cancelled.id
    assert retried.id != cancelled.id


def test_running_cancel_is_cooperative_and_terminal_states_reject_cancel(db):
    user = User(username="running-cancel-user", password_hash="x", role="admin")
    cluster = K8sCluster(name="running-cancel-cluster", api_server="https://k8s.example.test")
    db.add_all([user, cluster])
    db.commit()
    task = KubernetesExportTask(
        task_no="kex-running-cancel",
        dedupe_key="running-cancel-key",
        cluster_id=cluster.id,
        resource_key="pods",
        created_by=user.id,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    db.add(task)
    db.commit()

    result = KubernetesExportService.cancel(db, task, cancelled_by=user.id)
    assert result.status == "cancelling"
    assert result.finished_at is None

    result.status = "succeeded"
    db.commit()
    with pytest.raises(AppException) as raised:
        KubernetesExportService.cancel(db, result, cancelled_by=user.id)
    assert raised.value.status_code == 409


def test_cancel_cannot_overwrite_a_success_published_after_task_was_read(db):
    cluster = K8sCluster(name="cancel-race-cluster", api_server="https://k8s.example.test")
    db.add(cluster)
    db.commit()
    task = KubernetesExportTask(
        task_no="kex-cancel-race", dedupe_key="cancel-race",
        cluster_id=cluster.id, resource_key="pods", status="queued",
    )
    db.add(task)
    db.commit()
    task_id = task.id

    # Simulate the request holding a stale queued ORM identity after a worker
    # has already committed a successful result.
    db.execute(
        update(KubernetesExportTask)
        .where(KubernetesExportTask.id == task_id)
        .values(status="succeeded", file_name="published.csv")
        .execution_options(synchronize_session=False)
    )
    db.commit()
    set_committed_value(task, "status", "queued")

    with pytest.raises(AppException) as raised:
        KubernetesExportService.cancel(db, task, cancelled_by=1)
    assert raised.value.status_code == 409
    db.refresh(task)
    assert task.status == "succeeded"
    assert task.file_name == "published.csv"


def test_export_task_lookup_hides_other_users_tasks_for_all_task_actions(db):
    owner = User(username="task-owner", password_hash="x", role="admin")
    outsider = User(username="task-outsider", password_hash="x", role="viewer")
    cluster = K8sCluster(name="owned-cluster", api_server="https://k8s.example.test")
    db.add_all([owner, outsider, cluster])
    db.commit()
    task = KubernetesExportTask(
        task_no="kex-owned",
        dedupe_key="owned-key",
        cluster_id=cluster.id,
        resource_key="pods",
        created_by=owner.id,
        status="failed",
    )
    db.add(task)
    db.commit()

    # Status, cancellation, retry and download endpoints all resolve tasks
    # through this owner-aware lookup before performing their action.
    with pytest.raises(AppException) as raised:
        _export_task(db, outsider, task.task_no)
    assert raised.value.status_code == 404


def test_generate_csv_is_bounded_private_and_formula_safe(tmp_path, monkeypatch):
    class FakeGateway:
        def __init__(self, *_args, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def iter_resource_pages(self, *_args, **_kwargs):
            yield {
                "items": [{
                    "namespace": "prod",
                    "name": "=cmd|' /C calc'!A0",
                    "status": "Running",
                    "uid": "pod-1",
                    "resource_version": "10",
                    "created_at": "2026-07-21T00:00:00Z",
                    "labels": {"app": "api"},
                    "annotations": {},
                }],
                "scanned_items": 2,
                "matched_items": 1,
            }

    monkeypatch.setattr(export_module, "KubernetesGateway", FakeGateway)
    monkeypatch.setattr(settings, "kubernetes_export_max_bytes", 1024 * 1024)
    task = KubernetesExportTask(
        task_no="kex-test",
        dedupe_key="x",
        cluster_id=7,
        resource_key="pods",
        namespace="prod",
        status="running",
    )
    cluster = K8sCluster(id=7, name="cluster", api_server="https://k8s.example.test")
    target = tmp_path / "export.csv.part"
    progress = []

    scanned, exported = asyncio.run(KubernetesExportService.generate_file(
        task, cluster, target, progress=lambda seen, written: progress.append((seen, written))
    ))

    assert (scanned, exported) == (2, 1)
    assert progress == [(2, 1)]
    assert os.stat(target).st_mode & 0o777 == 0o600
    with target.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["name"].startswith("'=")
    assert rows[0]["labels"] == '{"app":"api"}'
    assert "cluster_id" in rows[0]


def test_serialized_export_never_exposes_server_file_name():
    task = KubernetesExportTask(
        task_no="kex-safe",
        dedupe_key="x",
        cluster_id=1,
        resource_key="pods",
        status="succeeded",
        file_name="private-server-path.csv",
        file_size=100,
    )
    data = KubernetesExportService.serialize(task)
    assert "file_name" not in data
    assert data["download_available"] is True


def test_running_export_cooperatively_cancels_and_removes_partial_file(tmp_path, monkeypatch, session_factory):
    # Use the shared transaction-bound factory so the background worker cannot
    # leave committed rows visible to later PostgreSQL tests.
    TestSession = session_factory
    with TestSession() as db:
        user = User(username="cancel-user", password_hash="x", role="admin")
        cluster = K8sCluster(name="cancel-cluster", api_server="https://k8s.example.test", status="active")
        db.add_all([user, cluster])
        db.commit()
        task = KubernetesExportTask(
            task_no="kex-cooperative-cancel",
            dedupe_key="cancel-key",
            cluster_id=cluster.id,
            resource_key="pods",
            created_by=user.id,
            status="queued",
        )
        db.add(task)
        db.commit()
        task_id = task.id

    class CancellingGateway:
        def __init__(self, *_args, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def iter_resource_pages(self, *_args, **_kwargs):
            with TestSession() as db:
                current = db.get(KubernetesExportTask, task_id)
                current.status = "cancelling"
                current.cancel_requested_at = datetime.now(timezone.utc)
                db.commit()
            yield {
                "items": [{"namespace": "prod", "name": "pod-1", "status": "Running"}],
                "scanned_items": 1,
                "matched_items": 1,
            }

    monkeypatch.setattr(export_module, "SessionLocal", TestSession)
    monkeypatch.setattr(export_module, "KubernetesGateway", CancellingGateway)
    monkeypatch.setattr(settings, "kubernetes_export_dir", str(tmp_path))

    asyncio.run(KubernetesExportService.execute_task(task_id))

    with TestSession() as db:
        finished = db.get(KubernetesExportTask, task_id)
        assert finished.status == "cancelled"
        assert finished.finished_at is not None
        assert finished.file_name is None
    assert not (tmp_path / "kex-cooperative-cancel.csv.part").exists()
    assert not (tmp_path / "kex-cooperative-cancel.csv").exists()


def test_oversized_export_fails_without_publishing_a_file(tmp_path, monkeypatch, session_factory):
    TestSession = session_factory
    with TestSession() as db:
        user = User(username="large-user", password_hash="x", role="admin")
        cluster = K8sCluster(name="large-cluster", api_server="https://k8s.example.test", status="active")
        db.add_all([user, cluster])
        db.commit()
        task = KubernetesExportTask(
            task_no="kex-too-large",
            dedupe_key="large-key",
            cluster_id=cluster.id,
            resource_key="configmaps",
            created_by=user.id,
            status="queued",
        )
        db.add(task)
        db.commit()
        task_id = task.id

    class LargeGateway:
        def __init__(self, *_args, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def iter_resource_pages(self, *_args, **_kwargs):
            yield {
                "items": [{
                    "namespace": "prod",
                    "name": "large-config",
                    "status": "Active",
                    "annotations": {"payload": "x" * 4096},
                }],
                "scanned_items": 1,
                "matched_items": 1,
            }

    monkeypatch.setattr(export_module, "SessionLocal", TestSession)
    monkeypatch.setattr(export_module, "KubernetesGateway", LargeGateway)
    monkeypatch.setattr(settings, "kubernetes_export_dir", str(tmp_path))
    monkeypatch.setattr(settings, "kubernetes_export_max_bytes", 256)

    asyncio.run(KubernetesExportService.execute_task(task_id))

    with TestSession() as db:
        finished = db.get(KubernetesExportTask, task_id)
        assert finished.status == "failed"
        assert "安全大小限制" in finished.error_message
        assert finished.file_name is None
    assert not (tmp_path / "kex-too-large.csv.part").exists()
    assert not (tmp_path / "kex-too-large.csv").exists()


def test_interrupted_exports_are_terminal_without_replaying_files(tmp_path, monkeypatch, session_factory):
    TestSession = session_factory
    with TestSession() as db:
        cluster = K8sCluster(name="recovery-cluster", api_server="https://k8s.example.test")
        db.add(cluster)
        db.commit()
        old = datetime.now(timezone.utc) - timedelta(hours=2)
        tasks = [
            KubernetesExportTask(
                task_no=f"kex-recovery-{status}", dedupe_key=f"recovery-{status}",
                cluster_id=cluster.id, resource_key="pods", status=status,
                started_at=old,
            )
            for status in ("running", "cancelling", "succeeded")
        ]
        db.add_all(tasks)
        db.commit()

    monkeypatch.setattr(export_module, "SessionLocal", TestSession)
    monkeypatch.setattr(settings, "kubernetes_export_dir", str(tmp_path))
    for status in ("running", "cancelling", "succeeded"):
        (tmp_path / f"kex-recovery-{status}.csv.part").write_text("partial")

    assert KubernetesExportService.recover_interrupted_tasks(max_age_minutes=60) == 2

    with TestSession() as db:
        statuses = {task.task_no: task for task in db.query(KubernetesExportTask).all()}
        failed = statuses["kex-recovery-running"]
        assert failed.status == "failed"
        assert failed.finished_at is not None
        assert "手动重试" in failed.error_message
        assert statuses["kex-recovery-cancelling"].status == "cancelled"
        assert statuses["kex-recovery-succeeded"].status == "succeeded"
    assert KubernetesExportService.process_queued_tasks() == 0
    assert not (tmp_path / "kex-recovery-running.csv.part").exists()
    assert not (tmp_path / "kex-recovery-cancelling.csv.part").exists()
    assert (tmp_path / "kex-recovery-succeeded.csv.part").exists()


def test_recovered_export_worker_cannot_publish_file(tmp_path, monkeypatch, session_factory):
    TestSession = session_factory
    with TestSession() as db:
        cluster = K8sCluster(name="late-worker-cluster", api_server="https://k8s.example.test")
        db.add(cluster)
        db.commit()
        task = KubernetesExportTask(
            task_no="kex-late-worker", dedupe_key="late-worker",
            cluster_id=cluster.id, resource_key="pods", status="queued",
        )
        db.add(task)
        db.commit()
        task_id = task.id

    class RecoveryGateway:
        def __init__(self, *_args, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def iter_resource_pages(self, *_args, **_kwargs):
            assert KubernetesExportService.recover_interrupted_tasks(max_age_minutes=0) == 1
            yield {"items": [{"name": "pod-1"}], "scanned_items": 1}

    monkeypatch.setattr(export_module, "SessionLocal", TestSession)
    monkeypatch.setattr(export_module, "KubernetesGateway", RecoveryGateway)
    monkeypatch.setattr(settings, "kubernetes_export_dir", str(tmp_path))

    asyncio.run(KubernetesExportService.execute_task(task_id))

    with TestSession() as db:
        assert db.get(KubernetesExportTask, task_id).status == "failed"
    assert not (tmp_path / "kex-late-worker.csv").exists()
