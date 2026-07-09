"""Unit tests for the production CI/CD service layer."""
import hashlib
import hmac
from datetime import datetime, timezone

import pytest
from starlette.requests import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.cicd_and_release import _mark_release_failed, _verify_webhook_signature
from app.core.crypto import decrypt
from app.core.exceptions import AppException
from app.database.base import Base
from app.models.application import Application
from app.models.environment import Environment
from app.models.pipeline_build import PipelineBuild
from app.models.release_history import ReleaseHistory
from app.models.release_process import ReleaseProcess
from app.models.user import User
from app.providers.ci.base import Build
from app.services.release_service import ReleaseService
from app.services.ci_service import CIService


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


@pytest.fixture
def user(db):
    item = User(username="ops", password_hash="hashed", is_active=True)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@pytest.fixture
def app_env(db, user):
    app = Application(name="orders", code="orders", owner_id=user.id, status="active")
    db.add(app)
    db.commit()
    db.refresh(app)
    env = Environment(application_id=app.id, name="prod", env_type="prod", status="active")
    db.add(env)
    db.commit()
    db.refresh(env)
    return app, env


@pytest.fixture
def platform(db):
    return CIService.create_platform(
        db=db,
        name="GitLab",
        platform_type="gitlab_ci",
        base_url="https://gitlab.example.com",
        api_token="token",
    )


@pytest.fixture
def pipeline(db, platform, app_env):
    app, env = app_env
    return CIService.create_pipeline(
        db=db,
        ci_platform_id=platform.id,
        application_id=app.id,
        environment_id=env.id,
        name="orders-prod",
        project_key="group/orders",
        pipeline_key=".gitlab-ci.yml",
        default_branch="main",
    )


class TestCIService:
    @staticmethod
    def _request(headers: dict[str, str]) -> Request:
        return Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/",
                "headers": [(key.lower().encode("latin-1"), value.encode("latin-1")) for key, value in headers.items()],
            }
        )

    def test_platform_credentials_are_encrypted_at_rest(self, db):
        platform = CIService.create_platform(
            db=db,
            name="Secure GitLab",
            platform_type="gitlab_ci",
            base_url="https://gitlab.example.com",
            api_token="plain-token",
            webhook_secret="plain-secret",
        )

        assert platform.api_token.startswith("enc:v1:")
        assert platform.webhook_secret.startswith("enc:v1:")
        assert decrypt(platform.api_token) == "plain-token"
        assert decrypt(platform.webhook_secret) == "plain-secret"

        updated = CIService.update_platform(db, platform.id, api_token="new-token", webhook_secret="new-secret")
        assert updated.api_token.startswith("enc:v1:")
        assert updated.webhook_secret.startswith("enc:v1:")
        assert decrypt(updated.api_token) == "new-token"
        assert decrypt(updated.webhook_secret) == "new-secret"

    def test_webhook_signature_validation_accepts_secret_and_hmac(self, db):
        platform = CIService.create_platform(
            db=db,
            name="Webhook GitLab",
            platform_type="gitlab_ci",
            base_url="https://gitlab.example.com",
            api_token="token",
            webhook_secret="hook-secret",
        )
        raw_body = b'{"project_key":"group/app","pipeline_key":"deploy","build_number":"1","status":"success"}'

        _verify_webhook_signature(platform, self._request({"X-Webhook-Secret": "hook-secret"}), raw_body)

        signature = "sha256=" + hmac.new(b"hook-secret", raw_body, hashlib.sha256).hexdigest()
        _verify_webhook_signature(platform, self._request({"X-Hub-Signature-256": signature}), raw_body)

        with pytest.raises(AppException) as exc:
            _verify_webhook_signature(platform, self._request({"X-Webhook-Secret": "wrong"}), raw_body)
        assert exc.value.status_code == 403

    def test_webhook_signature_validation_rejects_missing_secret(self, db):
        platform = CIService.create_platform(
            db=db,
            name="Unsigned Webhook GitLab",
            platform_type="gitlab_ci",
            base_url="https://gitlab.example.com",
            api_token="token",
        )
        raw_body = b'{"project_key":"group/app","pipeline_key":"deploy","build_number":"1","status":"success"}'

        with pytest.raises(AppException) as exc:
            _verify_webhook_signature(platform, self._request({}), raw_body)
        assert exc.value.status_code == 403

    def test_release_execute_failure_is_persisted(self, db, user):
        release = ReleaseService.create_release(
            db=db,
            application_id=1,
            environment_id=1,
            created_by=user.id,
            status="executing",
            approval_status="approved",
            started_at=utcnow(),
        )

        _mark_release_failed(db, release, user.id, "provider trigger failed")
        db.refresh(release)

        assert release.status == "failed"
        assert release.completed_at is not None
        assert release.duration_seconds is not None
        history = db.query(ReleaseHistory).filter(ReleaseHistory.release_process_id == release.id).order_by(ReleaseHistory.id.desc()).first()
        assert history.action == "execute.failed"
        assert history.message == "provider trigger failed"

    def test_create_platform_and_reject_duplicate_name(self, db):
        platform = CIService.create_platform(
            db=db,
            name="Jenkins Master",
            platform_type="jenkins",
            base_url="https://jenkins.example.com",
            api_token="token",
        )
        assert platform.id is not None
        assert platform.status == "unknown"

        with pytest.raises(AppException):
            CIService.create_platform(
                db=db,
                name="Jenkins Master",
                platform_type="jenkins",
                base_url="https://jenkins-2.example.com",
                api_token="token",
            )

    def test_create_pipeline_validates_application_environment_scope(self, db, platform, user):
        app = Application(name="billing", code="billing", owner_id=user.id, status="active")
        db.add(app)
        db.commit()
        db.refresh(app)

        other_app = Application(name="crm", code="crm", owner_id=user.id, status="active")
        db.add(other_app)
        db.commit()
        db.refresh(other_app)
        other_env = Environment(application_id=other_app.id, name="prod", env_type="prod")
        db.add(other_env)
        db.commit()
        db.refresh(other_env)

        with pytest.raises(AppException):
            CIService.create_pipeline(
                db=db,
                ci_platform_id=platform.id,
                application_id=app.id,
                environment_id=other_env.id,
                name="bad-binding",
                project_key="group/billing",
                pipeline_key="deploy.yml",
            )

    def test_create_list_update_delete_pipeline(self, db, platform, app_env):
        app, env = app_env
        pipeline = CIService.create_pipeline(
            db=db,
            ci_platform_id=platform.id,
            application_id=app.id,
            environment_id=env.id,
            name="orders-dev",
            project_key="group/orders",
            pipeline_key="dev.yml",
        )
        page = CIService.list_pipelines_page(db, application_id=app.id)
        assert page.total == 1
        assert page.items[0].name == "orders-dev"

        updated = CIService.update_pipeline(db, pipeline.id, status="disabled", default_branch="release")
        assert updated.status == "disabled"
        assert updated.default_branch == "release"

        CIService.delete_pipeline(db, pipeline.id)
        assert CIService.get_pipeline(db, pipeline.id) is None

    def test_record_build_is_idempotent_and_updates_pipeline(self, db, pipeline):
        build = CIService.record_build(
            db=db,
            pipeline_id=pipeline.id,
            build_number="1001",
            status="running",
            branch="main",
            started_at=utcnow(),
        )
        same_build = CIService.record_build(
            db=db,
            pipeline_id=pipeline.id,
            build_number="1001",
            status="success",
            completed_at=utcnow(),
            duration_seconds=60,
        )
        assert same_build.id == build.id
        assert same_build.status == "success"
        assert db.query(PipelineBuild).count() == 1
        db.refresh(pipeline)
        assert pipeline.last_build_number == "1001"
        assert pipeline.last_build_status == "success"

    def test_record_provider_build_and_sync_release(self, db, user, pipeline):
        provider_build = Build(
            number="2001",
            status="success",
            branch="main",
            commit_sha="abcdef1234567890",
            commit_message="release orders",
            triggered_by="developer",
            started_at=utcnow().isoformat(),
            completed_at=utcnow().isoformat(),
            duration_seconds=90,
            url="https://ci.example.com/build/2001",
        )
        build = CIService.record_provider_build(db, pipeline_id=pipeline.id, provider_build=provider_build)
        release = CIService.sync_release_for_build(db, build=build, operator_id=user.id)

        assert release is not None
        assert release.pipeline_id == pipeline.id
        assert release.build_number == "2001"
        assert release.status == "success"
        assert release.approval_status == "approved"
        assert release.version == "abcdef123456"

    def test_sync_release_updates_existing_release(self, db, user, pipeline):
        build = CIService.record_build(
            db=db,
            pipeline_id=pipeline.id,
            build_number="3001",
            status="running",
            branch="main",
        )
        release = CIService.sync_release_for_build(db, build=build, operator_id=user.id)
        assert release.status == "executing"

        completed = CIService.record_build(
            db=db,
            pipeline_id=pipeline.id,
            build_number="3001",
            status="failure",
            completed_at=utcnow(),
        )
        updated = CIService.sync_release_for_build(db, build=completed, operator_id=user.id)
        assert updated.id == release.id
        assert updated.status == "failed"
        assert db.query(ReleaseProcess).count() == 1

    def test_release_statistics_uses_real_release_rows(self, db, user, pipeline):
        build = CIService.record_build(
            db=db,
            pipeline_id=pipeline.id,
            build_number="4001",
            status="success",
            branch="main",
            completed_at=utcnow(),
            duration_seconds=30,
        )
        CIService.sync_release_for_build(db, build=build, operator_id=user.id)

        stats = CIService.release_statistics(db, days=7)
        assert stats.summary.total_releases == 1
        assert stats.summary.success_count == 1
        assert stats.summary.success_rate == 100
        assert stats.top_applications[0].name == "orders"
