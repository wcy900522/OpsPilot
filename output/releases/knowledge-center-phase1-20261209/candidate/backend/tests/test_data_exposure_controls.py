from __future__ import annotations

import base64
import json
import time
from unittest.mock import AsyncMock

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from app.core import ws_auth
from app.core.config import settings
from app.core.crypto import decrypt, encrypt
from app.core.security import hash_password
from app.middleware import operation_log
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudResourceOperation
from app.models.log_center import LogProviderConfig
from app.models.operations import OpsCommandLog, OpsResourceGrant
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User


def make_user(db, name, *permissions):
    role = Role(name=name, code=name)
    db.add(role)
    for code in permissions:
        permission = db.query(Permission).filter_by(code=code).one_or_none()
        if permission is None:
            resource, action = code.split(":", 1)
            permission = Permission(name=code, code=code, resource=resource, action=action)
        role.permissions.append(permission)
    user = User(username=name, role=name, password_hash="unused", is_active=True)
    db.add(user)
    db.flush()
    return user


def resources(db):
    visible = CloudAccount(name="first", cloud_type="aliyun", access_key="fixture-one", secret_key="fixture-two")
    hidden = CloudAccount(name="second", cloud_type="tencent", access_key="fixture-one", secret_key="fixture-two")
    db.add_all([visible, hidden])
    db.flush()
    rows = [CloudResource(account_id=a.id, cloud_type=a.cloud_type, resource_type="ECS", instance_id=a.name, status="Running") for a in (visible, hidden)]
    db.add_all(rows)
    db.flush()
    return rows


def test_log_readers_and_auditors_have_separate_scopes(api_client, db, auth_header):
    visible, hidden = resources(db)
    viewer = make_user(db, "log-viewer", "log:view", "cloud_resource:view")
    auditor = make_user(db, "scoped-auditor", "ops:audit_read")
    db.add(OpsResourceGrant(subject_type="user", subject_id=auditor.id, resource_id=visible.id, permission="audit"))
    db.add_all([OpsCommandLog(resource_id=resource.id, command=f"synthetic private text {resource.id}") for resource in (visible, hidden)])
    db.commit()

    for method, path in [("get", "audit"), ("get", "providers"), ("post", "search"), ("post", "tail")]:
        result = api_client.request(method, f"/api/log-center/{path}", headers=auth_header(viewer), json={"provider_id": 1})
        assert result.status_code == 403
    assert api_client.get("/api/cloud-resource-center/audit-views", headers=auth_header(viewer)).status_code == 403

    response = api_client.get("/api/log-center/audit", headers=auth_header(auditor))
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 1
    assert response.json()["data"]["items"][0]["resource_id"] == visible.id
    assert "synthetic private text" not in response.text


def test_log_endpoint_change_cannot_reuse_existing_secret(api_client, db, auth_header):
    manager = make_user(db, "log-manager", "log_provider:manage")
    admin = make_user(db, "admin")
    provider = LogProviderConfig(
        name="fixture", provider_type="loki", base_url="https://old.example.test",
        auth_type="bearer", token_encrypted=encrypt("previous-fixture-token"),
    )
    db.add(provider)
    db.commit()

    path = f"/api/log-center/providers/{provider.id}"
    change = {"base_url": "https://new.example.test"}
    assert api_client.put(path, headers=auth_header(manager), json=change).status_code == 403
    assert api_client.post(f"{path}/test", headers=auth_header(manager)).status_code == 403
    assert api_client.put(path, headers=auth_header(admin), json=change).status_code == 400
    db.refresh(provider)
    assert provider.base_url == "https://old.example.test"

    change["token"] = "replacement-fixture-token"
    updated = api_client.put(path, headers=auth_header(admin), json=change)
    assert updated.status_code == 200
    assert change["token"] not in updated.text
    db.refresh(provider)
    assert provider.base_url == "https://new.example.test"
    assert decrypt(provider.token_encrypted) == change["token"]


def test_inventory_dashboard_uses_resource_scope_without_shared_cache(api_client, db, auth_header, monkeypatch):
    from app.api import dashboard

    visible, hidden = resources(db)
    reader = make_user(db, "inventory-reader", "cloud_resource:view")
    db.add(OpsResourceGrant(subject_type="user", subject_id=reader.id, resource_id=visible.id, permission="view"))
    db.commit()

    def unexpected_shared_cache(*args):
        raise AssertionError("scoped readers must never receive global cache entries")

    monkeypatch.setattr(dashboard, "cached_aggregate", unexpected_shared_cache)
    auth = auth_header(reader)
    summary = api_client.get("/api/dashboard/summary", headers=auth).json()["data"]
    assert summary["total_resources"] == 1 and summary["account_count"] == 1
    distribution = api_client.get("/api/dashboard/cloud", headers=auth).json()["data"]
    assert {item["cloud_type"] for item in distribution} == {visible.cloud_type}
    assert all(item["cloud_type"] != hidden.cloud_type for item in distribution)


def test_dashboard_activity_uses_source_permissions_and_omits_error_details(api_client, db, auth_header):
    visible, hidden = resources(db)
    reader = make_user(db, "activity-reader", "dashboard:view", "cloud_resource:view")
    dashboard_only = make_user(db, "dashboard-only", "dashboard:view")
    db.add(OpsResourceGrant(subject_type="user", subject_id=reader.id, resource_id=visible.id, permission="view"))
    operations = [
        CloudResourceOperation(resource_id=resource.id, operation="start", status="failed", error_message="private diagnostic")
        for resource in (visible, hidden)
    ]
    db.add_all(operations)
    db.commit()

    path = "/api/dashboard/activity-feed"
    response = api_client.get(path, headers=auth_header(reader))
    assert response.status_code == 200
    assert [item["source_id"] for item in response.json()["data"]["items"]] == [operations[0].id]
    assert "private diagnostic" not in response.text
    assert api_client.get(path, headers=auth_header(dashboard_only)).json()["data"]["items"] == []


def test_finops_download_has_own_permission_scope_and_safe_audit(api_client, db, auth_header, monkeypatch):
    from app.api import finops

    reader = make_user(db, "cost-reader", "finops:cost_read")
    exporter = make_user(db, "cost-exporter", "finops:cost_read", "finops:cost_export")
    db.commit()
    monkeypatch.setattr(finops, "_scope", lambda db, user: ({17}, set()))

    def scoped_lines(db, *, system_ids, **filters):
        assert system_ids == {17}
        return {"billing_cycle": "2026-11", "items": [{"resource_identifier": "synthetic-resource"}]}

    monkeypatch.setattr(finops.FinOpsService, "list_cost_line_items", scoped_lines)
    sink = AsyncMock()
    monkeypatch.setattr(operation_log, "_writer", sink)
    monkeypatch.setattr(settings, "operation_audit_enabled", True)
    path = "/api/finops/cost-line-items/export?product_name=private-filter"
    assert api_client.get(path, headers=auth_header(reader)).status_code == 403
    response = api_client.get(path, headers=auth_header(exporter))
    assert response.status_code == 200 and "synthetic-resource" in response.text
    assert "no-store" in response.headers["cache-control"]
    record = sink.submit.call_args.args[0]
    assert record["operation"] == "导出资源级账单"
    assert record["request_params"]["changes"][0]["after"] == {"row_count": 1, "scoped": True}
    assert "private-filter" not in json.dumps(record)
    assert "synthetic-resource" not in json.dumps(record)


def test_admin_mfa_and_network_policy_apply_to_tokens_and_refresh(api_client, db, session_factory, auth_header, monkeypatch, tmp_path):
    from app.api import auth, deps

    password = "Synthetic-password-a9"
    user = User(username="mfa-admin", password_hash=hash_password(password), role="admin", is_active=True)
    db.add(user)
    db.commit()
    old_token = auth_header(user)
    secret = b"abcdefghijklmnopqrst"
    path = tmp_path / "admin-factors.json"
    path.write_text(json.dumps({str(user.id): base64.b32encode(secret).decode()}))
    path.chmod(0o600)
    monkeypatch.setattr(settings, "admin_mfa_secrets_file", str(path))
    monkeypatch.setattr(settings, "admin_access_cidrs", "192.0.2.0/24")
    source = {"address": "192.0.2.10"}
    monkeypatch.setattr(auth, "client_ip", lambda request: source["address"])
    monkeypatch.setattr(deps, "client_ip", lambda request: source["address"])
    monkeypatch.setattr(ws_auth, "SessionLocal", session_factory)

    assert api_client.get("/api/auth/me", headers=old_token).status_code == 401
    payload = {"username": user.username, "password": password}
    challenge = api_client.post("/api/auth/login", json=payload)
    assert challenge.status_code == 403 and challenge.json()["data"]["reason"] == "admin_mfa_required"

    otp = TOTP(secret, 6, hashes.SHA1(), 30).generate(time.time()).decode()
    response = api_client.post("/api/auth/login", json={**payload, "otp": otp})
    assert response.status_code == 200
    token = response.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert api_client.get("/api/auth/me", headers=headers).status_code == 200
    assert api_client.post("/api/auth/login", json={**payload, "otp": otp}).status_code == 401
    assert ws_auth.authenticate_websocket_token(token, client_address="192.0.2.10") is not None

    source["address"] = "198.51.100.20"
    assert api_client.get("/api/auth/me", headers=headers).status_code == 401
    assert ws_auth.authenticate_websocket_token(token, client_address=source["address"]) is None
    source["address"] = "192.0.2.10"
    refreshed = api_client.post("/api/auth/refresh", headers=headers)
    assert refreshed.status_code == 200
    replacement = {"Authorization": f"Bearer {refreshed.json()['data']['access_token']}"}
    assert api_client.get("/api/auth/me", headers=replacement).status_code == 200
    replacement_factor = tmp_path / "replacement.json"
    replacement_factor.write_text(json.dumps({str(user.id): base64.b32encode(secret[::-1]).decode()}))
    replacement_factor.chmod(0o600)
    monkeypatch.setattr(settings, "admin_mfa_secrets_file", str(replacement_factor))
    assert api_client.get("/api/auth/me", headers=replacement).status_code == 401
