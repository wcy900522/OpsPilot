"""Kubernetes background CSV export safety and persistence tests."""
from __future__ import annotations

import asyncio
import csv
import os
from datetime import datetime, timezone

import app.models  # noqa: F401
import pytest
from app.core.config import settings
from app.core.exceptions import AppException
from app.api.kubernetes_center import _export_task
from app.database.base import Base
from app.models.k8s import K8sCluster
from app.models.kubernetes_export import KubernetesExportTask
from app.models.user import User
from app.services import kubernetes_export_service as export_module
from app.services.kubernetes_export_service import KubernetesExportService
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


def test_enqueue_deduplicates_only_active_identical_exports():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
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
    db.close()


def test_enqueue_applies_user_quota_after_active_deduplication(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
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
    db.close()


def test_enqueue_rejects_new_work_when_global_queue_is_full(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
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
    db.close()


def test_cancel_and_retry_preserve_terminal_task_audit_link():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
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
    db.close()


def test_running_cancel_is_cooperative_and_terminal_states_reject_cancel():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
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
    db.close()


def test_export_task_lookup_hides_other_users_tasks_for_all_task_actions():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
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
    db.close()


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


def test_running_export_cooperatively_cancels_and_removes_partial_file(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, expire_on_commit=False)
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


def test_oversized_export_fails_without_publishing_a_file(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, expire_on_commit=False)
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
