"""Regression coverage for the authentication hardening work.

Locks in four properties that a stateless-JWT-only design did not have:

1. failed logins are rate limited per username *and* per client IP;
2. ``/auth/logout`` actually invalidates the presented token;
3. a password/role/status change invalidates every token issued earlier;
4. tokens are short-lived and carry a ``jti`` so (2) is possible at all.
"""
from __future__ import annotations

import time

import pytest
from fake_redis import FakeRedis

from app.core import password_policy
from app.core.config import settings
from app.core.exceptions import AuthError
from app.core.security import create_access_token, decode_access_token
from app.services import auth_security_service


@pytest.fixture
def fake_redis(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(auth_security_service, "get_redis", lambda: client)
    return client


@pytest.fixture
def no_redis(monkeypatch):
    monkeypatch.setattr(auth_security_service, "get_redis", lambda: None)


# --------------------------------------------------------------------------- #
# Token shape
# --------------------------------------------------------------------------- #
def test_token_carries_jti_and_iat():
    payload = decode_access_token(create_access_token(7))
    assert payload["jti"]
    assert payload["iat"] <= int(time.time()) + 1
    assert payload["sub"] == "7"


def test_token_lifetime_default_is_bounded():
    """A 12h token was the original finding; the shipped default must be short.

    Asserted against the field default rather than the resolved value, so a
    developer's local ``.env`` cannot make the regression test pass or fail.
    """
    from app.core.config import Settings

    assert Settings.model_fields["jwt_access_token_expire_minutes"].default <= 60


# --------------------------------------------------------------------------- #
# Brute-force lockout
# --------------------------------------------------------------------------- #
def test_lockout_after_threshold_failures(fake_redis):
    for _ in range(settings.login_max_failures):
        auth_security_service.assert_login_allowed("alice", "10.0.0.1")
        auth_security_service.register_login_failure("alice", "10.0.0.1")

    with pytest.raises(AuthError):
        auth_security_service.assert_login_allowed("alice", "10.0.0.1")


@pytest.mark.parametrize(
    ("username", "client_ip", "expected_scope"),
    [
        ("sensitive-account-name", None, "user"),
        ("account-1", "198.51.100.77", "ip"),
    ],
)
def test_login_threshold_emits_one_redacted_security_alert(
    fake_redis, caplog, username, client_ip, expected_scope
):
    caplog.set_level("WARNING", logger="security.alert")

    for attempt in range(settings.login_max_failures + 2):
        principal = f"{username}-{attempt}" if expected_scope == "ip" else username
        auth_security_service.register_login_failure(principal, client_ip)

    events = [
        record.getMessage()
        for record in caplog.records
        if record.name == "security.alert"
        and "security_alert=login_bruteforce_threshold" in record.getMessage()
    ]
    assert len(events) == 1
    assert f"scope={expected_scope}" in events[0]
    assert f"failures={settings.login_max_failures}" in events[0]
    assert username not in events[0]
    if client_ip:
        assert client_ip not in events[0]


def test_lockout_expires(fake_redis):
    for _ in range(settings.login_max_failures):
        auth_security_service.register_login_failure("alice", "10.0.0.1")
    with pytest.raises(AuthError):
        auth_security_service.assert_login_allowed("alice", "10.0.0.1")

    fake_redis.advance(settings.login_lockout_seconds + 1)
    auth_security_service.assert_login_allowed("alice", "10.0.0.1")


def test_successful_login_clears_the_counter(fake_redis):
    for _ in range(settings.login_max_failures - 1):
        auth_security_service.register_login_failure("alice", "10.0.0.1")
    auth_security_service.clear_login_failures("alice", "10.0.0.1")

    # The near-miss streak is gone, so the next failure starts from zero.
    auth_security_service.register_login_failure("alice", "10.0.0.2")
    auth_security_service.assert_login_allowed("alice", "10.0.0.2")


def test_lockout_is_case_and_whitespace_insensitive(fake_redis):
    for _ in range(settings.login_max_failures):
        auth_security_service.register_login_failure(" Alice ", None)
    with pytest.raises(AuthError):
        auth_security_service.assert_login_allowed("alice", None)


def test_ip_spraying_across_accounts_is_locked_out(fake_redis):
    """Credential stuffing rotates the username; the IP counter still trips."""
    for index in range(settings.login_max_failures):
        auth_security_service.register_login_failure(f"user{index}", "10.0.0.9")

    with pytest.raises(AuthError):
        auth_security_service.assert_login_allowed("never-tried-before", "10.0.0.9")


def test_other_accounts_and_ips_are_unaffected(fake_redis):
    for _ in range(settings.login_max_failures):
        auth_security_service.register_login_failure("alice", "10.0.0.1")

    auth_security_service.assert_login_allowed("bob", "10.0.0.2")


# --------------------------------------------------------------------------- #
# Revocation
# --------------------------------------------------------------------------- #
def test_logout_revokes_only_that_token(fake_redis):
    kept = decode_access_token(create_access_token(1))
    revoked = decode_access_token(create_access_token(1))

    assert auth_security_service.revoke_token(revoked) is True

    with pytest.raises(AuthError):
        auth_security_service.assert_token_active(revoked)
    auth_security_service.assert_token_active(kept)


def test_revoked_marker_is_dropped_once_the_token_would_have_expired(fake_redis):
    payload = decode_access_token(create_access_token(1))
    auth_security_service.revoke_token(payload)

    fake_redis.advance(settings.jwt_access_token_expire_minutes * 60 + 60)
    # The deny-list entry is gone, but so is the token's own validity.
    auth_security_service.assert_token_active(payload)


def test_user_epoch_revokes_every_earlier_token(fake_redis):
    first = decode_access_token(create_access_token(42))
    second = decode_access_token(create_access_token(42))

    auth_security_service.revoke_user_tokens(42)
    time.sleep(1.1)  # a later token must have a strictly greater iat
    later = decode_access_token(create_access_token(42))

    for payload in (first, second):
        with pytest.raises(AuthError):
            auth_security_service.assert_token_active(payload)
    auth_security_service.assert_token_active(later)


def test_token_minted_in_the_same_second_as_revocation_is_refused(fake_redis):
    """JWT ``iat`` is second-granular, so the boundary must be inclusive.

    Otherwise a token issued in the same second as a password reset would
    survive the reset for its whole lifetime — exactly what revocation exists to
    prevent.
    """
    payload = decode_access_token(create_access_token(42))
    fake_redis.set(f"auth:epoch:42", int(payload["iat"]))

    with pytest.raises(AuthError):
        auth_security_service.assert_token_active(payload)


def test_user_epoch_does_not_touch_other_users(fake_redis):
    other = decode_access_token(create_access_token(99))
    auth_security_service.revoke_user_tokens(42)
    auth_security_service.assert_token_active(other)


def test_token_without_jti_cannot_be_individually_revoked(fake_redis):
    """Legacy tokens minted before ``jti`` existed fall back to epoch revocation."""
    assert auth_security_service.revoke_token({"sub": "1", "exp": time.time() + 60}) is False


# --------------------------------------------------------------------------- #
# Redis degradation policy
# --------------------------------------------------------------------------- #
def test_fail_open_keeps_serving_when_redis_is_down(no_redis, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "auth_security_fail_open", True)
    auth_security_service.assert_login_allowed("alice", "10.0.0.1")
    auth_security_service.assert_token_active(decode_access_token(create_access_token(1)))


def test_fail_closed_refuses_when_redis_is_down(no_redis, monkeypatch):
    monkeypatch.setattr(settings, "auth_security_fail_open", False)
    with pytest.raises(AuthError):
        auth_security_service.assert_login_allowed("alice", "10.0.0.1")
    with pytest.raises(AuthError):
        auth_security_service.assert_token_active(decode_access_token(create_access_token(1)))


# --------------------------------------------------------------------------- #
# Password policy
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "password",
    ["short1A!", "alllowercase1", "Password", "admin@123456", "a" * 80 + "B1!"],
)
def test_weak_passwords_are_rejected(password):
    with pytest.raises(ValueError):
        password_policy.validate_password_strength(password)


@pytest.mark.parametrize("password", ["Tr0ubadour-Pine", "9xK!qwertyZ12", "Sunset-Ridge-42"])
def test_strong_passwords_are_accepted(password):
    password_policy.validate_password_strength(password)


def test_generated_temporary_password_meets_the_shared_policy():
    password = password_policy.generate_temporary_password()
    password_policy.validate_password_strength(password)
    assert len(password.encode("utf-8")) == 24
