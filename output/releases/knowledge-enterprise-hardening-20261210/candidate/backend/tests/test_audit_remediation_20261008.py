"""Regression checks for the concrete failures reproduced in the 2026-10 audit."""
from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy import update
from sqlalchemy.orm.attributes import set_committed_value
from starlette.requests import Request

from app.api import file_manager
from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.core.request_metrics import RequestMetrics
from app.models.finops import FinOpsTask
from app.models.user import User
from app.services import finops_task_service


def test_special_character_credentials_round_trip_through_urls():
    password = "p@/:%#?word"
    settings = Settings(_env_file=None, app_env="test", postgres_password=password, redis_password=password)
    assert make_url(settings.database_url).password == password
    assert make_url(settings.database_url).host == settings.postgres_host
    assert unquote(urlsplit(settings.redis_url).password) == password


def test_latency_histogram_storage_does_not_grow_with_requests():
    metrics = RequestMetrics()
    for _ in range(10000):
        metrics.record(method="GET", path="/fixed", status_code=200, latency_seconds=0.02)
    output = metrics.prometheus_text()
    assert len(metrics._durations) == 1
    assert len(next(iter(metrics._durations.values())).buckets) == 11
    assert 'opspilot_http_request_duration_seconds_count{method="GET",path="/fixed"} 10000' in output
    assert 'opspilot_http_request_duration_seconds_bucket{method="GET",path="/fixed",le="0.025"} 10000' in output


def test_sftp_download_keeps_raw_bytes(db, monkeypatch):
    payload = b"\x00\xff\x80binary"
    closed = []

    def copy_to_path(_remote, local, **_kwargs):
        with open(local, "wb") as output:
            output.write(payload)
        return len(payload)

    service = SimpleNamespace(download_file_to_path=copy_to_path, close=lambda: closed.append(True))
    monkeypatch.setattr(file_manager, "get_sftp_service", lambda *_args: service)
    monkeypatch.setattr(file_manager, "log_file_operation", lambda *_args: None)
    monkeypatch.setattr(file_manager, "_record_file_action", lambda *_args, **_kwargs: None)
    response = file_manager.download_file(
        resource_id=1, credential_id=2, path="/backup/archive.bin", db=db,
        user=SimpleNamespace(id=3), request=Request({"type": "http", "headers": []}),
    )
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["content-disposition"].endswith("archive.bin")
    assert closed == [True]

    sent = []

    async def send(message):
        sent.append(message)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    asyncio.run(response({"type": "http", "method": "GET", "headers": []}, receive, send))
    assert b"".join(message.get("body", b"") for message in sent) == payload
    assert not os.path.exists(response.path)


def test_sftp_temporary_copy_is_removed_on_client_send_failure(tmp_path):
    local = tmp_path / "private-download"
    local.write_bytes(b"data")
    response = file_manager._PrivateDownloadResponse(str(local), media_type="application/octet-stream")

    async def send(message):
        if message["type"] == "http.response.body":
            raise ConnectionError("client disconnected")

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    with pytest.raises(ConnectionError):
        asyncio.run(response({"type": "http", "method": "GET", "headers": []}, receive, send))
    assert not local.exists()


def test_finops_worker_blocks_disabled_actor_before_business_call(db, session_factory, monkeypatch):
    actor = User(username="disabled-finops-task", password_hash="x", role="admin", is_active=False)
    db.add(actor)
    db.flush()
    task = FinOpsTask(task_no="fot-disabled", action="recommendation_generate", dedupe_key="test-disabled",
                      payload={"user_id": actor.id}, status="queued")
    db.add(task)
    db.commit()
    calls = []
    monkeypatch.setattr(finops_task_service, "SessionLocal", session_factory)
    monkeypatch.setattr(finops_task_service.FinOpsService, "generate_recommendations",
                        lambda *_args, **_kwargs: calls.append(1))

    finops_task_service.run_task(task.id)
    db.refresh(task)
    assert task.status == "failed"
    assert calls == []


def test_finops_old_worker_cannot_finalize_new_lease(db, session_factory, monkeypatch):
    actor = User(username="lease-finops-task", password_hash="x", role="admin", is_active=True)
    db.add(actor)
    db.flush()
    task = FinOpsTask(task_no="fot-lease", action="recommendation_generate", dedupe_key="test-lease",
                      payload={"user_id": actor.id}, status="queued")
    db.add(task)
    db.commit()
    monkeypatch.setattr(finops_task_service, "SessionLocal", session_factory)

    task_id = task.id

    def supersede_lease(work_db, *, user_id):
        work_db.execute(update(FinOpsTask).where(FinOpsTask.id == task_id).values(lease_id="new-owner"))
        work_db.commit()
        return {"generated": 1}

    monkeypatch.setattr(finops_task_service.FinOpsService, "generate_recommendations", supersede_lease)
    finops_task_service.run_task(task.id)
    db.refresh(task)
    assert (task.status, task.lease_id, task.result) == ("running", "new-owner", None)


def test_finops_retry_rejects_stale_task_status_without_clearing_lease(db):
    task = FinOpsTask(
        task_no="fot-stale-retry", action="recommendation_generate",
        dedupe_key="stale-retry", payload={"user_id": 1}, status="failed",
    )
    db.add(task)
    db.commit()
    task_id = task.id

    db.execute(
        update(FinOpsTask).where(FinOpsTask.id == task_id)
        .values(status="running", lease_id="new-worker")
        .execution_options(synchronize_session=False)
    )
    db.commit()
    set_committed_value(task, "status", "failed")

    with pytest.raises(ValidationError):
        finops_task_service.retry_task(db, task_id=task_id, user_id=2)
    db.refresh(task)
    assert (task.status, task.lease_id, task.retry_count) == ("running", "new-worker", 0)


def test_finops_retry_respects_newer_active_task_with_same_key(db):
    old = FinOpsTask(
        task_no="fot-old-retry", action="recommendation_generate",
        dedupe_key="same-work", payload={"user_id": 1}, status="failed",
    )
    newer = FinOpsTask(
        task_no="fot-newer-active", action="recommendation_generate",
        dedupe_key="same-work", payload={"user_id": 1}, status="queued",
    )
    db.add_all([old, newer])
    db.commit()

    with pytest.raises(ValidationError):
        finops_task_service.retry_task(db, task_id=old.id, user_id=2)
    db.refresh(old)
    assert old.status == "failed"

    newer.status = "success"
    db.commit()
    retried = finops_task_service.retry_task(db, task_id=old.id, user_id=2)
    assert (retried.status, retried.retry_count, retried.payload["user_id"]) == ("queued", 1, 2)
    with pytest.raises(ValidationError):
        finops_task_service.retry_task(db, task_id=old.id, user_id=2)
