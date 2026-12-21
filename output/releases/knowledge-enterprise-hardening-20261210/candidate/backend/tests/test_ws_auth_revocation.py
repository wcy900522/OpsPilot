"""Regression coverage for WebSocket authentication.

WebSocket terminals are the highest-privilege surface on the platform — they
carry stored root credentials to managed hosts. Signature validity alone is not
enough to open one: the same revocation checks the HTTP API runs must apply, or
"log out" / "reset that user's password" would leave live shells reachable with
the old token until it expired on its own.
"""
from __future__ import annotations

import pytest
from fake_redis import FakeRedis

from app.core import ws_auth
from app.core.security import create_access_token, decode_access_token
from app.services import auth_security_service


@pytest.fixture
def fake_redis(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(auth_security_service, "get_redis", lambda: client)
    return client


@pytest.fixture
def stub_user(monkeypatch):
    """Stand in for the DB lookup so these tests stay about token validity."""

    class _User:
        id = 5
        username = "op"
        role = "operator"
        is_active = True

    class _Session:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, _model, user_id):
            return _User() if int(user_id) == _User.id else None

        def expunge(self, _obj):
            return None

    monkeypatch.setattr(ws_auth, "SessionLocal", lambda: _Session())
    return _User


def test_valid_token_authenticates(fake_redis, stub_user):
    token = create_access_token(5)
    assert ws_auth.authenticate_websocket_token(token) is not None


def test_bearer_prefix_is_tolerated(fake_redis, stub_user):
    token = create_access_token(5)
    assert ws_auth.authenticate_websocket_token(f"Bearer {token}") is not None


def test_logged_out_token_cannot_open_a_terminal(fake_redis, stub_user):
    token = create_access_token(5)
    auth_security_service.revoke_token(decode_access_token(token))

    assert ws_auth.authenticate_websocket_token(token) is None


def test_token_predating_a_security_change_cannot_open_a_terminal(fake_redis, stub_user):
    import time

    token = create_access_token(5)
    time.sleep(1.1)
    auth_security_service.revoke_user_tokens(5)

    assert ws_auth.authenticate_websocket_token(token) is None


def test_garbage_and_empty_tokens_are_refused(fake_redis, stub_user):
    for token in (None, "", "Bearer ", "not-a-jwt", "a.b.c"):
        assert ws_auth.authenticate_websocket_token(token) is None
