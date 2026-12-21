"""Accountability guarantees for scheduled FinOps tasks."""
from __future__ import annotations

from threading import Event
from types import SimpleNamespace

from app.models.user import User
from app.tasks import scheduler


class _SessionContext:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *_):
        return False


def test_daily_finops_requires_an_explicit_scheduler_actor(db, monkeypatch):
    enqueued = []
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: _SessionContext(db))
    monkeypatch.setattr(scheduler.settings, "finops_scheduler_actor_id", None)
    monkeypatch.setattr(scheduler.finops_task_service, "enqueue_task", lambda *args, **kwargs: enqueued.append(kwargs))

    scheduler.enqueue_daily_finops_governance()

    assert enqueued == []


def test_daily_finops_rejects_a_missing_inactive_or_non_admin_actor(db, monkeypatch):
    inactive_admin = User(username="inactive-finops-actor", password_hash="x", role="admin", is_active=False)
    non_admin = User(username="viewer-finops-actor", password_hash="x", role="viewer", is_active=True)
    db.add_all([inactive_admin, non_admin])
    db.commit()
    enqueued = []
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: _SessionContext(db))
    monkeypatch.setattr(scheduler.finops_task_service, "enqueue_task", lambda *args, **kwargs: enqueued.append(kwargs))

    for actor_id in (999999, inactive_admin.id, non_admin.id):
        monkeypatch.setattr(scheduler.settings, "finops_scheduler_actor_id", actor_id)
        scheduler.enqueue_daily_finops_governance()

    assert enqueued == []


def test_daily_finops_uses_only_the_configured_active_admin_and_marks_source(db, monkeypatch):
    actor = User(username="finops-scheduler", password_hash="x", role="admin", is_active=True)
    unrelated_admin = User(username="unrelated-admin", password_hash="x", role="admin", is_active=True)
    db.add_all([actor, unrelated_admin])
    db.commit()
    enqueued = []
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: _SessionContext(db))
    monkeypatch.setattr(scheduler.settings, "finops_scheduler_actor_id", actor.id)
    monkeypatch.setattr(
        scheduler.finops_task_service,
        "enqueue_task",
        lambda *args, **kwargs: (enqueued.append(kwargs) or SimpleNamespace(id=len(enqueued)), True),
    )

    scheduler.enqueue_daily_finops_governance()

    assert {job["action"] for job in enqueued} == set(scheduler.finops_task_service.ACTION_PERMISSIONS)
    bills = [job["payload"] for job in enqueued if job["action"] == "cost_line_items_sync"]
    assert sum(p["refresh_product_summary"] for p in bills) == 1
    assert len({p["billing_cycle"] for p in bills}) == len(bills)
    assert {item["user_id"] for item in enqueued} == {actor.id}
    assert all(item["payload"]["execution_source"] == "scheduler" for item in enqueued)
    assert all(item["payload"]["scheduled_actor_id"] == actor.id for item in enqueued)


def test_scheduler_worker_uses_the_dedicated_lifecycle(monkeypatch):
    from scripts import run_scheduler

    stopped = Event()
    stopped.set()
    events = []
    monkeypatch.setattr(run_scheduler.settings, "scheduler_enabled", True)
    monkeypatch.setattr(
        type(run_scheduler.settings),
        "validate_runtime_security",
        lambda _self: events.append("validated"),
    )
    monkeypatch.setattr(run_scheduler, "_configure_logging", lambda: events.append("logging"))
    monkeypatch.setattr(run_scheduler, "start_scheduler", lambda: events.append("started"))
    monkeypatch.setattr(run_scheduler, "shutdown_scheduler", lambda: events.append("stopped"))

    run_scheduler.run(stopped)

    assert events == ["logging", "validated", "started", "stopped"]


def test_api_worker_command_is_bounded_and_does_not_start_the_scheduler():
    from scripts.run_api import command

    assert command(3) == [
        "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "3",
    ]
    assert command(1, bind_host="127.0.0.1") == [
        "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--workers", "1",
    ]
