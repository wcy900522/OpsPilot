"""Regression coverage for object-level authorization in the Automation Center.

The finding this locks down: ``resolve_targets`` took no caller identity, so any
principal holding the coarse ``automation_execution:execute`` permission could
run a shell script on *every* managed host — the most dangerous permission chain
in the platform, because automation reaches hosts with stored root credentials.

Targets are now resolved through :meth:`AutomationService.resolve_authorized_targets`,
which intersects the scope with the caller's :class:`OpsResourceGrant` rows.
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AppException, PermissionDeniedError
from app.database.base import Base
from app.models.automation import AutomationExecution, AutomationLog, AutomationScript
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import ResourceType, UserRole
from app.models.operations import OpsResourceGrant
from app.models.user import User
from app.models.role import Role
from app.models.permission import Permission
from sqlalchemy import select
from app.schemas.automation import TargetScope
from app.services.automation_service import AutomationService
from app.services.rbac_service import RBACService

# ``db`` comes from tests/conftest.py so this suite runs on SQLite by default and
# on real PostgreSQL when TEST_DATABASE_URL is set. The authorization queries
# below use JSONB ``.astext``, which SQLite only approximates — running them on
# PostgreSQL is what makes these results trustworthy.


def _user(db, username: str, role: str = UserRole.OPERATOR.value, active: bool = True) -> User:
    if role == "operator" and db.scalar(select(Role).where(Role.code == role)) is None:
        permission = Permission(name="automation execute", code="automation_execution:execute", resource="automation_execution", action="execute")
        db.add(Role(name="operator", code=role, permissions=[permission]))
    user = User(username=username, password_hash="x", role=role, is_active=active)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _account(db) -> CloudAccount:
    account = CloudAccount(name="acc", cloud_type="aliyun", access_key="ak", secret_key="sk", status="active")
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def _host(db, account: CloudAccount, instance_id: str, tags: dict | None = None) -> CloudResource:
    resource = CloudResource(
        account_id=account.id,
        cloud_type="aliyun",
        resource_type=ResourceType.ECS.value,
        instance_id=instance_id,
        instance_name=instance_id,
        region="cn-test",
        status="Running",
        inventory_state="active",
        private_ip="10.1.1.1",
        tags=tags,
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


def _grant(db, user: User, resource: CloudResource, permission: str = "execute") -> None:
    db.add(OpsResourceGrant(
        subject_type="user",
        subject_id=user.id,
        resource_id=resource.id,
        permission=permission,
        status="active",
    ))
    db.commit()


# --------------------------------------------------------------------------- #
# filter_accessible_resources (batch object-level check)
# --------------------------------------------------------------------------- #
def test_filter_returns_everything_for_admin(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    account = _account(db)
    hosts = [_host(db, account, f"i-{index}") for index in range(3)]
    ids = {host.id for host in hosts}

    assert RBACService.filter_accessible_resources(db, admin, ids, "execute") == ids


def test_filter_returns_nothing_without_grants(db):
    operator = _user(db, "op")
    account = _account(db)
    hosts = [_host(db, account, f"i-{index}") for index in range(3)]

    assert RBACService.filter_accessible_resources(
        db, operator, [host.id for host in hosts], "execute"
    ) == set()


def test_filter_returns_only_granted_hosts(db):
    operator = _user(db, "op")
    account = _account(db)
    allowed, denied = _host(db, account, "i-ok"), _host(db, account, "i-no")
    _grant(db, operator, allowed)

    assert RBACService.filter_accessible_resources(
        db, operator, [allowed.id, denied.id], "execute"
    ) == {allowed.id}


def test_filter_matches_single_check_semantics(db):
    """An ``admin`` grant implies ``execute``; a ``terminal`` grant does not."""
    operator = _user(db, "op")
    account = _account(db)
    admin_granted = _host(db, account, "i-admin")
    terminal_granted = _host(db, account, "i-term")
    _grant(db, operator, admin_granted, "admin")
    _grant(db, operator, terminal_granted, "terminal")

    accessible = RBACService.filter_accessible_resources(
        db, operator, [admin_granted.id, terminal_granted.id], "execute"
    )
    assert accessible == {admin_granted.id}
    # Consistent with the per-object helper.
    for host_id in (admin_granted.id, terminal_granted.id):
        assert (host_id in accessible) is RBACService.check_resource_access(
            db, operator, host_id, "execute"
        )


def test_filter_ignores_inactive_users_and_revoked_grants(db):
    disabled = _user(db, "disabled", active=False)
    operator = _user(db, "op2")
    account = _account(db)
    host = _host(db, account, "i-1")
    _grant(db, disabled, host)
    db.add(OpsResourceGrant(subject_type="user", subject_id=operator.id, resource_id=host.id, permission="execute", status="revoked"))
    db.commit()

    assert RBACService.filter_accessible_resources(db, disabled, [host.id], "execute") == set()
    assert RBACService.filter_accessible_resources(db, operator, [host.id], "execute") == set()


# --------------------------------------------------------------------------- #
# resolve_authorized_targets
# --------------------------------------------------------------------------- #
def test_explicit_unauthorized_target_is_refused(db):
    """Naming a host you cannot touch is an error, not a silent no-op."""
    operator = _user(db, "op")
    account = _account(db)
    allowed, denied = _host(db, account, "i-ok"), _host(db, account, "i-no")
    _grant(db, operator, allowed)

    with pytest.raises(PermissionDeniedError):
        AutomationService.resolve_authorized_targets(
            db, TargetScope(resource_ids=[allowed.id, denied.id]), operator
        )


def test_explicit_authorized_targets_resolve(db):
    operator = _user(db, "op")
    account = _account(db)
    host = _host(db, account, "i-ok")
    _grant(db, operator, host)

    targets = AutomationService.resolve_authorized_targets(
        db, TargetScope(resource_ids=[host.id]), operator
    )
    assert [row.id for row in targets] == [host.id]


def test_mixed_tag_selector_is_refused_as_a_whole(db):
    operator = _user(db, "op")
    account = _account(db)
    allowed = _host(db, account, "i-ok", tags={"env": "prod"})
    _host(db, account, "i-no", tags={"env": "prod"})
    _grant(db, operator, allowed)

    with pytest.raises(PermissionDeniedError):
        AutomationService.resolve_authorized_targets(db, TargetScope(tags={"env": "prod"}), operator)


def test_admin_resolves_every_target_without_grants(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    account = _account(db)
    hosts = [_host(db, account, f"i-{index}") for index in range(3)]

    targets = AutomationService.resolve_authorized_targets(
        db, TargetScope(resource_ids=[host.id for host in hosts]), admin
    )
    assert {row.id for row in targets} == {host.id for host in hosts}


def test_unauthorized_operator_resolves_to_nothing_for_a_tag_scope(db):
    operator = _user(db, "op")
    account = _account(db)
    _host(db, account, "i-1", tags={"env": "prod"})

    with pytest.raises(PermissionDeniedError):
        AutomationService.resolve_authorized_targets(db, TargetScope(tags={"env": "prod"}), operator)


def test_plain_resolve_targets_still_has_no_authorization(db):
    """Documents the split: the unauthenticated resolver is validation-only.

    If this ever starts filtering, every execution path must be re-audited —
    and if a new execution path calls *this* instead, the BOLA is back.
    """
    operator = _user(db, "op")
    account = _account(db)
    host = _host(db, account, "i-1")

    assert [row.id for row in AutomationService.resolve_targets(db, TargetScope(resource_ids=[host.id]))] == [host.id]


# --------------------------------------------------------------------------- #
# Empty / unsupported scopes must never mean "the whole fleet"
# --------------------------------------------------------------------------- #
def test_empty_scope_is_refused_not_expanded_to_everything(db):
    """`TargetScope()` is truthy, so a plain falsiness check does not catch it."""
    admin = _user(db, "admin", UserRole.ADMIN.value)
    account = _account(db)
    for index in range(3):
        _host(db, account, f"i-{index}")

    for scope in (TargetScope(), {}, None):
        with pytest.raises(AppException) as exc:
            AutomationService.resolve_targets(db, scope)
        assert exc.value.status_code == 400

    with pytest.raises(AppException):
        AutomationService.resolve_authorized_targets(db, TargetScope(), admin)


def test_empty_resource_id_list_is_refused(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    account = _account(db)
    _host(db, account, "i-1")

    with pytest.raises(AppException):
        AutomationService.resolve_authorized_targets(db, TargetScope(resource_ids=[]), admin)


@pytest.mark.parametrize("field", ["application_id", "environment_id", "cluster_id"])
def test_unimplemented_selectors_are_refused_not_ignored(db, field):
    """These exist on the schema but were never wired into the query.

    Silently ignoring them is the dangerous failure: the caller believes they
    scoped to one application and would actually have selected every host.
    """
    admin = _user(db, "admin", UserRole.ADMIN.value)
    account = _account(db)
    for index in range(3):
        _host(db, account, f"i-{index}")

    with pytest.raises(AppException) as exc:
        AutomationService.resolve_authorized_targets(db, TargetScope(**{field: 1}), admin)
    assert exc.value.status_code == 400
    assert field in str(exc.value)


# --------------------------------------------------------------------------- #
# execute() is the real boundary
# --------------------------------------------------------------------------- #
def _script(db, risk_level: str = "normal", owner: User | None = None) -> AutomationScript:
    # created_by/updated_by are real foreign keys. SQLite ignores that; PostgreSQL
    # does not, so the owner has to be an actual user row.
    if owner is None:
        owner = _user(db, f"script-owner-{risk_level}", UserRole.ADMIN.value)
    script = AutomationScript(
        name=f"s-{risk_level}",
        script_type="shell",
        content="echo hi",
        risk_level=risk_level,
        created_by=owner.id,
        updated_by=owner.id,
    )
    db.add(script)
    db.commit()
    db.refresh(script)
    return script


def test_execute_refuses_unauthorized_target(db):
    from app.schemas.automation import ExecuteRequest

    operator = _user(db, "op")
    account = _account(db)
    host = _host(db, account, "i-no")
    script = _script(db, owner=operator)

    with pytest.raises(PermissionDeniedError):
        AutomationService.execute(
            db,
            ExecuteRequest(script_id=script.id, target_scope=TargetScope(resource_ids=[host.id])),
            operator.id,
        )


def test_execute_refuses_an_inactive_identity(db):
    from app.schemas.automation import ExecuteRequest

    disabled = _user(db, "gone", active=False)
    account = _account(db)
    host = _host(db, account, "i-1")
    _grant(db, disabled, host)
    script = _script(db, owner=disabled)

    with pytest.raises(PermissionDeniedError):
        AutomationService.execute(
            db,
            ExecuteRequest(script_id=script.id, target_scope=TargetScope(resource_ids=[host.id])),
            disabled.id,
        )


# --------------------------------------------------------------------------- #
# Execution history and output visibility
# --------------------------------------------------------------------------- #
def test_execution_history_and_logs_are_visible_only_to_the_requester_or_admin(db):
    requester = _user(db, "execution-owner")
    other = _user(db, "execution-reader")
    admin = _user(db, "execution-admin", UserRole.ADMIN.value)
    own = AutomationExecution(
        execution_id="auto-owned-execution",
        target_scope={"resource_ids": [1]},
        status="success",
        triggered_by=requester.id,
        created_by=requester.id,
        updated_by=requester.id,
    )
    foreign = AutomationExecution(
        execution_id="auto-foreign-execution",
        target_scope={"resource_ids": [2]},
        status="failed",
        triggered_by=other.id,
        created_by=other.id,
        updated_by=other.id,
    )
    db.add_all([own, foreign])
    db.flush()
    db.add(AutomationLog(
        execution_id=foreign.id,
        stream="stdout",
        content="private command output",
        created_by=other.id,
        updated_by=other.id,
    ))
    db.commit()

    requester_history = AutomationService.list_visible_executions(db, requester)
    assert [row.id for row in requester_history.items] == [own.id]
    assert AutomationService.get_visible_execution(db, own.id, requester).id == own.id
    with pytest.raises(AppException) as hidden:
        AutomationService.get_visible_execution(db, foreign.id, requester)
    assert hidden.value.status_code == 404

    admin_history = AutomationService.list_visible_executions(db, admin)
    assert {row.id for row in admin_history.items} == {own.id, foreign.id}
    assert AutomationService.get_visible_execution(db, foreign.id, admin).id == foreign.id


def test_execution_history_routes_do_not_leak_another_users_output(api_client, auth_header, db):
    role = Role(name="execution-viewer", code="execution-viewer")
    permission = Permission(
        name="automation execution view",
        code="automation_execution:view",
        resource="automation_execution",
        action="view",
    )
    role.permissions.append(permission)
    db.add(role)
    db.commit()
    owner = _user(db, "execution-api-owner", role.code)
    reader = _user(db, "execution-api-reader", role.code)
    admin = _user(db, "execution-api-admin", UserRole.ADMIN.value)
    own = AutomationExecution(
        execution_id="auto-api-owned-execution",
        target_scope={"resource_ids": [1]},
        status="success",
        triggered_by=reader.id,
        created_by=reader.id,
        updated_by=reader.id,
    )
    foreign = AutomationExecution(
        execution_id="auto-api-foreign-execution",
        target_scope={"resource_ids": [2]},
        status="failed",
        triggered_by=owner.id,
        created_by=owner.id,
        updated_by=owner.id,
    )
    db.add_all([own, foreign])
    db.flush()
    db.add(AutomationLog(
        execution_id=foreign.id,
        stream="stdout",
        content="private command output",
        created_by=owner.id,
        updated_by=owner.id,
    ))
    db.commit()

    own_history = api_client.get("/api/automation/executions", headers=auth_header(reader))
    assert own_history.status_code == 200, own_history.text[:200]
    assert [item["id"] for item in own_history.json()["data"]["items"]] == [own.id]

    hidden_logs = api_client.get(
        f"/api/automation/executions/{foreign.id}/logs", headers=auth_header(reader)
    )
    assert hidden_logs.status_code == 404, hidden_logs.text[:200]

    admin_history = api_client.get("/api/automation/executions", headers=auth_header(admin))
    assert admin_history.status_code == 200, admin_history.text[:200]
    assert {item["id"] for item in admin_history.json()["data"]["items"]} == {own.id, foreign.id}


# --------------------------------------------------------------------------- #
# Approval: separation of duties
# --------------------------------------------------------------------------- #
def _pending_execution(db, requester: User, script: AutomationScript, host: CloudResource) -> AutomationExecution:
    execution = AutomationExecution(
        execution_id="auto-test-0001",
        script_id=script.id,
        triggered_by=requester.id,
        trigger_type="manual",
        target_scope={"resource_ids": [host.id]},
        resolved_targets=[{"id": host.id}],
        status="pending_approval",
        approval_status="pending",
        created_by=requester.id,
        updated_by=requester.id,
    )
    db.add(execution)
    db.commit()
    db.refresh(execution)
    AutomationService._record_approval_snapshot(db, execution, script, [host], 60)
    db.commit()
    return execution


def test_requester_cannot_approve_their_own_execution(db):
    requester = _user(db, "requester")
    account = _account(db)
    host = _host(db, account, "i-1")
    _grant(db, requester, host)
    execution = _pending_execution(db, requester, _script(db, "high", owner=requester), host)

    with pytest.raises(PermissionDeniedError):
        AutomationService.approve(db, execution.id, True, requester.id)


def test_approval_is_refused_once_the_requester_loses_the_grant(db):
    """Authorization is re-evaluated at approval time, not only at request time."""
    requester = _user(db, "requester")
    approver = _user(db, "approver", UserRole.ADMIN.value)
    account = _account(db)
    host = _host(db, account, "i-1")
    execution = _pending_execution(db, requester, _script(db, "high", owner=requester), host)

    # No grant was ever issued to the requester (or it was revoked meanwhile).
    with pytest.raises(AppException):
        AutomationService.approve(db, execution.id, True, approver.id)

    db.refresh(execution)
    assert execution.approval_status == "pending"
    assert execution.status == "pending_approval"


def test_rejection_records_the_comment_and_does_not_execute(db):
    requester = _user(db, "requester")
    approver = _user(db, "approver", UserRole.ADMIN.value)
    account = _account(db)
    host = _host(db, account, "i-1")
    execution = _pending_execution(db, requester, _script(db, "high", owner=requester), host)

    row = AutomationService.approve(db, execution.id, False, approver.id, comment="风险过高")
    assert row.approval_status == "rejected"
    assert row.status == "rejected"
    assert row.error_message == "风险过高"
    assert row.approved_by == approver.id
    assert row.exit_code is None


def test_double_approval_is_refused(db):
    requester = _user(db, "requester")
    approver = _user(db, "approver", UserRole.ADMIN.value)
    account = _account(db)
    host = _host(db, account, "i-1")
    execution = _pending_execution(db, requester, _script(db, "high", owner=requester), host)
    AutomationService.approve(db, execution.id, False, approver.id, comment="no")

    with pytest.raises(AppException):
        AutomationService.approve(db, execution.id, True, approver.id)


def test_approved_execution_runs_as_the_requester(db, monkeypatch):
    """Approval hands off to the real executor, attributed to the requester.

    Previously an approved execution was written straight to ``failed``/127 with
    a note claiming no executor was wired — which pushed operators to downgrade
    a script's risk level to escape the approval queue entirely.
    """
    requester = _user(db, "requester")
    approver = _user(db, "approver", UserRole.ADMIN.value)
    account = _account(db)
    host = _host(db, account, "i-1")
    _grant(db, requester, host)
    execution = _pending_execution(db, requester, _script(db, "high", owner=requester), host)

    calls: list[dict] = []

    def _fake_exec(db_, row, script, targets, timeout_seconds, user_id):
        calls.append({"targets": [t.id for t in targets], "user_id": user_id})
        row.status = "success"
        row.exit_code = 0
        row.ended_at = row.started_at
        row.duration_ms = 1

    monkeypatch.setattr(AutomationService, "_execute_shell_over_ssh", staticmethod(_fake_exec))

    row = AutomationService.approve(db, execution.id, True, approver.id)

    assert calls == [{"targets": [host.id], "user_id": requester.id}]
    assert row.approval_status == "approved"
    assert row.approved_by == approver.id
    assert row.status == "success"
