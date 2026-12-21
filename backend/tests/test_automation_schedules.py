"""Automation schedule validation, persistence and due-run tests."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core.exceptions import AppException
from app.models.automation import AutomationJob, AutomationSchedule, AutomationScript
from app.models.user import User
from app.schemas.automation import ScheduleCreate, ScheduleUpdate
from app.services.automation_service import AutomationService

@pytest.fixture
def seeded(db):
    user = User(username="schedule-admin", password_hash="x", role="admin", is_active=True)
    script = AutomationScript(
        name="schedule-script",
        script_type="shell",
        content="true",
        risk_level="normal",
        status="active",
    )
    db.add_all([user, script])
    db.flush()
    job = AutomationJob(
        name="schedule-job",
        job_type="script",
        script_id=script.id,
        target_scope={"resource_ids": [1]},
        strategy="parallel",
        status="active",
    )
    draft = AutomationJob(
        name="draft-job",
        job_type="script",
        script_id=script.id,
        target_scope={"resource_ids": [1]},
        strategy="parallel",
        status="draft",
    )
    db.add_all([job, draft])
    db.commit()
    return SimpleNamespace(user=user, script=script, job=job, draft=draft)


def test_create_and_update_schedule_calculates_truthful_next_run(db, seeded):
    created = AutomationService.create_schedule(
        db,
        ScheduleCreate(
            name="每五分钟巡检",
            job_id=seeded.job.id,
            cron_expr="*/5 * * * *",
            timezone="Asia/Shanghai",
        ),
        seeded.user.id,
    )

    assert created["job_name"] == "schedule-job"
    assert created["next_run_at"] is not None
    next_run_at = created["next_run_at"]
    if next_run_at.tzinfo is None:  # SQLite drops timezone metadata in tests.
        next_run_at = next_run_at.replace(tzinfo=timezone.utc)
    assert next_run_at > datetime.now(timezone.utc)

    renamed = AutomationService.update_schedule(
        db,
        created["id"],
        ScheduleUpdate(name="更名后仍保持执行时间"),
        seeded.user.id,
    )
    assert renamed["next_run_at"] == created["next_run_at"]

    disabled = AutomationService.update_schedule(
        db,
        created["id"],
        ScheduleUpdate(enabled=False),
        seeded.user.id,
    )
    assert disabled["enabled"] is False
    assert disabled["next_run_at"] is None


def test_schedule_rejects_invalid_cron_timezone_and_draft_job(db, seeded):
    with pytest.raises(AppException, match="Cron"):
        AutomationService.create_schedule(
            db,
            ScheduleCreate(name="bad-cron", job_id=seeded.job.id, cron_expr="bad cron value"),
            seeded.user.id,
        )
    with pytest.raises(AppException, match="时区"):
        AutomationService.create_schedule(
            db,
            ScheduleCreate(
                name="bad-timezone",
                job_id=seeded.job.id,
                cron_expr="0 * * * *",
                timezone="Mars/Olympus",
            ),
            seeded.user.id,
        )
    with pytest.raises(AppException, match="active"):
        AutomationService.create_schedule(
            db,
            ScheduleCreate(name="draft", job_id=seeded.draft.id, cron_expr="0 * * * *"),
            seeded.user.id,
        )


def test_due_schedule_advances_before_dispatch_and_marks_trigger_type(db, seeded, monkeypatch):
    created = AutomationService.create_schedule(
        db,
        ScheduleCreate(name="due", job_id=seeded.job.id, cron_expr="* * * * *"),
        seeded.user.id,
    )
    row = db.get(AutomationSchedule, created["id"])
    row.next_run_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db.commit()
    calls = []

    def fake_execute(session, request, user_id, *, trigger_type="manual"):
        calls.append((request.job_id, user_id, trigger_type))
        return SimpleNamespace(id=1)

    monkeypatch.setattr(AutomationService, "execute", staticmethod(fake_execute))
    result = AutomationService.process_due_schedules(db)

    refreshed = db.scalar(select(AutomationSchedule).where(AutomationSchedule.id == row.id))
    assert result == {"due": 1, "executed": 1, "failed": 0}
    assert calls == [(seeded.job.id, seeded.user.id, "schedule")]
    assert refreshed.last_run_at is not None
    next_run_at = refreshed.next_run_at
    if next_run_at.tzinfo is None:
        next_run_at = next_run_at.replace(tzinfo=timezone.utc)
    assert next_run_at > datetime.now(timezone.utc)


def test_due_schedule_with_corrupt_cron_is_disabled(db, seeded, monkeypatch):
    row = AutomationSchedule(
        name="legacy-invalid-cron",
        job_id=seeded.job.id,
        cron_expr="invalid cron",
        timezone="Asia/Shanghai",
        enabled=True,
        next_run_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        created_by=seeded.user.id,
    )
    db.add(row)
    db.commit()
    monkeypatch.setattr(
        AutomationService,
        "execute",
        staticmethod(lambda *args, **kwargs: pytest.fail("invalid schedule executed")),
    )

    assert AutomationService.process_due_schedules(db) == {"due": 1, "executed": 0, "failed": 1}
    db.refresh(row)
    assert row.enabled is False
    assert row.next_run_at is None


def test_list_and_soft_delete_schedule(db, seeded):
    created = AutomationService.create_schedule(
        db,
        ScheduleCreate(name="nightly", job_id=seeded.job.id, cron_expr="0 2 * * *"),
        seeded.user.id,
    )
    page = AutomationService.list_schedules(db, keyword="night")
    assert page.total == 1
    assert page.items[0]["job_name"] == seeded.job.name

    AutomationService.delete_schedule(db, created["id"], seeded.user.id)
    assert AutomationService.list_schedules(db).total == 0
