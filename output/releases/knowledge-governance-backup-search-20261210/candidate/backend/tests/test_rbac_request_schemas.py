"""HTTP regression tests for strict RBAC mutation request contracts."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock

from app.models.role import Role
from app.models.permission import Permission
from app.models.user import User
from app.middleware import operation_log as audit


@pytest.fixture
def rbac_admin(db):
    admin = User(
        username="rbac_schema_admin",
        password_hash="unused-test-hash",
        role="admin",
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def test_create_role_rejects_unknown_and_privileged_fields(api_client, auth_header, rbac_admin):
    headers = auth_header(rbac_admin)
    response = api_client.post(
        "/api/roles/",
        json={"name": "Operator", "code": "operator_custom", "is_builtin": True},
        headers=headers,
    )
    assert response.status_code == 422

    response = api_client.post(
        "/api/roles/",
        json={"name": "Operator", "code": "operator_custom", "unexpected": "value"},
        headers=headers,
    )
    assert response.status_code == 422


def test_update_role_cannot_change_code_or_builtin_flag(api_client, auth_header, rbac_admin, db):
    role = Role(name="Custom Role", code="custom_role", is_builtin=False)
    db.add(role)
    db.commit()
    db.refresh(role)

    response = api_client.put(
        f"/api/roles/{role.id}",
        json={"name": "Escalated", "code": "admin", "is_builtin": True},
        headers=auth_header(rbac_admin),
    )
    assert response.status_code == 422
    db.refresh(role)
    assert role.code == "custom_role"
    assert role.name == "Custom Role"


def test_role_permission_ids_require_json_integers(api_client, auth_header, rbac_admin, db):
    role = Role(name="Permission Target", code="permission_target", is_builtin=False)
    db.add(role)
    db.commit()
    db.refresh(role)

    response = api_client.put(
        f"/api/roles/{role.id}/permissions",
        json={"permission_ids": ["1"]},
        headers=auth_header(rbac_admin),
    )
    assert response.status_code == 422


def test_permission_create_validates_fields_and_rejects_extras(api_client, auth_header, rbac_admin):
    headers = auth_header(rbac_admin)
    response = api_client.post(
        "/api/permissions/",
        json={"name": "", "code": "custom:read"},
        headers=headers,
    )
    assert response.status_code == 422

    response = api_client.post(
        "/api/permissions/",
        json={"name": "Custom Read", "code": "custom:read", "is_admin": True},
        headers=headers,
    )
    assert response.status_code == 422


def test_valid_role_and_permission_payloads_remain_compatible(
    api_client, auth_header, rbac_admin, db
):
    headers = auth_header(rbac_admin)
    response = api_client.post(
        "/api/roles/",
        json={"name": " Operators ", "code": "operators_custom", "description": "Ops"},
        headers=headers,
    )
    assert response.status_code == 200
    role_id = response.json()["data"]["id"]

    response = api_client.put(
        f"/api/roles/{role_id}",
        json={"name": "Operators", "description": "Operations team"},
        headers=headers,
    )
    assert response.status_code == 200

    permission = Permission(name="Schema Test Read", code="schema-test:read")
    db.add(permission)
    db.commit()
    db.refresh(permission)
    response = api_client.put(
        f"/api/roles/{role_id}/permissions",
        json={"permission_ids": [permission.id]},
        headers=headers,
    )
    assert response.status_code == 200

    response = api_client.post(
        "/api/permissions/",
        json={"name": "Schema Test Write", "code": "schema-test:write", "resource": "schema-test", "action": "write", "scope": None, "description": "write access"},
        headers=headers,
    )
    assert response.status_code == 200


def test_role_mutation_records_allowlisted_before_after_snapshot(
    api_client, auth_header, rbac_admin, monkeypatch
):
    """A real privileged route, not only a synthetic ASGI app, supplies a diff."""
    sink = AsyncMock()
    monkeypatch.setattr(audit, "_writer", sink)
    monkeypatch.setattr(audit.settings, "operation_audit_enabled", True)
    response = api_client.post(
        "/api/roles/",
        json={"name": "Audited operators", "code": "audited_operators", "description": "Ops"},
        headers=auth_header(rbac_admin),
    )
    assert response.status_code == 200
    row = sink.submit.call_args.args[0]
    change = row["request_params"]["changes"][0]
    assert change == {
        "entity": "role",
        "entity_id": response.json()["data"]["id"],
        "before": None,
        "after": {
            "id": response.json()["data"]["id"],
            "name": "Audited operators",
            "code": "audited_operators",
            "description_configured": True,
            "is_builtin": False,
            "permission_ids": [],
        },
    }


def test_missing_token_still_gets_401_for_invalid_rbac_body(api_client):
    response = api_client.post("/api/roles/", json={"is_builtin": True})
    assert response.status_code == 401
