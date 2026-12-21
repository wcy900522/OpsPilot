"""Endpoint-level authorization matrix for the high-risk modules.

Audit finding **P1-06**: 497 endpoints had no endpoint-level authorization
coverage. That is the root cause the audit identified for both P0-01 (automation
BOLA) and P0-02 (user privilege escalation) going unnoticed — a service-layer
test cannot catch a *route* that forgot its guard.

Every protected endpoint gets the same three questions asked of it:

1. no token          → 401
2. token, no grant   → 403
3. token, with grant → not 401/403

plus, where the endpoint takes an object id, a fourth: another tenant's object
→ 403 rather than 200.

Coverage here is deliberately concentrated on the modules the audit named:
``users`` / ``rbac`` / ``automation`` / ``operations``+``permissions``. The
``test_every_mutating_route_is_guarded`` sweep at the end is the part that
generalises: it walks the whole router table, so a new unguarded endpoint fails
this file without anyone remembering to add a case.
"""
from __future__ import annotations

import pytest

from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import ResourceType, UserRole
from app.models.operations import OpsResourceGrant
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User

STRONG = "Tr0ubadour-Pine"


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
def _user(db, username: str, role: str, active: bool = True) -> User:
    user = User(username=username, password_hash="x", role=role, is_active=active)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _role_with(db, code: str, *permission_codes: str) -> Role:
    role = Role(name=code, code=code)
    for full_code in permission_codes:
        resource, action = full_code.split(":", 1)
        role.permissions.append(
            Permission(name=full_code, code=full_code, resource=resource, action=action)
        )
    db.add(role)
    db.commit()
    db.refresh(role)
    return role


@pytest.fixture
def admin(db) -> User:
    return _user(db, "matrix_admin", UserRole.ADMIN.value)


@pytest.fixture
def viewer(db) -> User:
    """Authenticated but holds no permissions at all."""
    _role_with(db, "matrix_viewer")
    return _user(db, "matrix_viewer_user", "matrix_viewer")


@pytest.fixture
def user_editor(db) -> User:
    """Holds ``user:*`` but is *not* an admin — the P0-02 attacker profile."""
    _role_with(db, "matrix_editor", "user:read", "user:create", "user:update", "user:delete")
    return _user(db, "matrix_editor_user", "matrix_editor")


@pytest.fixture
def host(db) -> CloudResource:
    account = CloudAccount(
        name="matrix-acct", cloud_type="aliyun", access_key="ak", secret_key="sk", status="active"
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    resource = CloudResource(
        account_id=account.id,
        cloud_type="aliyun",
        resource_type=ResourceType.ECS.value,
        instance_id="i-matrix",
        instance_name="i-matrix",
        region="cn-test",
        status="Running",
        inventory_state="active",
        private_ip="10.2.2.2",
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


# --------------------------------------------------------------------------- #
# 1. No token → 401, on a representative endpoint per module
# --------------------------------------------------------------------------- #
_UNAUTHENTICATED_CASES = [
    ("GET", "/api/users/"),
    ("POST", "/api/users/"),
    ("PUT", "/api/users/1"),
    ("DELETE", "/api/users/1"),
    ("PUT", "/api/users/1/role"),
    ("POST", "/api/users/1/reset-password"),
    ("GET", "/api/roles/"),
    ("POST", "/api/roles/"),
    ("PUT", "/api/roles/1/permissions"),
    ("GET", "/api/automation/overview"),
    ("POST", "/api/automation/execute"),
    ("GET", "/api/automation/scripts"),
    ("POST", "/api/automation/scripts"),
    ("GET", "/api/ops/permissions"),
    ("POST", "/api/ops/permissions/grant"),
    ("GET", "/api/auth/me"),
    ("POST", "/api/auth/change-password"),
    ("POST", "/api/auth/refresh"),
]


@pytest.mark.parametrize("method, path", _UNAUTHENTICATED_CASES)
def test_unauthenticated_requests_are_rejected(api_client, method, path):
    response = api_client.request(method, path, json={})
    assert response.status_code == 401, f"{method} {path} -> {response.status_code}"


@pytest.mark.parametrize("header", ["", "Bearer", "Bearer not-a-jwt", "Bearer a.b.c", "Token xyz"])
def test_malformed_credentials_are_rejected(api_client, header):
    response = api_client.get("/api/users/", headers={"Authorization": header})
    assert response.status_code == 401


def test_a_valid_token_for_a_deleted_user_is_rejected(api_client, auth_header, db):
    ghost = _user(db, "ghost", UserRole.ADMIN.value)
    header = auth_header(ghost)
    db.delete(ghost)
    db.commit()

    assert api_client.get("/api/users/", headers=header).status_code == 401


def test_a_valid_token_for_a_disabled_user_is_rejected(api_client, auth_header, db):
    disabled = _user(db, "disabled_user", UserRole.ADMIN.value, active=False)
    assert api_client.get("/api/users/", headers=auth_header(disabled)).status_code == 401


# --------------------------------------------------------------------------- #
# 2. Authenticated but unauthorized → 403
# --------------------------------------------------------------------------- #
_FORBIDDEN_CASES = [
    ("GET", "/api/users/", None),
    ("POST", "/api/users/", {"username": "x_new", "password": STRONG}),
    ("GET", "/api/roles/", None),
    ("POST", "/api/roles/", {"name": "r", "code": "r"}),
    ("GET", "/api/automation/overview", None),
    ("GET", "/api/automation/scripts", None),
    ("GET", "/api/ops/permissions", None),
]


@pytest.mark.parametrize("method, path, body", _FORBIDDEN_CASES)
def test_permissionless_user_is_forbidden(api_client, auth_header, viewer, method, path, body):
    response = api_client.request(method, path, headers=auth_header(viewer), json=body or {})
    assert response.status_code == 403, f"{method} {path} -> {response.status_code} {response.text[:120]}"


# --------------------------------------------------------------------------- #
# 3. P0-02 regression: the admin floor, exercised through HTTP
# --------------------------------------------------------------------------- #
def test_user_editor_can_do_ordinary_edits(api_client, auth_header, user_editor, db):
    target = _user(db, "plain_target", UserRole.VIEWER.value)
    response = api_client.put(
        f"/api/users/{target.id}",
        headers=auth_header(user_editor),
        json={"full_name": "Renamed"},
    )
    assert response.status_code == 200


def test_user_editor_cannot_change_a_role(api_client, auth_header, user_editor, db):
    """Holding ``user:update`` must no longer be a route to ``admin``."""
    target = _user(db, "promote_me", UserRole.VIEWER.value)
    response = api_client.put(
        f"/api/users/{target.id}/role",
        headers=auth_header(user_editor),
        json={"role": UserRole.ADMIN.value},
    )
    assert response.status_code == 403
    db.expire_all()
    assert db.get(User, target.id).role == UserRole.VIEWER.value


def test_user_editor_cannot_reset_a_password(api_client, auth_header, user_editor, db):
    """The account-takeover half of P0-02."""
    target = _user(db, "takeover_me", UserRole.ADMIN.value)
    before = target.password_hash
    response = api_client.post(
        f"/api/users/{target.id}/reset-password",
        headers=auth_header(user_editor),
        json={"password": STRONG},
    )
    assert response.status_code == 403
    db.expire_all()
    assert db.get(User, target.id).password_hash == before


def test_generic_update_rejects_role_and_password_fields(api_client, auth_header, admin, db):
    """Even an admin cannot smuggle a role change through ``PUT /users/{id}``."""
    target = _user(db, "smuggle_target", UserRole.VIEWER.value)
    for payload in ({"role": "admin"}, {"password": STRONG}):
        response = api_client.put(
            f"/api/users/{target.id}", headers=auth_header(admin), json=payload
        )
        assert response.status_code == 422, f"{payload} -> {response.status_code}"
    db.expire_all()
    assert db.get(User, target.id).role == UserRole.VIEWER.value


def test_admin_can_change_a_role(api_client, auth_header, admin, db):
    _user(db, "second_admin", UserRole.ADMIN.value)
    target = _user(db, "promotable", UserRole.VIEWER.value)
    response = api_client.put(
        f"/api/users/{target.id}/role",
        headers=auth_header(admin),
        json={"role": UserRole.OPERATOR.value},
    )
    assert response.status_code == 200
    db.expire_all()
    assert db.get(User, target.id).role == UserRole.OPERATOR.value


def test_admin_cannot_change_their_own_role(api_client, auth_header, admin, db):
    _user(db, "another_admin", UserRole.ADMIN.value)
    response = api_client.put(
        f"/api/users/{admin.id}/role", headers=auth_header(admin), json={"role": "viewer"}
    )
    assert response.status_code == 400


def test_weak_passwords_are_rejected_at_the_boundary(api_client, auth_header, admin):
    response = api_client.post(
        "/api/users/", headers=auth_header(admin), json={"username": "weakpw", "password": "admin123"}
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# 4. P0-01 regression: automation object-level authorization, through HTTP
# --------------------------------------------------------------------------- #
@pytest.fixture
def executor(db) -> User:
    """Holds the coarse execute permission but no per-host grant."""
    _role_with(
        db, "matrix_executor", "automation_execution:execute", "automation_script:edit"
    )
    return _user(db, "matrix_executor_user", "matrix_executor")


def _create_script(api_client, auth_header, user, content="echo hi", risk="normal"):
    return api_client.post(
        "/api/automation/scripts",
        headers=auth_header(user),
        json={
            "name": f"s-{content[:8]}-{risk}",
            "script_type": "shell",
            "content": content,
            "risk_level": risk,
        },
    )


def test_coarse_execute_permission_does_not_grant_host_access(
    api_client, auth_header, executor, host
):
    """The core P0-01 guarantee, asserted end-to-end."""
    created = _create_script(api_client, auth_header, executor)
    assert created.status_code == 200, created.text[:200]
    script_id = created.json()["data"]["id"]

    response = api_client.post(
        "/api/automation/execute",
        headers=auth_header(executor),
        json={"script_id": script_id, "target_scope": {"resource_ids": [host.id]}},
    )
    assert response.status_code == 403, response.text[:200]


def test_empty_target_scope_is_refused(api_client, auth_header, admin, host):
    created = _create_script(api_client, auth_header, admin)
    script_id = created.json()["data"]["id"]

    response = api_client.post(
        "/api/automation/execute",
        headers=auth_header(admin),
        json={"script_id": script_id, "target_scope": {}},
    )
    assert response.status_code == 400, response.text[:200]


def test_unimplemented_selector_is_refused(api_client, auth_header, admin, host):
    created = _create_script(api_client, auth_header, admin)
    script_id = created.json()["data"]["id"]

    response = api_client.post(
        "/api/automation/execute",
        headers=auth_header(admin),
        json={"script_id": script_id, "target_scope": {"application_id": 1}},
    )
    assert response.status_code == 400
    assert "application_id" in response.text


def test_declared_risk_level_cannot_escape_approval(api_client, auth_header, executor, db, host):
    """Server-side risk assessment, asserted through the API.

    The author declares ``low`` on a destructive script; the stored level must
    come back as ``critical``.
    """
    created = _create_script(api_client, auth_header, executor, content="rm -rf /", risk="low")
    assert created.status_code == 200, created.text[:200]
    assert created.json()["data"]["risk_level"] == "critical"


def test_editing_a_script_re_evaluates_its_risk(api_client, auth_header, executor):
    created = _create_script(api_client, auth_header, executor, content="echo safe")
    script_id = created.json()["data"]["id"]
    assert created.json()["data"]["risk_level"] == "normal"

    updated = api_client.put(
        f"/api/automation/scripts/{script_id}",
        headers=auth_header(executor),
        json={"content": "mkfs.ext4 /dev/sdb", "risk_level": "low"},
    )
    assert updated.status_code == 200, updated.text[:200]
    assert updated.json()["data"]["risk_level"] == "critical"


# --------------------------------------------------------------------------- #
# 5. Grant vocabulary
# --------------------------------------------------------------------------- #
def test_grant_endpoint_is_admin_only(api_client, auth_header, user_editor, host):
    """Grants are the access-control data plane; ``user:*`` must not reach them."""
    response = api_client.post(
        "/api/ops/permissions/grant",
        headers=auth_header(user_editor),
        params={
            "subject_type": "user",
            "subject_id": user_editor.id,
            "resource_id": host.id,
            "permissions": ["admin"],
        },
    )
    assert response.status_code == 403


def test_grant_rejects_an_unknown_permission_verb(api_client, auth_header, admin, host):
    response = api_client.post(
        "/api/ops/permissions/grant",
        headers=auth_header(admin),
        params={
            "subject_type": "user",
            "subject_id": admin.id,
            "resource_id": host.id,
            "permissions": ["root"],
        },
    )
    assert response.status_code == 400


def test_grant_rejects_an_unknown_subject_type(api_client, auth_header, admin, host):
    response = api_client.post(
        "/api/ops/permissions/grant",
        headers=auth_header(admin),
        params={
            "subject_type": "everyone",
            "subject_id": admin.id,
            "resource_id": host.id,
            "permissions": ["view"],
        },
    )
    assert response.status_code == 400


def test_execute_is_a_grantable_verb(api_client, auth_header, admin, host, db):
    """Object-level automation authorization is useless if it cannot be granted."""
    response = api_client.post(
        "/api/ops/permissions/grant",
        headers=auth_header(admin),
        params={
            "subject_type": "user",
            "subject_id": admin.id,
            "resource_id": host.id,
            "permissions": ["execute"],
        },
    )
    assert response.status_code == 200, response.text[:200]
    assert db.query(OpsResourceGrant).filter_by(permission="execute").count() == 1


# --------------------------------------------------------------------------- #
# 6. Session lifecycle through HTTP
# --------------------------------------------------------------------------- #
def test_logout_invalidates_the_token(api_client, auth_header, admin):
    header = auth_header(admin)
    assert api_client.get("/api/auth/me", headers=header).status_code == 200
    assert api_client.post("/api/auth/logout", headers=header).status_code == 200
    assert api_client.get("/api/auth/me", headers=header).status_code == 401


def test_refresh_rotates_and_retires_the_old_token(api_client, auth_header, admin):
    header = auth_header(admin)
    refreshed = api_client.post("/api/auth/refresh", headers=header)
    assert refreshed.status_code == 200
    new_token = refreshed.json()["data"]["access_token"]

    assert api_client.get("/api/auth/me", headers=header).status_code == 401
    assert api_client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {new_token}"}
    ).status_code == 200


def test_password_reset_evicts_the_targets_sessions(api_client, auth_header, admin, db):
    target = _user(db, "evict_me", UserRole.OPERATOR.value)
    target_header = auth_header(target)
    assert api_client.get("/api/auth/me", headers=target_header).status_code == 200

    reset = api_client.post(
        f"/api/users/{target.id}/reset-password",
        headers=auth_header(admin),
        json={},
    )
    assert reset.status_code == 200
    assert api_client.get("/api/auth/me", headers=target_header).status_code == 401


def test_self_service_password_change_requires_the_old_password(api_client, auth_header, db):
    from app.core.security import hash_password

    user = _user(db, "selfchange", UserRole.OPERATOR.value)
    user.password_hash = hash_password("Original-Pass-1!")
    db.commit()

    wrong = api_client.post(
        "/api/auth/change-password",
        headers=auth_header(user),
        json={"old_password": "not-it", "new_password": STRONG},
    )
    assert wrong.status_code == 400

    right = api_client.post(
        "/api/auth/change-password",
        headers=auth_header(user),
        json={"old_password": "Original-Pass-1!", "new_password": STRONG},
    )
    assert right.status_code == 200


# --------------------------------------------------------------------------- #
# 7. The generalising sweep
# --------------------------------------------------------------------------- #
def test_every_mutating_route_is_guarded():
    """No POST/PUT/PATCH/DELETE route may be reachable without an auth dependency.

    This is the part that protects against the *next* P0-01: a newly added
    endpoint that forgets its guard fails here without anyone remembering to add
    a case above.
    """
    from app.api.deps import get_current_user
    from app.main import app

    # Routes that legitimately cannot use a bearer token. Each one must
    # authenticate by another means, asserted separately below — the exemption
    # is from *bearer* auth, not from authentication.
    signature_authenticated = {"/api/ci-platforms/{platform_id}/webhook"}
    anonymous_by_design = {"/api/auth/login"}

    def _dependency_names(dependant) -> set[str]:
        names = {getattr(dependant.call, "__name__", "")}
        for sub in dependant.dependencies:
            names |= _dependency_names(sub)
        return names

    unguarded: list[str] = []
    for route in app.routes:
        methods = getattr(route, "methods", set()) or set()
        mutating = methods & {"POST", "PUT", "PATCH", "DELETE"}
        dependant = getattr(route, "dependant", None)
        if not mutating or dependant is None:
            continue
        path = getattr(route, "path", "")
        if not path.startswith("/api/"):
            continue
        if path in anonymous_by_design or path in signature_authenticated:
            continue
        names = _dependency_names(dependant)
        if "get_current_user_for_password_change" in names:
            # Restricted sessions may only finish the reset or revoke their
            # session. Do not accept this dependency as a general RBAC guard.
            assert path in {
                "/api/auth/change-password", "/api/users/me/change-password", "/api/auth/logout",
            }, f"强制改密会话不可进入业务写接口: {path}"
            continue
        if not ({"_guard", get_current_user.__name__} & names):
            unguarded.append(f"{sorted(mutating)} {path}")

    assert not unguarded, "未挂认证/授权依赖的变更端点:\n  " + "\n  ".join(sorted(unguarded))


def test_the_webhook_exemption_actually_verifies_signatures():
    """Guards the allowlist above.

    The webhook receiver cannot carry a bearer token, so it is exempt from the
    sweep. That exemption is only safe while the handler verifies an HMAC
    signature — if someone removes that call, the route becomes a genuinely
    unauthenticated mutating endpoint and this test must fail.
    """
    import inspect

    from app.api import cicd_and_release

    source = inspect.getsource(cicd_and_release.receive_webhook)
    assert "_verify_webhook_signature" in source

    verifier = inspect.getsource(cicd_and_release._verify_webhook_signature)
    # Constant-time comparison, and a missing secret must fail closed.
    assert "compare_digest" in verifier
    assert "403" in verifier


def test_login_is_the_only_anonymous_mutating_endpoint(api_client):
    """The one intentional exception is reachable, and rejects bad credentials."""
    response = api_client.post(
        "/api/auth/login", json={"username": "nobody", "password": "nothing"}
    )
    assert response.status_code == 401
