"""Regression coverage for per-resource (object-level) ops authorization.

These lock in the BOLA fix: a coarse ``ops:*`` permission is not sufficient to
act on a specific host — the caller must hold an active :class:`OpsResourceGrant`
for that exact resource (directly or via their role), or be an admin.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import pytest
from types import SimpleNamespace
from sqlalchemy import event, select
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudResourceHistory, CloudResourceOperation, CloudResourceTask
from app.models.enums import ResourceType, UserRole
from app.models.operations import (
    OpsCommandAuditUnified,
    OpsCommandLog,
    OpsHostCredential,
    OpsLoginLog,
    OpsResourceGrant,
    OpsSession,
    OpsSessionUnified,
    OpsSessionRecord,
)
from app.models.role import Role
from app.models.user import User
from app.services.rbac_service import RBACService
from app.api import permissions as permissions_api
from app.api import audit as audit_api
from app.api import cloud_resource_center as cloud_resource_center_api
from app.api import operations as operations_api
from app.api import resources as resources_api
from app.api import server_management as server_management_api
from app.api import session_recording_api
from app.api import statistics as statistics_api
from app.api import terminal as terminal_api
from app.api import sessions_replay
from app.schemas.operations import HostCredentialCreate, HostCredentialUpdate
from app.schemas.cloud_resource_center import BatchLifecycleRequest, LifecycleRequest
from app.schemas.server_management import CredentialCreateRequest
from app.schemas.server_management import SessionCreateRequest
from app.services.command_audit_service import CommandAuditService
from app.core.exceptions import AppException
from app.services.cloud_resource_center_service import CloudResourceCenterService
from app.services.operations_service import OperationsService
from app.services.server_management_service import ServerManagementService


def test_host_os_filter_precedes_pagination_and_keeps_legacy_linux_default(db):
    linux = _resource(db, "os-empty-linux")
    mixed = _resource(db, "os-mixed-linux")
    windows = _resource(db, "os-mixed-windows")
    linux.os_type, mixed.os_type, windows.os_type = None, "LINUX", "Windows"
    db.commit()
    service = OperationsService(db, encryption_service=None)
    page = service.list_resources(os_type="linux", resource_ids={linux.id, mixed.id}, page=1, page_size=1)
    assert page.total == 2 and len(page.items) == 1
    assert page.items[0].id in {linux.id, mixed.id}
    windows_page = service.list_resources(os_type="WINDOWS", resource_ids={linux.id, mixed.id, windows.id})
    assert windows_page.total == 1 and windows_page.items[0].id == windows.id

def _user(db, role: str = UserRole.OPERATOR.value, active: bool = True) -> User:
    user = User(username=f"u-{role}-{active}", password_hash="x", role=role, is_active=active)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _resource(db, instance_id: str = "i-001") -> CloudResource:
    account = CloudAccount(name=f"acc-{instance_id}", cloud_type="aliyun", access_key="ak", secret_key="sk", status="active")
    db.add(account)
    db.commit()
    resource = CloudResource(
        account_id=account.id,
        cloud_type="aliyun",
        resource_type=ResourceType.ECS.value,
        instance_id=instance_id,
        region="cn-test",
        status="Running",
        inventory_state="active",
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


def _grant(db, *, subject_type: str, subject_id: int, resource_id: int, permission: str, status: str = "active") -> None:
    db.add(OpsResourceGrant(
        subject_type=subject_type,
        subject_id=subject_id,
        resource_id=resource_id,
        permission=permission,
        status=status,
    ))
    db.commit()


def test_admin_always_passes_without_grants(db):
    admin = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db)
    for perm in ("view", "terminal", "file", "audit", "admin"):
        assert RBACService.check_resource_access(db, admin, resource.id, perm) is True


def test_operator_without_grant_is_denied(db):
    operator = _user(db)
    resource = _resource(db)
    for perm in ("view", "terminal", "file", "audit", "admin"):
        assert RBACService.check_resource_access(db, operator, resource.id, perm) is False


def test_direct_terminal_grant_scopes_to_that_verb(db):
    operator = _user(db)
    resource = _resource(db)
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="terminal")

    assert RBACService.check_resource_access(db, operator, resource.id, "terminal") is True
    # Any active grant implies visibility.
    assert RBACService.check_resource_access(db, operator, resource.id, "view") is True
    # But not other action verbs.
    assert RBACService.check_resource_access(db, operator, resource.id, "file") is False
    assert RBACService.check_resource_access(db, operator, resource.id, "admin") is False


def test_batch_grant_uses_bounded_queries_and_deduplicates_input(db, monkeypatch):
    admin = _user(db, role=UserRole.ADMIN.value)
    operator = _user(db)
    resource = _resource(db, "i-batch")
    operator_id = operator.id
    resource_id = resource.id
    admin_id = admin.id
    monkeypatch.setattr(permissions_api, "record_audit_change", lambda *args, **kwargs: None)

    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        response = permissions_api.batch_grant_permissions(
            request=object(),
            subject_type="user",
            subject_ids=[operator_id, operator_id],
            resource_ids=[resource_id, resource_id],
            permissions=["terminal", "view", "terminal"],
            db=db,
            user=SimpleNamespace(id=admin_id),
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert response.data["total_grants"] == 2
    assert db.query(OpsResourceGrant).count() == 2
    assert len(selects) == 2


def test_batch_grant_rejects_oversized_matrix_without_partial_grants_or_audit(db, monkeypatch):
    admin = _user(db, role=UserRole.ADMIN.value)
    operator = _user(db)
    resources = [_resource(db, f"i-audit-bound-{index}") for index in range(46)]
    captured = {}

    def capture(_request, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(permissions_api, "record_audit_change", capture)
    with pytest.raises(AppException) as error:
        permissions_api.batch_grant_permissions(
            request=object(),
            subject_type="user",
            subject_ids=[operator.id],
            resource_ids=[resource.id for resource in resources],
            permissions=["view"],
            db=db,
            user=SimpleNamespace(id=admin.id),
        )

    assert error.value.status_code == 422
    assert db.query(OpsResourceGrant).count() == 0
    assert captured == {}


def test_batch_grant_audits_every_accepted_grant(db, monkeypatch):
    admin = _user(db, role=UserRole.ADMIN.value)
    operator = _user(db)
    resources = [_resource(db, f"i-audit-complete-{index}") for index in range(45)]
    captured = {}

    def capture(_request, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(permissions_api, "record_audit_change", capture)
    response = permissions_api.batch_grant_permissions(
        request=object(),
        subject_type="user",
        subject_ids=[operator.id],
        resource_ids=[resource.id for resource in resources],
        permissions=["view"],
        db=db,
        user=SimpleNamespace(id=admin.id),
    )

    assert response.data["total_grants"] == 45
    assert captured["entity"] == "ops_resource_grant_batch"
    assert captured["after"]["created_count"] == 45
    assert len(captured["after"]["grants"]) == 45
    assert captured["after"]["grants_truncated"] is False


def test_command_audit_risk_summary_is_single_grouped_query(db):
    user = _user(db)
    resource = _resource(db, "i-audit")
    db.add_all([
        OpsCommandAuditUnified(resource_id=resource.id, user_id=user.id, command_type="ssh", command="ls", risk_level="low"),
        OpsCommandAuditUnified(resource_id=resource.id, user_id=user.id, command_type="ssh", command="rm", risk_level="high"),
        OpsCommandAuditUnified(resource_id=resource.id, user_id=user.id, command_type="ssh", command="cat", risk_level="high"),
    ])
    db.commit()
    resource_id = resource.id
    db.expire_all()
    service = object.__new__(ServerManagementService)
    service.db = db
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        result = service.list_command_audits(resource_id=resource_id)
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert result.risk_summary == {"low": 1, "high": 2}
    assert len(selects) == 2


def test_session_replay_list_uses_bounded_count_queries(db):
    user = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db, "i-replay")
    now = datetime.now(timezone.utc)
    sessions = [
        OpsSession(session_id=f"replay-{index}", user_id=user.id, resource_id=resource.id,
                   status="closed", started_at=now, ended_at=now)
        for index in range(3)
    ]
    db.add_all(sessions)
    db.flush()
    db.add_all([
        OpsSessionRecord(session_id=sessions[0].id, content="one"),
        OpsSessionRecord(session_id=sessions[0].id, content="two"),
        OpsCommandLog(session_id=sessions[0].id, user_id=user.id, resource_id=resource.id, command="ls"),
        OpsCommandLog(session_id=sessions[1].id, user_id=user.id, resource_id=resource.id, command="pwd"),
        OpsCommandLog(session_id=sessions[1].id, user_id=user.id, resource_id=resource.id, command="whoami"),
    ])
    db.commit()
    db.expire_all()
    # Route dependencies load the principal before the handler; keep that
    # authentication lookup outside this page-query budget assertion.
    db.refresh(user)
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        response = sessions_replay.list_session_records(
            db=db,
            user=user,
            page=1,
            page_size=20,
            keyword=None,
            user_id=None,
            resource_id=None,
            start_time=None,
            end_time=None,
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert response.data.total == 2
    by_session = {item["session_id"]: item for item in response.data.items}
    assert by_session["replay-0"]["record_count"] == 2
    assert by_session["replay-0"]["command_count"] == 1
    assert by_session["replay-1"]["record_count"] == 0
    assert by_session["replay-1"]["command_count"] == 2
    assert len(selects) == 2


def test_login_anomaly_detection_uses_request_wide_aggregates(db):
    user = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db, "i-login-audit")
    now = datetime.now(timezone.utc)
    db.add_all([
        OpsLoginLog(user_id=user.id, resource_id=resource.id, status="failed", client_ip="10.0.0.1", login_at=now),
        OpsLoginLog(user_id=user.id, resource_id=resource.id, status="failed", client_ip="10.0.0.1", login_at=now),
        OpsLoginLog(user_id=user.id, resource_id=resource.id, status="failed", client_ip="10.0.0.1", login_at=now),
        OpsLoginLog(user_id=user.id, resource_id=resource.id, status="success", client_ip="10.0.0.1", login_at=now),
        OpsLoginLog(user_id=user.id, resource_id=resource.id, status="success", client_ip="10.0.0.1", login_at=now),
    ])
    db.commit()
    db.refresh(user)
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        response = audit_api.detect_login_anomalies(lookback_days=30, db=db, user=user)
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert response.data["total"] == 5
    assert {item["anomaly_type"] for item in response.data["anomalies"]} == {"failed_attempts"}
    # List plus three request-wide aggregates; this no longer grows with logs.
    assert len(selects) == 4


def test_login_audit_list_eagerloads_users_and_counts_all_filters(db):
    user = _user(db, role=UserRole.ADMIN.value)
    selected_resource = _resource(db, "i-login-list-selected")
    other_resource = _resource(db, "i-login-list-other")
    now = datetime.now(timezone.utc)
    db.add_all([
        OpsLoginLog(user_id=user.id, resource_id=selected_resource.id, status="success", client_ip="10.0.0.1", login_at=now),
        OpsLoginLog(user_id=user.id, resource_id=other_resource.id, status="success", client_ip="10.0.0.2", login_at=now),
    ])
    db.commit()
    selected_resource_id = selected_resource.id
    username = user.username
    db.expire_all()
    db.refresh(user)
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        response = audit_api.list_login_logs(
            db=db,
            user=user,
            page=1,
            page_size=20,
            user_id=None,
            resource_id=selected_resource_id,
            status="success",
            anomaly_type=None,
            start_time=None,
            end_time=None,
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert response.data.total == 1
    assert response.data.items[0]["username"] == username
    assert len(selects) == 2


def test_command_audit_statistics_uses_single_aggregate_query(db):
    user = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db, "i-command-statistics")
    db.add_all([
        OpsCommandLog(user_id=user.id, resource_id=resource.id, command="ls", risk_level="normal"),
        OpsCommandLog(user_id=user.id, resource_id=resource.id, command="sudo id", risk_level="warning"),
        OpsCommandLog(user_id=user.id, resource_id=resource.id, command="rm -rf /tmp/x", risk_level="danger"),
    ])
    db.commit()
    db.refresh(user)
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        response = audit_api.get_command_statistics(days=30, db=db, user=user)
        legacy_response = audit_api.get_legacy_command_statistics(days=30, db=db, user=user)
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert response.data["total_commands"] == 3
    assert response.data["risky_commands"] == 2
    assert response.data["danger_commands"] == 1
    assert legacy_response.data == response.data
    assert len(selects) == 2


def test_v2_command_audit_list_counts_the_same_filtered_rows(db):
    user = _user(db, role=UserRole.ADMIN.value)
    selected_resource = _resource(db, "i-command-list-selected")
    other_resource = _resource(db, "i-command-list-other")
    db.add_all([
        OpsCommandLog(user_id=user.id, resource_id=selected_resource.id, command="selected"),
        OpsCommandLog(user_id=user.id, resource_id=other_resource.id, command="other"),
    ])
    db.commit()

    response = audit_api.list_command_logs_v2(
        db=db,
        user=user,
        page=1,
        page_size=20,
        keyword=None,
        user_id=None,
        resource_id=selected_resource.id,
        risk_level=None,
        start_time=None,
        end_time=None,
    )

    assert response.data.total == 1
    assert [item["command"] for item in response.data.items] == ["selected"]


def test_login_audit_statistics_uses_single_aggregate_query(db):
    user = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db, "i-login-statistics")
    now = datetime.now(timezone.utc)
    db.add_all([
        OpsLoginLog(user_id=user.id, resource_id=resource.id, status="success", login_at=now),
        OpsLoginLog(user_id=user.id, resource_id=resource.id, status="success", login_at=now),
        OpsLoginLog(user_id=user.id, resource_id=resource.id, status="failed", login_at=now),
    ])
    db.commit()
    db.refresh(user)
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        response = audit_api.get_login_statistics(days=30, db=db, user=user)
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert response.data == {
        "total_logins": 3,
        "success_logins": 2,
        "failed_logins": 1,
        "success_rate": round(2 / 3 * 100, 2),
    }
    assert len(selects) == 1


def test_v2_command_audit_statistics_aggregates_without_loading_logs(db):
    user = _user(db)
    resource = _resource(db, "i-v2-command-statistics")
    db.add_all([
        OpsCommandLog(user_id=user.id, resource_id=resource.id, command="ls", risk_level="normal"),
        OpsCommandLog(user_id=user.id, resource_id=resource.id, command="sudo id", risk_level="warning"),
        OpsCommandLog(user_id=user.id, resource_id=resource.id, command="rm -rf /tmp/x", risk_level="danger"),
    ])
    db.commit()
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        result = CommandAuditService(db).get_statistics()
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert result["total_commands"] == 3
    assert result["risky_commands"] == 2
    assert result["danger_commands"] == 1
    assert len(selects) == 1


def test_command_risk_changes_record_redacted_before_after_snapshots(db):
    user = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db, "i-command-risk-audit")
    log = OpsCommandLog(
        user_id=user.id,
        resource_id=resource.id,
        command="password=must-not-be-in-change-snapshot",
        result="sensitive command output",
        risk_level="normal",
    )
    db.add(log)
    db.commit()
    request = SimpleNamespace(scope={})

    audit_api.mark_risky(
        log_id=log.id,
        request=request,
        risk_level="danger",
        risk_reason="manual review",
        db=db,
        user=user,
    )
    audit_api.unmark_risky(log_id=log.id, request=request, db=db, user=user)

    changes = request.scope["state"]["audit_changes"]
    assert len(changes) == 2
    assert changes[0] == {
        "entity": "command_audit_risk",
        "entity_id": log.id,
        "before": {
            "id": log.id,
            "session_id": None,
            "user_id": user.id,
            "resource_id": resource.id,
            "risk_level": "normal",
            "risk_reason": None,
            "exit_code": None,
        },
        "after": {
            "id": log.id,
            "session_id": None,
            "user_id": user.id,
            "resource_id": resource.id,
            "risk_level": "danger",
            "risk_reason": "manual review",
            "exit_code": None,
        },
    }
    assert changes[1]["before"]["risk_level"] == "danger"
    assert changes[1]["after"]["risk_level"] == "normal"
    assert "command" not in changes[0]["after"]
    assert "result" not in changes[0]["after"]


def test_ops_credential_mutations_record_safe_before_after_snapshots(db, monkeypatch):
    """P1-05: privileged credential changes retain identity, never secret data."""
    user = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db, "i-credential-audit")
    request = SimpleNamespace(scope={})
    monkeypatch.setattr(operations_api, "_require_credential_access", lambda *args: None)

    class Service:
        def create_credential(self, **kwargs):
            credential = OpsHostCredential(
                resource_id=kwargs["resource_id"],
                username=kwargs["username"],
                auth_type=kwargs["auth_type"],
                password_encrypted="encrypted-created-password",
                protocol=kwargs["protocol"],
                remark=kwargs["remark"],
            )
            db.add(credential)
            db.flush()
            return credential

        def update_credential(self, credential_id, **kwargs):
            credential = db.get(OpsHostCredential, credential_id)
            credential.username = kwargs["username"]
            credential.password_encrypted = "encrypted-rotated-password"
            credential.remark = kwargs["remark"]
            db.flush()
            return credential

        def delete_credential(self, credential_id):
            db.delete(db.get(OpsHostCredential, credential_id))
            db.flush()

    service = Service()
    operations_api.create_credential(
        body=HostCredentialCreate(
            resource_id=resource.id,
            username="root",
            auth_type="password",
            password="plaintext-created-password",
            protocol="ssh",
            remark="password=must-not-be-audited",
        ),
        resource_id=None,
        db=db,
        user=user,
        service=service,
        request=request,
    )
    credential = db.query(OpsHostCredential).one()
    operations_api.update_credential(
        credential_id=credential.id,
        body=HostCredentialUpdate(
            username="deploy",
            password="plaintext-rotated-password",
            remark="private comment=must-not-be-audited",
        ),
        db=db,
        user=user,
        service=service,
        request=request,
    )
    operations_api.delete_credential(
        credential_id=credential.id,
        db=db,
        user=user,
        service=service,
        request=request,
    )

    changes = request.scope["state"]["audit_changes"]
    assert [change["before"] for change in changes] == [None, changes[1]["before"], changes[2]["before"]]
    assert changes[0]["after"]["username"] == "root"
    assert changes[1]["before"]["username"] == "root"
    assert changes[1]["after"]["username"] == "deploy"
    assert changes[2]["after"] == {"deleted": True}
    encoded = str(changes)
    assert "plaintext" not in encoded
    assert "encrypted" not in encoded
    assert "must-not-be-audited" not in encoded


def test_unified_credential_mutations_enforce_resource_access_and_audit_safely(db, monkeypatch):
    """The compatibility route must not bypass BOLA controls or audit detail."""
    user = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db, "i-unified-credential-audit")
    request = SimpleNamespace(scope={})
    from app.core.config import settings

    monkeypatch.setattr(settings, "credential_master_key", "unified-credential-regression-only")

    body = CredentialCreateRequest(
        resource_id=resource.id,
        username="root",
        password="plaintext-created-password",
        remark="password=must-not-be-audited",
    )
    service = ServerManagementService(db)
    response = server_management_api.create_credential(body=body, db=db, user=user, service=service, request=request)
    credential = db.query(OpsHostCredential).one()
    assert response.data["id"] == credential.id
    assert service.encryption.decrypt(credential.password_encrypted) == body.password
    server_management_api.update_credential(
        credential_id=credential.id,
        body=body.model_copy(update={"username": "deploy", "password": "plaintext-rotated-password"}),
        db=db,
        user=user,
        service=service,
        request=request,
    )
    assert service.encryption.decrypt(credential.password_encrypted) == "plaintext-rotated-password"
    server_management_api.delete_credential(
        credential_id=credential.id, db=db, user=user, service=service, request=request
    )
    assert db.query(OpsHostCredential).count() == 0

    changes = request.scope["state"]["audit_changes"]
    assert changes[0]["before"] is None
    assert changes[0]["after"]["username"] == "root"
    assert changes[1]["before"]["username"] == "root"
    assert changes[1]["after"]["username"] == "deploy"
    assert changes[2]["after"] == {"deleted": True}
    encoded = str(changes)
    assert "plaintext" not in encoded
    assert "encrypted" not in encoded
    assert "must-not-be-audited" not in encoded
    assert "plaintext" not in str(response.data)
    assert "encrypted" not in str(response.data)


def test_unified_credential_lookup_requires_resource_grant(db):
    operator = _user(db)
    resource = _resource(db, "i-unified-credential-access")
    credential = OpsHostCredential(resource_id=resource.id, username="root", auth_type="password")
    db.add(credential)
    db.commit()

    with pytest.raises(Exception) as denied:
        server_management_api._credential_with_access(db, operator, credential.id, "view")
    assert getattr(denied.value, "status_code", None) == 403

    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="view")
    assert server_management_api._credential_with_access(db, operator, credential.id, "view").id == credential.id


def test_unified_session_routes_enforce_resource_access_and_audit_lifecycle(db, monkeypatch):
    user = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db, "i-unified-session-audit")
    credential = OpsHostCredential(resource_id=resource.id, username="root", auth_type="password")
    db.add(credential)
    db.flush()
    request = SimpleNamespace(scope={})
    monkeypatch.setattr(server_management_api.RBACService, "require_resource_access", lambda *args: None)

    class Service:
        def create_session(self, **kwargs):
            session = OpsSessionUnified(
                session_id="ssh-audit-session",
                user_id=kwargs["user_id"],
                resource_id=kwargs["resource_id"],
                credential_id=kwargs["credential_id"],
                session_type=kwargs["session_type"],
                protocol="ssh",
                status="online",
            )
            db.add(session)
            db.flush()
            return session

        def disconnect_session(self, session_id):
            session = db.scalar(
                select(OpsSessionUnified).where(OpsSessionUnified.session_id == session_id)
            )
            session.status = "offline"
            db.flush()
            return True

    service = Service()
    server_management_api.create_session(
        body=SessionCreateRequest(
            resource_id=resource.id, credential_id=credential.id, session_type="ssh", terminal_rows=24, terminal_cols=200
        ),
        db=db,
        user=user,
        service=service,
        request=request,
    )
    server_management_api.disconnect_session(
        session_id="ssh-audit-session", db=db, user=user, service=service, request=request
    )

    changes = request.scope["state"]["audit_changes"]
    assert changes[0]["before"] is None
    assert changes[0]["after"]["status"] == "online"
    assert changes[1]["before"]["status"] == "online"
    assert changes[1]["after"]["status"] == "offline"
    assert "terminal_rows" not in str(changes)
    assert "terminal_cols" not in str(changes)


def test_unified_session_lookup_requires_resource_grant(db):
    operator = _user(db)
    resource = _resource(db, "i-unified-session-access")
    session = OpsSessionUnified(
        session_id="ssh-denied", resource_id=resource.id, session_type="ssh", protocol="ssh", status="online"
    )
    db.add(session)
    db.commit()

    with pytest.raises(Exception) as denied:
        server_management_api._session_with_access(db, operator, session.session_id, "terminal")
    assert getattr(denied.value, "status_code", None) == 403

    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="terminal")
    assert server_management_api._session_with_access(db, operator, session.session_id, "terminal").id == session.id


def test_unified_session_list_is_filtered_in_sql_by_terminal_resource_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-unified-session-list-allowed")
    denied = _resource(db, "i-unified-session-list-denied")
    db.add_all([
        OpsSessionUnified(
            session_id="ssh-allowed", resource_id=allowed.id, session_type="ssh", protocol="ssh", status="online"
        ),
        OpsSessionUnified(
            session_id="ssh-denied", resource_id=denied.id, session_type="ssh", protocol="ssh", status="online"
        ),
    ])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="terminal")

    service = object.__new__(ServerManagementService)
    service.db = db
    scope = RBACService.accessible_resource_ids(db, operator, "terminal")
    result = service.list_sessions(resource_ids=scope, limit=20)

    assert scope == {allowed.id}
    assert [item.session_id for item in result.items] == ["ssh-allowed"]
    assert result.active_count == 1
    assert RBACService.accessible_resource_ids(db, _user(db, role=UserRole.ADMIN.value), "terminal") is None


def test_unified_server_and_command_lists_respect_resource_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-unified-command-list-allowed")
    denied = _resource(db, "i-unified-command-list-denied")
    allowed.instance_name = "allowed-server"
    denied.instance_name = "denied-server"
    allowed_command = OpsCommandAuditUnified(
        resource_id=allowed.id, command_type="ssh", command="safe command", result="safe result", risk_level="normal"
    )
    denied_command = OpsCommandAuditUnified(
        resource_id=denied.id, command_type="ssh", command="private command", result="private result", risk_level="high"
    )
    db.add_all([allowed_command, denied_command])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="audit")

    service = object.__new__(ServerManagementService)
    service.db = db
    view_scope = RBACService.accessible_resource_ids(db, operator, "view")
    audit_scope = RBACService.accessible_resource_ids(db, operator, "audit")
    servers = service.list_servers(resource_ids=view_scope)
    commands = service.list_command_audits(resource_ids=audit_scope)

    assert [item.id for item in servers.items] == [allowed.id]
    assert [item.id for item in commands.items] == [allowed_command.id]
    assert commands.risk_summary == {"normal": 1}
    with pytest.raises(Exception) as denied_access:
        server_management_api._command_audit_with_access(db, operator, denied_command.id)
    assert getattr(denied_access.value, "status_code", None) == 403
    assert server_management_api._command_audit_with_access(db, operator, allowed_command.id).id == allowed_command.id


def test_legacy_ops_lists_and_statistics_are_scoped_before_pagination(db):
    """Compatibility routes must not reintroduce BOLA fixed by unified APIs."""
    operator = _user(db)
    allowed = _resource(db, "i-legacy-list-allowed")
    denied = _resource(db, "i-legacy-list-denied")
    allowed.instance_name = "allowed-host"
    denied.instance_name = "denied-host"
    db.add_all([
        OpsHostCredential(resource_id=allowed.id, username="allowed-user", auth_type="password"),
        OpsHostCredential(resource_id=denied.id, username="denied-user", auth_type="password"),
        OpsSession(resource_id=allowed.id, session_id="allowed-session", status="online"),
        OpsSession(resource_id=denied.id, session_id="denied-session", status="online"),
    ])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="view")

    service = object.__new__(OperationsService)
    service.db = db
    resources_response = operations_api.list_resources(
        db=db, user=operator, service=service, page=1, page_size=20,
        keyword=None, cloud_type=None, cloud=None, resource_type=None, os_type=None,
        region=None, status=None, sort_by="sync_time", order="desc",
    )
    credentials_response = operations_api.list_credentials(
        db=db, user=operator, service=service, page=1, page_size=20,
        resource_id=None, keyword=None, status=None,
    )
    statistics_response = operations_api.get_server_statistics_compat(
        db=db, user=operator, service=service,
    )

    assert [item.id for item in resources_response.data.items] == [allowed.id]
    assert resources_response.data.total == 1
    assert [item.username for item in credentials_response.data.items] == ["allowed-user"]
    assert credentials_response.data.total == 1
    assert statistics_response.data["total_servers"] == 1
    assert statistics_response.data["active_sessions"] == 1


def test_legacy_terminal_session_reads_and_disconnect_require_terminal_scope(db):
    """A coarse session permission cannot inspect or terminate another host."""
    operator = _user(db)
    allowed = _resource(db, "i-legacy-terminal-allowed")
    denied = _resource(db, "i-legacy-terminal-denied")
    allowed_session = OpsSession(
        session_id="legacy-terminal-allowed", user_id=operator.id,
        resource_id=allowed.id, status="online",
    )
    denied_session = OpsSession(
        session_id="legacy-terminal-denied", user_id=operator.id,
        resource_id=denied.id, status="online",
    )
    db.add_all([allowed_session, denied_session])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="terminal")

    response = terminal_api.list_terminal_sessions(
        db=db, user=operator, page=1, page_size=20, user_id=None,
        resource_id=None, status="online",
    )
    assert [item.session_id for item in response.data.items] == [allowed_session.session_id]
    assert response.data.total == 1
    assert terminal_api.get_terminal_session(allowed_session.session_id, db=db, user=operator).data.id == allowed_session.id

    with pytest.raises(Exception) as detail_denied:
        terminal_api.get_terminal_session(denied_session.session_id, db=db, user=operator)
    assert getattr(detail_denied.value, "status_code", None) == 403
    with pytest.raises(Exception) as close_denied:
        asyncio.run(terminal_api.close_terminal_session(
            denied_session.session_id, reason=None, request=None, db=db, user=operator,
        ))
    assert getattr(close_denied.value, "status_code", None) == 403
    db.refresh(denied_session)
    assert denied_session.status == "online"


def test_legacy_terminal_command_audit_is_filtered_by_audit_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-legacy-command-audit-allowed")
    denied = _resource(db, "i-legacy-command-audit-denied")
    allowed_session = OpsSession(
        session_id="legacy-command-audit-allowed", user_id=operator.id,
        resource_id=allowed.id, status="closed",
    )
    denied_session = OpsSession(
        session_id="legacy-command-audit-denied", user_id=operator.id,
        resource_id=denied.id, status="closed",
    )
    db.add_all([allowed_session, denied_session])
    db.flush()
    db.add_all([
        OpsCommandLog(session_id=allowed_session.id, user_id=operator.id, resource_id=allowed.id, command="allowed"),
        OpsCommandLog(session_id=denied_session.id, user_id=operator.id, resource_id=denied.id, command="denied"),
    ])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="audit")

    response = terminal_api.list_command_audit(
        db=db, user=operator, page=1, page_size=20, session_id=None,
        user_id=None, resource_id=None, risk_level=None,
    )
    assert response.data.total == 1
    assert [item["command"] for item in response.data.items] == ["allowed"]
    with pytest.raises(Exception) as denied_access:
        terminal_api.list_command_audit(
            db=db, user=operator, page=1, page_size=20,
            session_id=denied_session.session_id, user_id=None,
            resource_id=None, risk_level=None,
        )
    assert getattr(denied_access.value, "status_code", None) == 403


def test_legacy_terminal_statistics_exclude_ungranted_resources(db, monkeypatch):
    operator = _user(db)
    allowed = _resource(db, "i-legacy-terminal-stats-allowed")
    denied = _resource(db, "i-legacy-terminal-stats-denied")
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="terminal")
    manager = terminal_api.WebSocketManager()
    manager.sessions = {
        "allowed": SimpleNamespace(resource_id=allowed.id, is_active=True),
        "denied": SimpleNamespace(resource_id=denied.id, is_active=True),
    }
    monkeypatch.setattr(terminal_api, "ws_manager", manager)

    response = terminal_api.get_terminal_stats(db=db, user=operator)
    assert response.data == {"active_sessions": 1, "total_sessions": 1}


def test_session_replay_list_detail_and_download_require_audit_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-replay-allowed")
    denied = _resource(db, "i-replay-denied")
    allowed_session = OpsSession(
        session_id="replay-allowed", user_id=operator.id, resource_id=allowed.id, status="closed",
    )
    denied_session = OpsSession(
        session_id="replay-denied", user_id=operator.id, resource_id=denied.id, status="closed",
    )
    db.add_all([allowed_session, denied_session])
    db.flush()
    db.add_all([
        OpsSessionRecord(session_id=allowed_session.id, record_type="output", content="allowed output"),
        OpsSessionRecord(session_id=denied_session.id, record_type="output", content="denied output"),
    ])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="audit")

    response = sessions_replay.list_session_records(
        db=db, user=operator, page=1, page_size=20, keyword=None, user_id=None,
        resource_id=None, start_time=None, end_time=None,
    )
    assert response.data.total == 1
    assert [item["id"] for item in response.data.items] == [allowed_session.id]
    assert sessions_replay.get_session_record(allowed_session.id, db=db, user=operator).data["resource_id"] == allowed.id

    with pytest.raises(Exception) as detail_denied:
        sessions_replay.get_session_record(denied_session.id, db=db, user=operator)
    assert getattr(detail_denied.value, "status_code", None) == 403
    with pytest.raises(Exception) as download_denied:
        sessions_replay.download_session_record(denied_session.id, db=db, user=operator)
    assert getattr(download_denied.value, "status_code", None) == 403


def test_recording_compatibility_routes_require_resource_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-recording-allowed")
    denied = _resource(db, "i-recording-denied")
    allowed_recording = OpsSession(
        session_id="recording-allowed", user_id=operator.id, resource_id=allowed.id, status="closed",
    )
    denied_recording = OpsSession(
        session_id="recording-denied", user_id=operator.id, resource_id=denied.id, status="closed",
    )
    db.add_all([allowed_recording, denied_recording])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="audit")

    listed = session_recording_api.list_recordings(
        session_id=None, keyword=None, page=1, page_size=20, db=db, user=operator,
    )
    assert listed.data["total"] == 1
    assert [item["id"] for item in listed.data["items"]] == [allowed_recording.id]
    assert session_recording_api.get_recording(allowed_recording.id, db=db, user=operator).data["id"] == allowed_recording.id
    with pytest.raises(Exception) as playback_denied:
        session_recording_api.get_recording_playback(denied_recording.id, db=db, user=operator)
    assert getattr(playback_denied.value, "status_code", None) == 403
    with pytest.raises(Exception) as start_denied:
        session_recording_api.start_recording(denied_recording.id, request=SimpleNamespace(scope={}), db=db, user=operator)
    assert getattr(start_denied.value, "status_code", None) == 403


def test_command_audit_compatibility_routes_require_audit_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-audit-route-allowed")
    denied = _resource(db, "i-audit-route-denied")
    allowed_log = OpsCommandLog(user_id=operator.id, resource_id=allowed.id, command="allowed")
    denied_log = OpsCommandLog(user_id=operator.id, resource_id=denied.id, command="denied", risk_level="danger")
    db.add_all([allowed_log, denied_log])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="audit")

    v2 = audit_api.list_command_logs_v2(
        db=db, user=operator, page=1, page_size=20, keyword=None, user_id=None,
        resource_id=None, risk_level=None, start_time=None, end_time=None,
    )
    legacy = audit_api.list_command_logs(
        db=db, user=operator, page=1, page_size=20, keyword=None, user_id=None,
        resource_id=None, risk_level=None, start_time=None, end_time=None,
        sort_by="created_at", order="desc",
    )
    stats = audit_api.get_command_statistics(days=30, db=db, user=operator)
    assert v2.data.total == 1
    assert legacy.data.total == 1
    assert [item["id"] for item in legacy.data.items] == [allowed_log.id]
    assert stats.data["total_commands"] == 1
    assert stats.data["danger_commands"] == 0
    with pytest.raises(Exception) as detail_denied:
        audit_api.get_command_log(denied_log.id, db=db, user=operator)
    assert getattr(detail_denied.value, "status_code", None) == 403
    with pytest.raises(Exception) as mark_denied:
        audit_api.mark_risky(
            denied_log.id, request=SimpleNamespace(scope={}), risk_level="warning",
            risk_reason="manual", db=db, user=operator,
        )
    assert getattr(mark_denied.value, "status_code", None) == 403


def test_login_audit_compatibility_routes_require_audit_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-login-route-allowed")
    denied = _resource(db, "i-login-route-denied")
    now = datetime.now(timezone.utc)
    allowed_login = OpsLoginLog(
        user_id=operator.id, resource_id=allowed.id, status="success", client_ip="10.0.0.1", login_at=now,
    )
    denied_login = OpsLoginLog(
        user_id=operator.id, resource_id=denied.id, status="failed", client_ip="10.0.0.2", login_at=now,
    )
    db.add_all([allowed_login, denied_login])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="audit")

    listed = audit_api.list_login_logs(
        db=db, user=operator, page=1, page_size=20, user_id=None,
        resource_id=None, status=None, anomaly_type=None, start_time=None, end_time=None,
    )
    anomalies = audit_api.detect_login_anomalies(lookback_days=30, db=db, user=operator)
    statistics = audit_api.get_login_statistics(days=30, db=db, user=operator)
    assert listed.data.total == 1
    assert [item["resource_id"] for item in listed.data.items] == [allowed.id]
    assert all(item["log_id"] != denied_login.id for item in anomalies.data["anomalies"])
    assert statistics.data == {
        "total_logins": 1,
        "success_logins": 1,
        "failed_logins": 0,
        "success_rate": 100.0,
    }
    with pytest.raises(Exception) as denied_resource:
        audit_api.list_login_logs(
            db=db, user=operator, page=1, page_size=20, user_id=None,
            resource_id=denied.id, status=None, anomaly_type=None, start_time=None, end_time=None,
        )
    assert getattr(denied_resource.value, "status_code", None) == 403


def test_dashboard_statistics_exclude_ungranted_resource_aggregates(db):
    operator = _user(db)
    allowed = _resource(db, "i-dashboard-statistics-allowed")
    denied = _resource(db, "i-dashboard-statistics-denied")
    now = datetime.now(timezone.utc)
    db.add_all([
        OpsSession(session_id="dashboard-session-allowed", user_id=operator.id, resource_id=allowed.id, status="online"),
        OpsSession(session_id="dashboard-session-denied", user_id=operator.id, resource_id=denied.id, status="online"),
        OpsLoginLog(user_id=operator.id, resource_id=allowed.id, status="success", login_at=now),
        OpsLoginLog(user_id=operator.id, resource_id=denied.id, status="success", login_at=now),
        OpsCommandLog(user_id=operator.id, resource_id=allowed.id, command="allowed", created_at=now, risk_level="normal"),
        OpsCommandLog(user_id=operator.id, resource_id=denied.id, command="denied", created_at=now, risk_level="danger"),
    ])
    db.commit()
    for permission in ("view", "terminal", "audit"):
        _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission=permission)

    response = statistics_api.get_dashboard_statistics(days=1, db=db, user=operator)
    assert response.data == {
        "totalResources": 1,
        "onlineResources": 1,
        "activeSessions": 1,
        "todayLogins": 1,
        "todayCommands": 1,
        "todayRiskyCommands": 0,
        "todayAnomalies": 0,
    }


def test_cmdb_resource_compatibility_lists_and_details_require_view_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-cmdb-allowed")
    denied = _resource(db, "i-cmdb-denied")
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="view")

    center = cloud_resource_center_api.list_resources(
        page=1, page_size=20, keyword=None, cloud_type=None, resource_type=None,
        region=None, status=None, inventory_state="active", account_id=None,
        drift_status=None, sort_by="sync_time", order="desc", db=db, user=operator,
    )
    legacy = resources_api.list_resources(
        db=db, user=operator, page=1, page_size=20, skip=None, limit=None,
        keyword=None, cloud_type=None, cloud=None, resource_type=None, region=None,
        status=None, account_id=None, sort_by="sync_time", order="desc",
    )
    assert center.data.total == 1
    assert legacy.data.total == 1
    assert [item.id for item in center.data.items] == [allowed.id]
    assert [item.id for item in legacy.data.items] == [allowed.id]
    assert resources_api.get_resource(allowed.id, db=db, user=operator).data.id == allowed.id
    with pytest.raises(Exception) as denied_detail:
        cloud_resource_center_api.get_resource(denied.id, db=db, user=operator)
    assert getattr(denied_detail.value, "status_code", None) == 403


def test_cmdb_resource_filters_exclude_ungranted_dynamic_values(db):
    operator = _user(db)
    allowed = _resource(db, "i-filters-allowed")
    denied = _resource(db, "i-filters-denied")
    allowed.region = "cn-allowed"
    denied.region = "cn-denied"
    denied.cloud_type = "privatecloud"
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="view")

    response = resources_api.resource_filters(db=db, user=operator)
    assert {item["value"] for item in response.data["regions"]} == {"cn-allowed"}
    assert "privatecloud" not in {item["value"] for item in response.data["cloud_types"]}


def test_cloud_lifecycle_tasks_require_admin_scope_for_every_target(db):
    operator = _user(db)
    allowed = _resource(db, "i-lifecycle-allowed")
    denied = _resource(db, "i-lifecycle-denied")
    request = SimpleNamespace(client=None, scope={})
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="admin")

    created = cloud_resource_center_api.lifecycle(
        allowed.id, LifecycleRequest(action="start"), request=request, db=db, user=operator,
    )
    assert created.data.resource_id == allowed.id
    with pytest.raises(Exception) as denied_single:
        cloud_resource_center_api.lifecycle(
            denied.id, LifecycleRequest(action="start"), request=request, db=db, user=operator,
        )
    assert getattr(denied_single.value, "status_code", None) == 403
    with pytest.raises(Exception) as denied_batch:
        cloud_resource_center_api.batch_lifecycle(
            BatchLifecycleRequest(action="stop", resource_ids=[allowed.id, denied.id]),
            request=request, db=db, user=operator,
        )
    assert getattr(denied_batch.value, "status_code", None) == 403
    assert db.query(CloudResourceTask).filter_by(resource_id=denied.id).count() == 0


def test_cloud_lifecycle_task_list_is_scoped_before_pagination(db):
    operator = _user(db)
    allowed = _resource(db, "i-task-list-allowed")
    denied = _resource(db, "i-task-list-denied")
    CloudResourceCenterService.create_lifecycle_task(
        db, resource_id=allowed.id, action="start", user_id=operator.id,
    )
    CloudResourceCenterService.create_lifecycle_task(
        db, resource_id=denied.id, action="stop", user_id=operator.id,
    )
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="admin")

    response = cloud_resource_center_api.list_tasks(
        page=1, page_size=20, status=None, action=None, db=db, user=operator,
    )
    assert response.data.total == 1
    assert [task.resource_id for task in response.data.items] == [allowed.id]


def test_cloud_operation_list_is_scoped_before_pagination(db):
    operator = _user(db)
    allowed = _resource(db, "i-operation-list-allowed")
    denied = _resource(db, "i-operation-list-denied")
    db.add_all([
        CloudResourceOperation(resource_id=allowed.id, account_id=allowed.account_id, operation="start", status="success"),
        CloudResourceOperation(resource_id=denied.id, account_id=denied.account_id, operation="stop", status="success"),
    ])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="view")

    response = cloud_resource_center_api.list_operations(
        page=1, page_size=20, keyword=None, status=None, operation=None, db=db, user=operator,
    )
    assert response.data.total == 1
    assert [operation.resource_id for operation in response.data.items] == [allowed.id]


def test_cloud_history_and_reconcile_require_resource_scope(db):
    operator = _user(db)
    allowed = _resource(db, "i-history-allowed")
    denied = _resource(db, "i-history-denied")
    db.add_all([
        CloudResourceHistory(resource_id=allowed.id, event_type="sync", before_data={}, after_data={}),
        CloudResourceHistory(resource_id=denied.id, event_type="sync", before_data={}, after_data={}),
    ])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="view")

    history = cloud_resource_center_api.history(
        page=1, page_size=20, resource_id=None, event_type=None, db=db, user=operator,
    )
    assert history.data.total == 1
    assert [item.resource_id for item in history.data.items] == [allowed.id]
    with pytest.raises(Exception) as denied_reconcile:
        cloud_resource_center_api.reconcile(denied.id, db=db, user=operator)
    assert getattr(denied_reconcile.value, "status_code", None) == 403


def test_cloud_operational_event_feeds_fail_closed_for_ungranted_resources(db):
    operator = _user(db)
    allowed = _resource(db, "i-event-feed-allowed")
    denied = _resource(db, "i-event-feed-denied")
    db.add_all([
        CloudResourceHistory(resource_id=allowed.id, event_type="sync", before_data={}, after_data={}),
        CloudResourceHistory(resource_id=denied.id, event_type="sync", before_data={}, after_data={}),
    ])
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="view")

    response = cloud_resource_center_api.events(
        page=1, page_size=20, keyword=None, severity=None, source=None,
        resource_id=None, db=db, user=operator,
    )
    assert response.data.total == 1
    assert [item["resource_id"] for item in response.data.items] == [allowed.id]


def test_cloud_overview_and_tags_exclude_ungranted_resources(db):
    operator = _user(db)
    allowed = _resource(db, "i-overview-allowed")
    denied = _resource(db, "i-overview-denied")
    allowed.tags = {"team": "platform"}
    denied.tags = {"secret-scope": "other"}
    db.commit()
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="view")

    overview = cloud_resource_center_api.overview(db=db, user=operator)
    tags = cloud_resource_center_api.tags(db=db, user=operator)
    assert overview.data["total_resources"] == 1
    assert overview.data["active_accounts"] == 1
    assert {tag["key"] for tag in tags.data} == {"team"}


def test_cloud_topology_excludes_ungranted_resource_nodes(db):
    operator = _user(db)
    allowed = _resource(db, "i-topology-allowed")
    denied = _resource(db, "i-topology-denied")
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=allowed.id, permission="view")

    response = cloud_resource_center_api.topology(db=db, user=operator)
    resource_nodes = [node for node in response.data["nodes"] if node["type"] == "resource"]
    assert [node["id"] for node in resource_nodes] == [f"res:{allowed.id}"]
    assert f"res:{denied.id}" not in {node["id"] for node in response.data["nodes"]}


def test_unified_statistics_are_scoped_and_use_three_aggregate_queries(db):
    allowed = _resource(db, "i-unified-statistics-allowed")
    denied = _resource(db, "i-unified-statistics-denied")
    allowed.instance_name = "allowed-statistics"
    denied.instance_name = "denied-statistics"
    allowed_id = allowed.id
    db.add_all([
        OpsSessionUnified(
            session_id="ssh-statistics-allowed", resource_id=allowed.id,
            session_type="ssh", protocol="ssh", status="online",
        ),
        OpsSessionUnified(
            session_id="rdp-statistics-denied", resource_id=denied.id,
            session_type="rdp", protocol="rdp", status="online",
        ),
        OpsCommandAuditUnified(
            resource_id=allowed.id, command_type="ssh", command="safe", risk_level="critical",
        ),
        OpsCommandAuditUnified(
            resource_id=denied.id, command_type="ssh", command="private", risk_level="critical",
        ),
    ])
    db.commit()
    service = object.__new__(ServerManagementService)
    service.db = db
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        result = service.get_statistics(
            resource_ids={allowed_id},
            session_resource_ids={allowed_id},
            audit_resource_ids={allowed_id},
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert result.total_servers == 1
    assert result.active_sessions == 1
    assert result.ssh_sessions == 1
    assert result.rdp_sessions == 0
    assert result.critical_commands == 1
    assert len(selects) == 3


def test_admin_grant_implies_every_verb(db):
    operator = _user(db)
    resource = _resource(db)
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="admin")
    for perm in ("view", "terminal", "file", "audit", "admin"):
        assert RBACService.check_resource_access(db, operator, resource.id, perm) is True


def test_grant_does_not_leak_to_other_resources(db):
    """The core BOLA guarantee: a grant on host A must not authorize host B."""
    operator = _user(db)
    host_a = _resource(db, instance_id="i-a")
    host_b = _resource(db, instance_id="i-b")
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=host_a.id, permission="terminal")

    assert RBACService.check_resource_access(db, operator, host_a.id, "terminal") is True
    assert RBACService.check_resource_access(db, operator, host_b.id, "terminal") is False
    assert RBACService.check_resource_access(db, operator, host_b.id, "view") is False


def test_role_grant_applies_to_role_members(db):
    role = Role(name="Ops Team", code="ops_team")
    db.add(role)
    db.commit()
    db.refresh(role)
    operator = _user(db, role=role.code)
    resource = _resource(db)
    _grant(db, subject_type="role", subject_id=role.id, resource_id=resource.id, permission="file")

    assert RBACService.check_resource_access(db, operator, resource.id, "file") is True
    assert RBACService.check_resource_access(db, operator, resource.id, "view") is True
    assert RBACService.check_resource_access(db, operator, resource.id, "terminal") is False


def test_inactive_grant_is_ignored(db):
    operator = _user(db)
    resource = _resource(db)
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="terminal", status="revoked")
    assert RBACService.check_resource_access(db, operator, resource.id, "terminal") is False


def test_inactive_user_is_denied_even_with_grant(db):
    operator = _user(db, active=False)
    resource = _resource(db)
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="admin")
    assert RBACService.check_resource_access(db, operator, resource.id, "admin") is False


def test_require_resource_access_raises_when_denied(db):
    from app.core.exceptions import PermissionDeniedError

    operator = _user(db)
    resource = _resource(db)
    with pytest.raises(PermissionDeniedError):
        RBACService.require_resource_access(db, operator, resource.id, "terminal")
