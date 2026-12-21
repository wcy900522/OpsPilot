"""Unit tests for Release service."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import update

from app.models.application import Application
from app.models.environment import Environment
from app.models.release_process import ReleaseProcess
from app.models.release_history import ReleaseHistory
from app.models.user import User
from app.services.release_service import ReleaseService, duration_seconds_between
from app.core.exceptions import AppException
from app.api.cicd_and_release import _release_approval_flow, update_release
from app.schemas.cicd import ReleaseUpdate
from starlette.requests import Request


@pytest.fixture
def release_context(db):
    """Persist the foreign-key graph required by a release process."""
    user = User(username="release-operator", password_hash="hashed", role="admin")
    db.add(user)
    db.flush()
    application = Application(
        name="release-test-app", code="release-test-app", owner_id=user.id, status="active"
    )
    db.add(application)
    db.flush()
    primary_environment = Environment(
        application_id=application.id, name="primary", env_type="test", status="active"
    )
    secondary_environment = Environment(
        application_id=application.id, name="secondary", env_type="test", status="active"
    )
    db.add_all((primary_environment, secondary_environment))
    db.commit()
    return user, application, primary_environment, secondary_environment


def create_release(db, release_context, *, environment=None, **kwargs):
    user, application, default_environment, _ = release_context
    return ReleaseService.create_release(
        db=db,
        application_id=application.id,
        environment_id=(environment or default_environment).id,
        created_by=user.id,
        **kwargs,
    )


def test_release_duration_normalizes_naive_and_aware_utc_datetimes():
    started_at = datetime(2026, 9, 17, 8, 0, 0)
    completed_at = datetime(2026, 9, 17, 8, 0, 7, tzinfo=timezone.utc)

    assert duration_seconds_between(started_at, completed_at) == 7
    assert duration_seconds_between(completed_at, started_at) == 0


class TestReleaseService:
    """Test cases for Release service."""

    def test_create_release(self, db, release_context):
        """Test creating a release."""
        release = create_release(db, release_context, release_type="normal")
        assert release.id is not None
        assert release.status == "pending"
        assert release.approval_status == "pending"

    def test_get_release(self, db, release_context):
        """Test getting release by ID."""
        release = create_release(db, release_context)
        retrieved = ReleaseService.get_release(db, release.id)
        assert retrieved is not None
        assert retrieved.id == release.id

    def test_list_releases(self, db, release_context):
        """Test listing releases."""
        _, _, _, secondary_environment = release_context
        create_release(db, release_context)
        create_release(db, release_context, environment=secondary_environment)

        releases, total = ReleaseService.list_releases(db)
        assert len(releases) == 2
        assert total == 2

    def test_approve_release(self, db, release_context):
        """Test approving a release."""
        user, *_ = release_context
        release = create_release(db, release_context)
        updated = ReleaseService.approve_release(
            db=db,
            release_id=release.id,
            approved_by=user.id,
        )
        assert updated.approval_status == "approved"
        assert updated.approved_by == user.id

    def test_sequential_approval_is_frozen_and_cannot_skip_or_reuse_approver(self, db, release_context):
        first, *_ = release_context
        second = User(username="second-release-approver", password_hash="hash", role="admin", is_active=True)
        db.add(second)
        db.commit()
        strategy = ReleaseService.create_strategy(
            db, "two-person-policy", "rolling",
            config={"approval_steps": [{"name": "Security", "role": "admin"}, {"name": "Operations", "role": "admin"}]},
        )
        release = create_release(
            db, release_context, strategy_id=strategy.id, pipeline_id=1,
            config={"approval_steps": [{"name": "untrusted override"}]},
        )
        assert [step["name"] for step in release.approval_policy_snapshot] == ["Security", "Operations"]
        with pytest.raises(AppException) as pending_error:
            ReleaseService.execute_release(db, release.id, first.id)
        assert pending_error.value.status_code == 409

        after_first = ReleaseService.approve_release(db, release.id, first.id)
        assert (after_first.approval_status, after_first.approval_step_index) == ("pending", 1)
        assert after_first.approval_decisions[0]["approver_id"] == first.id
        flow = _release_approval_flow(db, after_first)
        assert [step.status for step in flow.steps] == ["approved", "pending"]
        assert flow.next_step_name == "Operations"

        # Editing the strategy now cannot rewrite the release's policy.
        strategy.config = {"approval_steps": []}
        db.commit()
        assert len(ReleaseService.approval_steps(db, after_first)) == 2
        with pytest.raises(AppException) as content_error:
            update_release(
                release.id, ReleaseUpdate(release_notes="change after approval"),
                Request({"type": "http", "method": "PATCH", "path": "/api/releases/1", "headers": []}),
                db, first,
            )
        assert content_error.value.status_code == 409
        with pytest.raises(AppException) as duplicate_approver:
            ReleaseService.approve_release(db, release.id, first.id)
        assert duplicate_approver.value.status_code == 403
        with pytest.raises(AppException) as early_execute:
            ReleaseService.execute_release(db, release.id, first.id)
        assert early_execute.value.status_code == 409

        completed = ReleaseService.approve_release(db, release.id, second.id)
        assert (completed.approval_status, completed.approval_step_index, completed.approved_by) == ("approved", 2, second.id)
        assert [step.status for step in _release_approval_flow(db, completed).steps] == ["approved", "approved"]
        assert db.query(ReleaseHistory).filter(
            ReleaseHistory.release_process_id == release.id,
            ReleaseHistory.action.in_(["approve_step", "approve"]),
        ).count() == 2
        assert ReleaseService.execute_release(db, release.id, second.id).status == "executing"

    def test_legacy_strategy_release_without_creation_snapshot_fails_closed(self, db, release_context):
        user, *_ = release_context
        strategy = ReleaseService.create_strategy(
            db, "legacy-policy", "rolling", config={"approval_steps": [{"name": "review", "role": "admin"}]},
        )
        release = create_release(db, release_context, strategy_id=strategy.id, pipeline_id=1)
        release.approval_policy_snapshot = None
        db.commit()
        with pytest.raises(AppException) as error:
            ReleaseService.approve_release(db, release.id, user.id)
        assert error.value.status_code == 409
        release.approval_status = "approved"
        db.commit()
        with pytest.raises(AppException) as execute_error:
            ReleaseService.execute_release(db, release.id, user.id)
        assert execute_error.value.status_code == 409

    def test_rejection_must_match_current_step_and_closes_release(self, db, release_context):
        first, *_ = release_context
        second = User(username="release-reject-operator", password_hash="hash", role="operator", is_active=True)
        db.add(second)
        db.commit()
        strategy = ReleaseService.create_strategy(
            db, "reject-policy", "rolling",
            config={"approval_steps": [{"name": "Admin gate", "role": "admin"}, {"name": "Operator gate", "role": "operator"}]},
        )
        release = create_release(db, release_context, strategy_id=strategy.id, pipeline_id=1)
        ReleaseService.approve_release(db, release.id, first.id)

        with pytest.raises(AppException) as wrong_actor:
            ReleaseService.reject_release(db, release.id, rejected_by=first.id)
        assert wrong_actor.value.status_code == 403
        rejected = ReleaseService.reject_release(db, release.id, rejected_by=second.id, reason="Unsafe deployment")
        assert (rejected.approval_status, rejected.status, rejected.approval_step_index) == ("rejected", "cancelled", 1)
        assert [step.status for step in _release_approval_flow(db, rejected).steps] == ["approved", "rejected"]
        with pytest.raises(AppException):
            ReleaseService.execute_release(db, release.id, second.id)

    def test_malformed_strategy_gates_fail_closed_instead_of_disappearing(self, db, release_context):
        strategy = ReleaseService.create_strategy(
            db, "malformed-policy", "rolling", config={"approval_steps": "not-a-list"},
        )
        with pytest.raises(AppException) as error:
            create_release(db, release_context, strategy_id=strategy.id, pipeline_id=1)
        assert error.value.status_code == 422

    def test_release_patch_uses_atomic_pending_step_predicate(self, db, release_context, monkeypatch):
        user, *_ = release_context
        release = create_release(db, release_context)
        original_dump = ReleaseUpdate.model_dump

        def simulate_approval_race(body, *args, **kwargs):
            # Happens after the route's first read/check but before its UPDATE.
            db.execute(update(ReleaseProcess).where(ReleaseProcess.id == release.id).values(approval_step_index=1))
            return original_dump(body, *args, **kwargs)

        monkeypatch.setattr(ReleaseUpdate, "model_dump", simulate_approval_race)
        with pytest.raises(AppException) as error:
            update_release(
                release.id, ReleaseUpdate(release_notes="late content edit"),
                Request({"type": "http", "method": "PATCH", "path": "/api/releases/1", "headers": []}),
                db, user,
            )
        assert error.value.status_code == 409

    def test_reject_release(self, db, release_context):
        """Test rejecting a release."""
        release = create_release(db, release_context)
        updated = ReleaseService.reject_release(
            db=db,
            release_id=release.id,
            reason="Test rejection",
        )
        assert updated.approval_status == "rejected"

    def test_start_release(self, db, release_context):
        """Test starting a release."""
        release = create_release(db, release_context, pipeline_id=1, approval_status="approved")
        updated = ReleaseService.start_release(db, release.id)
        assert updated.status == "executing"
        with pytest.raises(AppException):
            ReleaseService.start_release(db, release.id)

    def test_complete_release(self, db, release_context):
        """Test completing a release."""
        release = create_release(db, release_context, pipeline_id=1, approval_status="approved")
        ReleaseService.start_release(db, release.id)
        updated = ReleaseService.complete_release(db, release.id)
        assert updated.status == "success"

    def test_cancel_release(self, db, release_context):
        """Test canceling a release."""
        release = create_release(db, release_context)
        updated = ReleaseService.cancel_release(db, release.id)
        assert updated.status == "cancelled"

    def test_rollback_release(self, db, release_context):
        """Test rollback a release."""
        user, *_ = release_context
        release = create_release(db, release_context, pipeline_id=1, approval_status="approved")
        ReleaseService.start_release(db, release.id)
        ReleaseService.complete_release(db, release.id)

        rolled_back = ReleaseService.rollback_release(
            db=db,
            release_id=release.id,
            rolled_back_by=user.id,
        )
        assert rolled_back.status == "rolled_back"
