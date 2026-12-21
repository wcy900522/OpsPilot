"""Operational readiness must not confuse skipped work with successful work."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models.cloud_account import CloudAccount
from app.models.finops import FinOpsTask
from app.models.monitoring import MonitorNotification
from app.models.platform_health import PlatformHealthSnapshot
from app.models.sync_task import SyncTask
from app.models.user import User
from app.services import dashboard_service, finops_schedule_service as plan
from app.services import platform_health_service as health
from app.tasks import scheduler

NOW = datetime(2026, 11, 17, 4, tzinfo=timezone.utc)


@pytest.fixture
def actor(db, monkeypatch):
    user = User(username="readiness-actor", password_hash="x", role="admin", is_active=True)
    db.add(user)
    db.flush()
    monkeypatch.setattr(plan.settings, "finops_scheduler_actor_id", user.id)
    return user


@pytest.mark.parametrize("task_status,expected", [("partial", "degraded"), ("running", "degraded"), ("queued", "degraded"), ("success", "healthy"), ("failed", "unavailable")])
def test_cloud_sync_requires_complete_success_for_health(db, task_status, expected):
    account = CloudAccount(name="readiness-cloud", cloud_type="aliyun", access_key="ak", secret_key="sk")
    db.add(account)
    db.flush()
    db.add(SyncTask(account_id=account.id, status=task_status, start_time=NOW - timedelta(minutes=5)))
    db.flush()
    result = health._cloud_sync_health(db, NOW)
    assert result["status"] == expected
    assert result["payload"]["healthy"] == int(task_status == "success")
    assert result["payload"]["targets"][0]["last_result"] == task_status


def test_partial_sync_also_expires(db):
    account = CloudAccount(name="old-partial", cloud_type="aliyun", access_key="ak", secret_key="sk")
    db.add(account)
    db.flush()
    db.add(SyncTask(account_id=account.id, status="partial", start_time=NOW - timedelta(days=2)))
    db.flush()
    assert health._cloud_sync_health(db, NOW)["status"] == "unavailable"


def test_missing_actor_is_visible_without_creating_any_task(db, monkeypatch):
    monkeypatch.setattr(plan.settings, "finops_scheduler_actor_id", None)
    result = health._finops_health(db, NOW)
    assert result["status"] == "unconfigured"
    assert result["checks"][0]["status"] == "unconfigured"
    assert result["checks"][1]["status"] == "unknown"
    assert db.scalars(select(FinOpsTask)).all() == []


def test_invalid_actor_is_not_reported_ready(db, actor):
    actor.is_active = False
    db.flush()
    assert plan.schedule_checks(db, NOW)[0]["status"] == "unconfigured"


@pytest.mark.parametrize("outcome,status", [("skipped", "blocked"), ("enqueued", "healthy"), ("failed", "unavailable")])
def test_actual_dispatch_outcome_is_visible(db, actor, outcome, status):
    plan.record_dispatch(db, status=outcome, detail="实际触发记录", now=NOW - timedelta(minutes=10))
    checks = plan.schedule_checks(db, NOW)
    assert checks[1]["status"] == status
    assert checks[1]["detail"] == "实际触发记录"
    assert checks[1]["observed_at"]


def test_previous_daily_run_does_not_prove_current_run_succeeded(db, actor):
    plan.record_dispatch(db, status="enqueued", detail="昨天已触发", now=NOW - timedelta(days=1))
    assert plan.schedule_checks(db, NOW)[1]["status"] == "unknown"


def test_pending_window_is_not_treated_as_success(db, actor):
    during_dispatch = NOW.replace(hour=2, minute=16)
    checks = plan.schedule_checks(db, during_dispatch)
    assert checks[1]["status"] == "unknown"
    assert "等待" in checks[1]["detail"]


def test_notification_gap_is_visible_after_successful_dispatch(db, actor):
    plan.record_dispatch(db, status="enqueued", detail="已入队，尚未代表执行成功", now=NOW)
    result = health._finops_health(db, NOW)
    assert result["status"] == "degraded" and result["checks"][2]["status"] == "unconfigured"
    db.add(MonitorNotification(name="readiness-channel", channel_type="webhook", config={}, enabled=True))
    db.flush()
    assert health._finops_health(db, NOW)["status"] == "healthy"


def test_health_refresh_preserves_dispatch_and_hides_internal_task_ids(db, actor):
    plan.record_dispatch(db, status="enqueued", detail="实际触发", tasks=[{"id": 991, "created": False}], now=NOW)
    health._upsert(db, health._finops_health(db, NOW), NOW)
    db.flush()
    outcome = db.scalar(select(PlatformHealthSnapshot).where(PlatformHealthSnapshot.service_key == plan.OUTCOME_KEY))
    assert outcome.payload["tasks"] == [{"id": 991, "created": False}]
    items = dashboard_service.get_service_health(db)["items"]
    assert plan.OUTCOME_KEY not in {item["key"] for item in items}
    assert "991" not in str(next(item for item in items if item["key"] == "finops"))
    from app.schemas.dashboard import ServiceHealthOut
    parsed = ServiceHealthOut.model_validate(dashboard_service.get_service_health(db))
    assert next(item for item in parsed.items if item.key == "finops").checks


def test_scheduler_records_partial_enqueue_failure(db, actor, monkeypatch):
    from contextlib import nullcontext
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: nullcontext(db))
    calls = []

    def enqueue(*args, **kwargs):
        calls.append(kwargs)
        if len(calls) == 3:
            raise RuntimeError("isolated enqueue failure")
        return SimpleNamespace(id=len(calls)), True

    monkeypatch.setattr(scheduler.finops_task_service, "enqueue_task", enqueue)
    with pytest.raises(RuntimeError, match="isolated enqueue failure"):
        scheduler.enqueue_daily_finops_governance()
    outcome = db.scalar(select(PlatformHealthSnapshot).where(PlatformHealthSnapshot.service_key == plan.OUTCOME_KEY))
    assert outcome.status == "failed" and len(outcome.payload["tasks"]) == 2
    assert "2/5" in outcome.detail
