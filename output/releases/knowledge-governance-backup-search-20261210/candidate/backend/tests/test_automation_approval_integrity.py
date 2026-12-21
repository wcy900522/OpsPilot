"""Approval must authorize exactly the submitted execution, at execution time."""
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import threading
import time
import uuid

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, PermissionDeniedError
from app.models.automation import AutomationExecution, AutomationJob, AutomationLog, AutomationSchedule, AutomationScript
from app.models.cloud_account import CloudAccount
from app.models.user import User
from app.models.operations import OpsCommandLog
from app.models.role import Role
from app.schemas.automation import ExecuteRequest, TargetScope
from app.services.automation_service import AutomationService, utcnow
from test_automation_authorization import _account, _grant, _host, _script, _user


def pending(db, *, tags=False):
    requester = _user(db, "requester")
    approver = _user(db, "approver", "admin")
    host = _host(db, _account(db), "host", tags={"env": "prod"})
    _grant(db, requester, host)
    script = _script(db, "high", owner=requester)
    scope = TargetScope(tags={"env": "prod"}) if tags else TargetScope(resource_ids=[host.id])
    row = AutomationService.execute(db, ExecuteRequest(script_id=script.id, target_scope=scope, timeout_seconds=1234), requester.id)
    return requester, approver, host, script, row


@pytest.mark.parametrize("change", ["content", "version", "risk_level", "status", "private_ip", "parameters", "strategy"])
def test_changed_plan_never_executes(db, monkeypatch, change):
    _, approver, host, script, row = pending(db)
    if change in {"content", "version", "risk_level", "status"}:
        setattr(script, change, {"content": "reboot", "version": "new", "risk_level": "critical", "status": "disabled"}[change])
    elif change == "private_ip":
        host.private_ip = "10.2.2.2"
    elif change == "parameters":
        row.parameters = {"changed": True}
    else:
        row.strategy = "serial"
    db.commit()
    calls = []
    monkeypatch.setattr(AutomationService, "_execute_shell_over_ssh", lambda *args: calls.append(args))
    with pytest.raises(AppException) as error:
        AutomationService.approve(db, row.id, True, approver.id)
    assert error.value.status_code == 409
    assert calls == []
    assert row.approval_status == "pending"


def test_new_matching_tag_target_requires_fresh_approval(db, monkeypatch):
    requester, approver, host, _, row = pending(db, tags=True)
    new_host = _host(db, host.account, "new-host", tags={"env": "prod"})
    _grant(db, requester, new_host)
    monkeypatch.setattr(AutomationService, "_execute_shell_over_ssh", lambda *args: pytest.fail("executed changed target set"))
    with pytest.raises(AppException) as error:
        AutomationService.approve(db, row.id, True, approver.id)
    assert error.value.status_code == 409


def test_legacy_pending_request_without_snapshot_is_rejected(db):
    _, approver, _, _, row = pending(db)
    snapshot = db.scalar(select(AutomationLog).where(AutomationLog.execution_id == row.id, AutomationLog.stream == "approval_guard"))
    db.delete(snapshot)
    db.commit()
    with pytest.raises(AppException) as error:
        AutomationService.approve(db, row.id, True, approver.id)
    assert error.value.status_code == 409


def test_coarse_execution_permission_is_rechecked(db):
    requester, approver, _, _, row = pending(db)
    role = db.scalar(select(Role).where(Role.code == requester.role))
    role.permissions = []
    db.commit()
    with pytest.raises(PermissionDeniedError):
        AutomationService.approve(db, row.id, True, approver.id)


def test_approved_execution_uses_frozen_timeout(db, monkeypatch):
    requester, approver, host, _, row = pending(db)
    calls = []
    def execute(db, execution, script, targets, timeout, user_id):
        calls.append((timeout, user_id, [target.id for target in targets]))
        execution.status = "success"
        execution.exit_code = 0
    monkeypatch.setattr(AutomationService, "_execute_shell_over_ssh", execute)
    AutomationService.approve(db, row.id, True, approver.id)
    assert calls == [(1234, requester.id, [host.id])]
    with pytest.raises(AppException):
        AutomationService.approve(db, row.id, True, approver.id)
    assert len(calls) == 1


def test_ownerless_schedule_never_uses_an_admin(db, monkeypatch):
    admin = _user(db, "admin", "admin")
    host = _host(db, _account(db), "host")
    script = _script(db, owner=admin)
    job = AutomationJob(name="job", script_id=script.id, target_scope={"resource_ids": [host.id]}, status="active", created_by=admin.id, updated_by=admin.id)
    db.add(job)
    db.flush()
    schedule = AutomationSchedule(name="legacy", job_id=job.id, cron_expr="* * * * *", enabled=True, next_run_at=utcnow() - timedelta(minutes=1), created_by=None)
    db.add(schedule)
    db.commit()
    monkeypatch.setattr(AutomationService, "execute", lambda *args, **kwargs: pytest.fail("admin fallback executed"))
    assert AutomationService.process_due_schedules(db) == {"due": 1, "executed": 0, "failed": 1}
    db.refresh(schedule)
    assert schedule.enabled is False
    assert schedule.next_run_at is None
    # The invalid legacy schedule is quarantined instead of being redispatched
    # and generating the same failure on every scheduler tick.
    assert AutomationService.process_due_schedules(db) == {"due": 0, "executed": 0, "failed": 0}


def test_due_schedules_are_claimed_before_dispatch(engine, is_postgres, monkeypatch):
    if not is_postgres:
        pytest.skip("requires PostgreSQL row locks")

    suffix = uuid.uuid4().hex[:8]
    with Session(engine) as db:
        owner = _user(db, f"schedule-owner-{suffix}", "admin")
        script = _script(db, owner=owner)
        jobs = [
            AutomationJob(
                name=f"job-{suffix}-{index}",
                script_id=script.id,
                target_scope={"resource_ids": [1]},
                status="active",
                created_by=owner.id,
                updated_by=owner.id,
            )
            for index in range(2)
        ]
        db.add_all(jobs)
        db.flush()
        schedules = [
            AutomationSchedule(
                name=f"schedule-{suffix}-{index}",
                job_id=job.id,
                cron_expr="* * * * *",
                enabled=True,
                next_run_at=utcnow() - timedelta(minutes=1),
                created_by=owner.id,
            )
            for index, job in enumerate(jobs)
        ]
        db.add_all(schedules)
        db.commit()
        job_ids = [job.id for job in jobs]
        schedule_ids = [schedule.id for schedule in schedules]
        script_id, owner_id = script.id, owner.id

    first_dispatch = threading.Event()
    calls = []

    def fake_execute(_db, request, user_id, *, trigger_type="manual"):
        calls.append((request.job_id, user_id, trigger_type))
        first_dispatch.set()
        time.sleep(0.2)

    monkeypatch.setattr(AutomationService, "execute", staticmethod(fake_execute))

    def run_once():
        with Session(engine) as db:
            return AutomationService.process_due_schedules(db)

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(run_once)
            assert first_dispatch.wait(timeout=5)
            second_result = run_once()
            first_result = first.result(timeout=5)

        assert first_result == {"due": 2, "executed": 2, "failed": 0}
        assert second_result == {"due": 0, "executed": 0, "failed": 0}
        assert sorted(calls) == sorted((job_id, owner_id, "schedule") for job_id in job_ids)
    finally:
        with Session(engine) as db:
            db.execute(delete(AutomationSchedule).where(AutomationSchedule.id.in_(schedule_ids)))
            db.execute(delete(AutomationJob).where(AutomationJob.id.in_(job_ids)))
            db.execute(delete(AutomationScript).where(AutomationScript.id == script_id))
            db.execute(delete(User).where(User.id == owner_id))
            db.commit()


def test_execution_failure_still_has_both_audit_records(db):
    _, approver, host, _, row = pending(db)
    AutomationService.approve(db, row.id, True, approver.id)
    assert row.status == "failed"
    assert db.scalar(select(AutomationLog.id).where(AutomationLog.execution_id == row.id, AutomationLog.target_id == host.id))
    audit = db.scalar(select(OpsCommandLog).where(OpsCommandLog.resource_id == host.id))
    assert audit.exit_code == 127
    assert audit.risk_level == "danger"


@pytest.mark.parametrize("host", ["127.0.0.2", "0.0.0.0", "::", "::ffff:127.0.0.1", "LOCALHOST."])
def test_noncanonical_local_addresses_are_blocked(host):
    assert AutomationService._is_local_target([host])


def test_concurrent_approvals_execute_exactly_once(engine, is_postgres, monkeypatch):
    if not is_postgres:
        pytest.skip("requires PostgreSQL row locks")
    suffix = uuid.uuid4().hex[:8]
    with Session(engine) as db:
        requester = _user(db, f"requester-{suffix}", "admin")
        approver = _user(db, f"approver-{suffix}", "admin")
        account = _account(db)
        host = _host(db, account, "race-host")
        script = _script(db, "high", owner=requester)
        execution = AutomationService.execute(db, ExecuteRequest(script_id=script.id, target_scope=TargetScope(resource_ids=[host.id])), requester.id)
        ids = (execution.id, script.id, account.id, requester.id, approver.id)
    calls = []
    def executor(db, row, script, targets, timeout, user_id):
        calls.append(row.id)
        time.sleep(0.15)
        row.status = "success"
        row.exit_code = 0
    monkeypatch.setattr(AutomationService, "_execute_shell_over_ssh", executor)
    def approve(_):
        with Session(engine) as db:
            try:
                AutomationService.approve(db, ids[0], True, ids[4])
                return 200
            except AppException as error:
                db.rollback()
                return error.status_code
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(approve, range(2))) == [200, 400]
        assert calls == [ids[0]]
    finally:
        with Session(engine) as db:
            db.execute(delete(AutomationExecution).where(AutomationExecution.id == ids[0]))
            db.execute(delete(AutomationScript).where(AutomationScript.id == ids[1]))
            db.execute(delete(CloudAccount).where(CloudAccount.id == ids[2]))
            db.execute(delete(User).where(User.id.in_(ids[3:])))
            db.commit()
