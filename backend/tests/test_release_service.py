"""Unit tests for Release service."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.release_process import ReleaseProcess
from app.services.release_service import ReleaseService
from app.core.exceptions import AppException
from app.database.base import Base


@pytest.fixture
def db():
    """Create a test database."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


class TestReleaseService:
    """Test cases for Release service."""

    def test_create_release(self, db):
        """Test creating a release."""
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
            release_type="normal",
        )
        assert release.id is not None
        assert release.status == "pending"
        assert release.approval_status == "pending"

    def test_get_release(self, db):
        """Test getting release by ID."""
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
        )
        retrieved = ReleaseService.get_release(db, release.id)
        assert retrieved is not None
        assert retrieved.id == release.id

    def test_list_releases(self, db):
        """Test listing releases."""
        ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
        )
        ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=2,
            created_by=1,
        )

        releases, total = ReleaseService.list_releases(db)
        assert len(releases) == 2
        assert total == 2

    def test_approve_release(self, db):
        """Test approving a release."""
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
        )
        updated = ReleaseService.approve_release(
            db=db,
            release_id=release.id,
            approved_by=1,
        )
        assert updated.approval_status == "approved"
        assert updated.approved_by == 1

    def test_reject_release(self, db):
        """Test rejecting a release."""
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
        )
        updated = ReleaseService.reject_release(
            db=db,
            release_id=release.id,
            reason="Test rejection",
        )
        assert updated.approval_status == "rejected"

    def test_start_release(self, db):
        """Test starting a release."""
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
        )
        updated = ReleaseService.start_release(db, release.id)
        assert updated.status == "executing"

    def test_complete_release(self, db):
        """Test completing a release."""
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
        )
        ReleaseService.start_release(db, release.id)
        updated = ReleaseService.complete_release(db, release.id)
        assert updated.status == "success"

    def test_cancel_release(self, db):
        """Test canceling a release."""
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
        )
        updated = ReleaseService.cancel_release(db, release.id)
        assert updated.status == "cancelled"

    def test_rollback_release(self, db):
        """Test rollback a release."""
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=1,
        )
        ReleaseService.start_release(db, release.id)
        ReleaseService.complete_release(db, release.id)

        rolled_back = ReleaseService.rollback_release(
            db=db,
            release_id=release.id,
            rolled_back_by=1,
        )
        assert rolled_back.status == "rolled_back"
