"""Phase 0 contracts missing from the August hardening test baseline."""
from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

import jwt
import pytest
from redis.exceptions import ConnectionError, TimeoutError
from starlette.responses import Response

from app.api import users
from app.core.config import Settings, settings
from app.core.exceptions import AuthError
from app.core.password_policy import validate_password_strength
from app.core.security import create_access_token, decode_access_token
from app.models.operations import OpsResourceGrant
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.schemas.user import UserPasswordReset
from app.services import auth_security_service as security
from app.services.rbac_service import RBACService


def make_user(db, name="operator", role="operator"):
    user = User(username=name, password_hash="unused-test-hash", role=role, is_active=True)
    db.add(user)
    db.commit()
    return user


def test_secure_defaults():
    assert Settings.model_fields["auth_security_fail_open"].default is False
    assert Settings.model_fields["trusted_proxy_cidrs"].default == ""
    assert Settings.model_fields["kubernetes_api_allowed_targets"].default == ""


def test_protected_runtime_requires_kubernetes_api_allowlist(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "kubernetes_api_allowed_targets", "")
    with pytest.raises(RuntimeError, match="KUBERNETES_API_ALLOWED_TARGETS"):
        settings.validate_runtime_security()


def test_legacy_ttl_override_cannot_issue_a_long_token(monkeypatch):
    monkeypatch.setattr(settings, "jwt_access_token_expire_minutes", 720)
    for token in (create_access_token(1), create_access_token(1, expires_minutes=720)):
        payload = decode_access_token(token)
        assert payload["exp"] - payload["iat"] == 3600


@pytest.mark.parametrize("field", ["iat", "jti", "sub", "exp", "type"])
def test_required_token_claims_cannot_be_missing(field):
    payload = decode_access_token(create_access_token(1))
    payload.pop(field)
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(token)


def test_extra_claims_cannot_override_security_fields():
    with pytest.raises(ValueError):
        create_access_token(1, extra_claims={"jti": "shared"})


@pytest.mark.parametrize("env", ["production", "staging", "unknown"])
def test_protected_environment_never_fails_open(monkeypatch, env):
    monkeypatch.setattr(settings, "app_env", env)
    monkeypatch.setattr(settings, "auth_security_fail_open", True)
    monkeypatch.setattr(security, "get_redis", lambda: None)
    with pytest.raises(AuthError):
        security.assert_token_active(decode_access_token(create_access_token(1)))


@pytest.mark.parametrize("error", [ConnectionError, TimeoutError])
@pytest.mark.parametrize("operation", ["assert_login_allowed", "register_login_failure", "clear_login_failures", "revoke_user_tokens", "revoke_token", "assert_token_active", "consume_token"])
def test_redis_command_failures_are_fail_closed(monkeypatch, error, operation):
    class BrokenRedis:
        def __getattr__(self, _name):
            def fail(*_args, **_kwargs):
                raise error("simulated test outage")
            return fail

    monkeypatch.setattr(settings, "auth_security_fail_open", False)
    monkeypatch.setattr(security, "get_redis", lambda: BrokenRedis())
    argument = "operator" if "login" in operation else (
        1 if operation == "revoke_user_tokens" else decode_access_token(create_access_token(1))
    )
    with pytest.raises(AuthError):
        getattr(security, operation)(argument)


def test_progressive_backoff_and_window_recovery(security_redis, monkeypatch):
    monkeypatch.setattr(settings, "login_max_failures", 1)
    monkeypatch.setattr(settings, "login_lockout_seconds", 30)
    for delay in (1, 2, 5, 10, 30, 30):
        security.register_login_failure("operator", "198.51.100.5")
        key = security._LOCK_KEY.format(scope="user", principal="operator")
        assert security_redis.ttl(key) in (delay, delay - 1)
        with pytest.raises(AuthError):
            security.assert_login_allowed("operator", "198.51.100.5")
    fail_key = security._FAIL_KEY.format(scope="user", principal="operator")
    security_redis.expire(fail_key, 1)
    security_redis.expire(key, 1)
    if hasattr(security_redis, "advance"):
        security_redis.advance(2)
    else:
        time.sleep(1.1)
    security.assert_login_allowed("operator", "198.51.100.6")


def test_success_with_own_account_cannot_clear_an_ip_attack(security_redis):
    ip = "198.51.100.5"
    for index in range(settings.login_max_failures - 1):
        security.register_login_failure(f"victim{index}", ip)
    security.clear_login_failures("attackers-own-account", ip)
    security.register_login_failure("another-victim", ip)
    with pytest.raises(AuthError):
        security.assert_login_allowed("next-victim", ip)


def test_refresh_token_consumption_has_only_one_winner(security_redis):
    payload = decode_access_token(create_access_token(1))
    def consume(_):
        try:
            security.consume_token(payload)
            return True
        except AuthError:
            return False

    with ThreadPoolExecutor(max_workers=8) as executor:
        assert sum(executor.map(consume, range(8))) == 1


def test_revocation_marker_outlives_fractional_expiry(security_redis, monkeypatch):
    monkeypatch.setattr(security.time, "time", lambda: 1000.9)
    security.revoke_token({"sub": "1", "jti": "fractional", "exp": 1001})
    assert security_redis.ttl(security._REVOKED_KEY.format(jti="fractional")) == 1


@pytest.mark.parametrize("password", ["9xK!qwertyZ", "Ab1!2345678", "A1!" + "a" * 70])
def test_password_byte_boundaries_are_enforced(password):
    with pytest.raises(ValueError):
        validate_password_strength(password)


def test_permissions_have_dedicated_user_guards():
    import inspect
    expected = {
        users.reset_user_password: "reset_password",
        users.set_user_role: "assign_role",
        users.set_user_status: "disable",
    }
    for endpoint, action in expected.items():
        guard = inspect.signature(endpoint).parameters["current_user"].default.dependency
        assert guard.rbac["action"] == action


def test_failed_revocation_prevents_password_reset(db, monkeypatch):
    admin = make_user(db, "admin", "admin")
    target = make_user(db)
    def unavailable(_user_id):
        raise AuthError("test outage")
    monkeypatch.setattr(security, "revoke_user_tokens", unavailable)
    with pytest.raises(AuthError):
        asyncio.run(users.reset_user_password(target.id, UserPasswordReset(), Response(), db, admin))
    db.refresh(target)
    assert target.password_hash == "unused-test-hash"


@pytest.mark.parametrize("replace", [False, True])
def test_role_permission_revocation_retires_member_tokens(db, security_redis, replace):
    permission = Permission(name="test-read", code="resource:read", resource="resource", action="read")
    role = Role(name="custom", code="custom", permissions=[permission], is_builtin=False)
    db.add(role)
    db.commit()
    member = make_user(db, "member", "custom")
    other = make_user(db, "other", "viewer")
    old = decode_access_token(create_access_token(member.id))
    untouched = decode_access_token(create_access_token(other.id))
    if replace:
        RBACService.set_role_permissions(db, role.id, [])
    else:
        RBACService.remove_permission_from_role(db, role.id, permission.id)
    with pytest.raises(AuthError):
        security.assert_token_active(old)
    security.assert_token_active(untouched)


def test_profile_permission_cannot_disable_users(api_client, auth_header, db):
    permission = Permission(name="profile", code="user:update", resource="user", action="update")
    role = Role(name="helpdesk", code="helpdesk", permissions=[permission])
    db.add(role)
    actor = make_user(db, "desk", "helpdesk")
    target = make_user(db, "target", "viewer")
    headers = auth_header(actor)
    assert api_client.put(f"/api/users/{target.id}", json={"status": "inactive"}, headers=headers).status_code == 403
    assert api_client.put(f"/api/users/{target.id}/status", json={"status": "inactive"}, headers=headers).status_code == 403
    assert api_client.put(f"/api/users/{target.id}", json={"full_name": "Updated"}, headers=headers).status_code == 200


def test_disable_permission_works_without_profile_permission(api_client, auth_header, db):
    permission = Permission(name="disable", code="user:disable", resource="user", action="disable")
    role = Role(name="account-ops", code="account-ops", permissions=[permission])
    db.add(role)
    actor = make_user(db, "desk", "account-ops")
    target = make_user(db, "target", "viewer")
    old = auth_header(target)
    assert api_client.put(f"/api/users/{target.id}/status", json={"status": "inactive"}, headers=auth_header(actor)).status_code == 200
    assert api_client.get("/api/auth/me", headers=old).status_code == 401


@pytest.mark.parametrize("subject_type", ["user", "role"])
def test_resource_grant_removal_revokes_subject_tokens(api_client, auth_header, db, subject_type):
    from test_automation_authorization import _account, _host

    admin = make_user(db, "admin", "admin")
    role = Role(name="resource-readers", code="resource-readers")
    db.add(role)
    db.commit()
    target = make_user(db, "target", role.code)
    host = _host(db, _account(db), "test-host")
    grant = OpsResourceGrant(subject_type=subject_type, subject_id=target.id if subject_type == "user" else role.id, resource_id=host.id, permission="execute", status="active")
    db.add(grant)
    db.commit()
    old = auth_header(target)
    assert api_client.delete(f"/api/ops/permissions/{grant.id}", headers=auth_header(admin)).status_code == 200
    assert api_client.get("/api/auth/me", headers=old).status_code == 401


def test_real_redis_reconnect_keeps_revocations(security_redis):
    if not hasattr(security_redis, "connection_pool"):
        pytest.skip("requires real Redis")
    payload = decode_access_token(create_access_token(1))
    security.revoke_token(payload)
    security_redis.connection_pool.disconnect()
    assert security_redis.ping()
    with pytest.raises(AuthError):
        security.assert_token_active(payload)
