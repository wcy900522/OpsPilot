"""Unit tests for the production CI/CD service layer."""
import asyncio
import hashlib
import hmac
from datetime import datetime, timezone

import pytest
from starlette.requests import Request

from app.api import cicd_and_release
from app.api.cicd_and_release import _mark_release_failed, _verify_webhook_signature
from app.core.crypto import decrypt
from app.core.exceptions import AppException
from app.middleware.operation_log import OperationLogMiddleware
from app.models.application import Application
from app.models.environment import Environment
from app.models.pipeline_build import PipelineBuild
from app.models.release_history import ReleaseHistory
from app.models.release_process import ReleaseProcess
from app.models.user import User
from app.providers.ci.base import Build
from app.schemas.cicd import (
    CIPlatformCreate,
    CIPlatformUpdate,
    PipelineCreate,
    PipelineUpdate,
    ReleaseCreate,
    ReleaseReject,
    ReleaseUpdate,
    RollbackCreate,
)
from app.services.release_service import ReleaseService
from app.services.ci_service import CIService


@pytest.fixture(autouse=True)
def allow_fixture_ci_urls(monkeypatch):
    """Existing service tests use documentation-only .example hostnames."""
    monkeypatch.setattr("app.services.ci_service.guard_external_url", lambda _url: None)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def audit_request(path: str, method: str = "POST") -> Request:
    return Request({"type": "http", "method": method, "path": path, "query_string": b"", "headers": []})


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


def test_ci_platform_urls_are_validated_on_create_and_update(db, monkeypatch):
    checked = []
    monkeypatch.setattr("app.services.ci_service.guard_external_url", checked.append)
    platform = CIService.create_platform(
        db=db,
        name="validated-ci",
        platform_type="gitlab_ci",
        base_url="https://ci.example.test",
        api_token="token",
    )
    CIService.update_platform(db, platform.id, base_url="https://ci-next.example.test")
    assert checked == ["https://ci.example.test", "https://ci-next.example.test"]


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


def test_ci_read_paths_apply_application_scope_before_pagination_and_statistics(db, user, platform, app_env):
    """A viewer must not enumerate or retrieve another owner's CI/CD records."""
    allowed_app, allowed_env = app_env
    other_owner = User(username="other-ci-owner", password_hash="hashed", is_active=True)
    db.add(other_owner)
    db.commit()
    denied_app = Application(name="billing", code="billing", owner_id=other_owner.id, status="active")
    db.add(denied_app)
    db.commit()
    denied_env = Environment(application_id=denied_app.id, name="prod", env_type="prod", status="active")
    db.add(denied_env)
    db.commit()

    allowed_pipeline = CIService.create_pipeline(
        db=db, ci_platform_id=platform.id, application_id=allowed_app.id,
        environment_id=allowed_env.id, name="orders", project_key="orders",
        pipeline_key="orders.yml",
    )
    denied_pipeline = CIService.create_pipeline(
        db=db, ci_platform_id=platform.id, application_id=denied_app.id,
        environment_id=denied_env.id, name="billing", project_key="billing",
        pipeline_key="billing.yml",
    )
    allowed_release = ReleaseService.create_release(
        db=db, application_id=allowed_app.id, environment_id=allowed_env.id,
        pipeline_id=allowed_pipeline.id, created_by=user.id, status="success",
    )
    denied_release = ReleaseService.create_release(
        db=db, application_id=denied_app.id, environment_id=denied_env.id,
        pipeline_id=denied_pipeline.id, created_by=other_owner.id, status="failed",
    )

    pipelines = cicd_and_release.list_pipelines(
        db=db, current_user=user, application_id=None, environment_id=None,
        ci_platform_id=None, status=None, keyword=None, page=1, page_size=20,
        skip=None, limit=None,
    )
    releases = cicd_and_release.list_releases(
        db=db, current_user=user, application_id=None, environment_id=None,
        pipeline_id=None, status=None, approval_status=None, keyword=None,
        page=1, page_size=20, skip=None, limit=None,
    )
    statistics = cicd_and_release.release_statistics(days=7, db=db, current_user=user)

    assert [item.id for item in pipelines.data.items] == [allowed_pipeline.id]
    assert pipelines.data.total == 1
    assert [item.id for item in releases.data.items] == [allowed_release.id]
    assert releases.data.total == 1
    assert statistics.data.summary.total_releases == 1
    assert [item.id for item in statistics.data.top_applications] == [allowed_app.id]

    with pytest.raises(AppException):
        cicd_and_release.get_pipeline(denied_pipeline.id, db=db, current_user=user)
    with pytest.raises(AppException):
        cicd_and_release.get_release(denied_release.id, db=db, current_user=user)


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

    def test_release_execute_failure_is_persisted(self, db, user, app_env):
        application, environment = app_env
        release = ReleaseService.create_release(
            db=db,
            application_id=application.id,
            environment_id=environment.id,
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

    def test_ci_platform_routes_audit_only_safe_committed_metadata(self, db, user):
        request = audit_request("/api/ci-platforms")
        created = cicd_and_release.create_platform(
            CIPlatformCreate(
                name="Audit GitLab",
                platform_type="gitlab_ci",
                base_url="https://audit-ci.example.test",
                api_token="api-token-must-not-be-audited",
                webhook_secret="webhook-must-not-be-audited",
                remark="private operator note",
            ),
            request=request,
            db=db,
            current_user=user,
        )
        platform_id = created.data.id
        cicd_and_release.update_platform(
            platform_id,
            CIPlatformUpdate(status="inactive"),
            request=request,
            db=db,
            current_user=user,
        )
        cicd_and_release.delete_platform(
            platform_id,
            request=request,
            db=db,
            current_user=user,
        )

        changes = request.scope["state"]["audit_changes"]
        assert [change["entity"] for change in changes] == ["ci_platform", "ci_platform", "ci_platform"]
        assert changes[0]["after"] == {
            "id": platform_id,
            "name": "Audit GitLab",
            "platform_type": "gitlab_ci",
            "status": "unknown",
            "base_url_configured": True,
            "api_token_configured": True,
            "webhook_secret_configured": True,
            "remark_configured": True,
        }
        assert changes[1]["after"]["status"] == "inactive"
        assert changes[2]["after"] == {"deleted": True}
        assert "audit-ci.example.test" not in str(changes)
        assert "api-token-must-not-be-audited" not in str(changes)
        assert "webhook-must-not-be-audited" not in str(changes)
        assert "private operator note" not in str(changes)

    def test_pipeline_routes_audit_only_safe_committed_metadata(self, db, user, platform, app_env):
        application, environment = app_env
        request = audit_request("/api/pipelines")
        created = cicd_and_release.create_pipeline(
            PipelineCreate(
                ci_platform_id=platform.id,
                application_id=application.id,
                environment_id=environment.id,
                name="Audit deployment",
                project_key="private/group",
                pipeline_key="deploy-private.yml",
                default_branch="restricted-release",
            ),
            request=request,
            db=db,
            current_user=user,
        )
        pipeline_id = created.data.id
        cicd_and_release.update_pipeline(
            pipeline_id,
            PipelineUpdate(status="disabled"),
            request=request,
            db=db,
            current_user=user,
        )
        cicd_and_release.delete_pipeline(
            pipeline_id,
            request=request,
            db=db,
            current_user=user,
        )

        changes = request.scope["state"]["audit_changes"]
        assert [change["entity"] for change in changes] == ["ci_pipeline", "ci_pipeline", "ci_pipeline"]
        assert changes[0]["after"] == {
            "id": pipeline_id,
            "ci_platform_id": platform.id,
            "application_id": application.id,
            "environment_id": environment.id,
            "name": "Audit deployment",
            "status": "active",
            "project_configured": True,
            "pipeline_configured": True,
            "default_branch_configured": True,
        }
        assert changes[1]["after"]["status"] == "disabled"
        assert changes[2]["after"] == {"deleted": True}
        assert "private/group" not in str(changes)
        assert "deploy-private.yml" not in str(changes)
        assert "restricted-release" not in str(changes)

    def test_release_routes_audit_only_safe_committed_metadata(self, db, user, app_env):
        application, environment = app_env
        request = audit_request("/api/releases")
        created = cicd_and_release.create_release(
            ReleaseCreate(
                application_id=application.id,
                environment_id=environment.id,
                release_type="normal",
                release_notes="private release instructions",
                version="private-version",
                branch="private-branch",
                build_number="private-build",
                config={"token": "private-config"},
            ),
            request=request,
            db=db,
            current_user=user,
        )
        release_id = created.data.id
        cicd_and_release.update_release(
            release_id,
            ReleaseUpdate(release_notes="revised private instructions"),
            request=request,
            db=db,
            current_user=user,
        )
        cicd_and_release.approve_release(
            release_id,
            request=request,
            db=db,
            current_user=user,
        )
        rejected = cicd_and_release.create_release(
            ReleaseCreate(application_id=application.id, environment_id=environment.id),
            request=request,
            db=db,
            current_user=user,
        )
        cicd_and_release.reject_release(
            rejected.data.id,
            ReleaseReject(message="private rejection rationale"),
            request=request,
            db=db,
            current_user=user,
        )

        changes = request.scope["state"]["audit_changes"]
        assert [change["entity"] for change in changes] == [
            "release_process", "release_process", "release_process", "release_process", "release_process",
        ]
        assert changes[0]["after"] == {
            "id": release_id,
            "application_id": application.id,
            "environment_id": environment.id,
            "strategy_id": None,
            "pipeline_id": None,
            "release_type": "normal",
            "status": "pending",
            "approval_status": "pending",
            "rollback_status": "none",
            "version_configured": True,
            "branch_configured": True,
            "build_number_configured": True,
            "release_notes_configured": True,
            "config_configured": True,
        }
        assert changes[2]["after"]["approval_status"] == "approved"
        assert changes[4]["after"]["approval_status"] == "rejected"
        assert changes[4]["after"]["status"] == "cancelled"
        assert "private release instructions" not in str(changes)
        assert "private-version" not in str(changes)
        assert "private-branch" not in str(changes)
        assert "private-build" not in str(changes)
        assert "private-config" not in str(changes)
        assert "private rejection rationale" not in str(changes)

    def test_ci_build_actions_and_release_execution_audit_safe_lifecycle(self, db, user, pipeline, monkeypatch):
        class Provider:
            async def trigger_pipeline(self, **_kwargs):
                return "private-build-number"

            async def cancel_build(self, **_kwargs):
                return True

        monkeypatch.setattr(cicd_and_release, "_provider_for_pipeline", lambda _db, _pipeline: Provider())
        request = audit_request(f"/api/pipelines/{pipeline.id}/trigger")
        triggered = asyncio.run(cicd_and_release.trigger_pipeline(
            pipeline.id,
            cicd_and_release.PipelineTrigger(branch="private-branch", parameters={"secret": "private"}),
            request=request,
            db=db,
            current_user=user,
        ))
        build_id = triggered.data.build.id
        asyncio.run(cicd_and_release.cancel_build(
            pipeline.id,
            build_id,
            request=request,
            db=db,
            current_user=user,
        ))

        local_release = ReleaseService.create_release(
            db=db,
            application_id=pipeline.application_id,
            environment_id=pipeline.environment_id,
            created_by=user.id,
            pipeline_id=pipeline.id,
            approval_status="approved",
        )
        asyncio.run(cicd_and_release.execute_release(
            local_release.id,
            cicd_and_release.PipelineTrigger(),
            request=request,
            db=db,
            current_user=user,
        ))

        changes = request.scope["state"]["audit_changes"]
        assert [change["entity"] for change in changes] == [
            "ci_pipeline_trigger", "ci_build_cancel", "ci_release_execute",
        ]
        assert changes[0]["after"] == {
            "id": build_id,
            "pipeline_id": pipeline.id,
            "release_id": triggered.data.release_id,
            "status": "running",
            "build_number_configured": True,
            "branch_configured": True,
            "commit_configured": False,
            "triggered_by_configured": True,
            "started": True,
            "completed": False,
        }
        assert changes[1]["after"]["status"] == "cancelled"
        assert changes[2]["after"]["status"] == "executing"
        assert "private-build-number" not in str(changes)
        assert "private-branch" not in str(changes)
        assert "private" not in str(changes)

    def test_ci_connection_test_and_webhook_audit_safe_lifecycle(self, db, platform, pipeline, monkeypatch):
        class Provider:
            async def test_connection(self):
                return True

        monkeypatch.setattr(cicd_and_release, "_provider_for_platform", lambda _platform: Provider())
        connection_request = audit_request(f"/api/ci-platforms/{platform.id}/test-connection")
        asyncio.run(cicd_and_release.test_platform_connection(
            platform.id,
            request=connection_request,
            db=db,
            current_user=None,
        ))
        connection_change = connection_request.scope["state"]["audit_changes"]
        assert connection_change == [{
            "entity": "ci_platform_connection_test",
            "entity_id": platform.id,
            "before": {
                "id": platform.id,
                "name": "GitLab",
                "platform_type": "gitlab_ci",
                "status": "unknown",
                "base_url_configured": True,
                "api_token_configured": True,
                "webhook_secret_configured": False,
                "remark_configured": False,
            },
            "after": {
                "id": platform.id,
                "name": "GitLab",
                "platform_type": "gitlab_ci",
                "status": "active",
                "base_url_configured": True,
                "api_token_configured": True,
                "webhook_secret_configured": False,
                "remark_configured": False,
            },
        }]

        CIService.update_platform(db, platform.id, webhook_secret="private-webhook-secret")
        raw_body = (
            b'{"project_key":"group/orders","pipeline_key":".gitlab-ci.yml",'
            b'"build_number":"private-build","status":"success",'
            b'"branch":"private-branch","commit_sha":"private-commit",'
            b'"commit_message":"private message","log_url":"https://private.example.test/log"}'
        )

        async def receive():
            return {"type": "http.request", "body": raw_body, "more_body": False}

        webhook_request = Request(
            {
                "type": "http",
                "method": "POST",
                "path": f"/api/ci-platforms/{platform.id}/webhook",
                "query_string": b"",
                "headers": [(b"x-webhook-secret", b"private-webhook-secret")],
            },
            receive=receive,
        )
        response = asyncio.run(cicd_and_release.receive_webhook(platform.id, webhook_request, db=db))
        change = webhook_request.scope["state"]["audit_changes"]
        assert change == [{
            "entity": "ci_webhook_build",
            "entity_id": response.data.id,
            "before": None,
            "after": {
                "id": response.data.id,
                "pipeline_id": pipeline.id,
                "release_id": response.data.release_id,
                "status": "success",
                "build_number_configured": True,
                "branch_configured": True,
                "commit_configured": True,
                "triggered_by_configured": False,
                "started": False,
                "completed": False,
            },
        }]
        assert "private-webhook-secret" not in str(change)
        assert "private-build" not in str(change)
        assert "private-branch" not in str(change)
        assert "private-commit" not in str(change)
        assert "private message" not in str(change)
        assert "private.example.test" not in str(change)

    def test_release_rollback_request_audits_linkage_without_reason_or_versions(self, db, user, app_env):
        application, environment = app_env
        target = ReleaseService.create_release(
            db=db,
            application_id=application.id,
            environment_id=environment.id,
            created_by=user.id,
            status="success",
            version="private-target-version",
        )
        source = ReleaseService.create_release(
            db=db,
            application_id=application.id,
            environment_id=environment.id,
            created_by=user.id,
            status="success",
            version="private-source-version",
        )
        request = audit_request("/api/releases/rollback")
        response = cicd_and_release.create_rollback(
            RollbackCreate(
                application_id=application.id,
                environment_id=environment.id,
                target_release_id=target.id,
                reason="private rollback rationale",
            ),
            request=request,
            db=db,
            current_user=user,
        )

        changes = request.scope["state"]["audit_changes"]
        assert changes == [{
            "entity": "ci_release_rollback_request",
            "entity_id": response.data.id,
            "before": {"source_release_id": source.id, "source_rollback_status": "none"},
            "after": {
                "source_release_id": source.id,
                "source_rollback_status": "requested",
                "target_release_id": target.id,
                "rollback": {
                    "id": response.data.id,
                    "application_id": application.id,
                    "environment_id": environment.id,
                    "strategy_id": None,
                    "pipeline_id": None,
                    "release_type": "rollback",
                    "status": "pending",
                    "approval_status": "pending",
                    "rollback_status": "none",
                    "version_configured": True,
                    "branch_configured": False,
                    "build_number_configured": False,
                    "release_notes_configured": True,
                    "config_configured": True,
                },
            },
        }]
        assert "private rollback rationale" not in str(changes)
        assert "private-source-version" not in str(changes)
        assert "private-target-version" not in str(changes)

    def test_ci_cd_request_payloads_are_never_copied_to_generic_audit(self):
        request = audit_request("/api/ci-platforms")
        params = OperationLogMiddleware._params(
            request,
            b'{"base_url":"https://private.example.test","api_token":"secret","remark":"private"}',
        )

        assert params == {"body": "***"}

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
