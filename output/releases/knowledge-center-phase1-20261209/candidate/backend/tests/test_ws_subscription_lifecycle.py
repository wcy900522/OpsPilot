"""Test actual subscription messages and per-connection delivery isolation."""
import asyncio

import pytest
from starlette.websockets import WebSocketDisconnect

from app.api import websocket as ws_api
from app.core import ws_auth
from app.core.ws_manager import ConnectionManager
from test_ws_channel_authorization import _release, _user


class Socket:
    def __init__(self):
        self.sent = []
        self.closed = None

    async def send_json(self, message):
        self.sent.append(message)

    async def close(self, code, reason):
        self.closed = code


def test_private_user_broadcast_never_reaches_shared_channel_subscribers():
    async def exercise():
        manager = ConnectionManager()
        first, second = Socket(), Socket()
        await manager.connect(first, "user_events_1", 1, accepted=True)
        await manager.connect(first, "release_1", 1, accepted=True)
        await manager.connect(second, "release_1", 2, accepted=True)
        await manager.broadcast_to_user(1, {"private": "user1"})
        assert first.sent == [{"private": "user1"}]
        assert second.sent == []
    asyncio.run(exercise())


def test_disconnect_cleans_all_subscriptions_without_breaking_another_tab():
    async def exercise():
        manager = ConnectionManager()
        first, second = Socket(), Socket()
        await manager.connect(first, "user_events_1", 1, accepted=True)
        await manager.connect(first, "release_1", 1, accepted=True)
        await manager.connect(first, "release_1", 1, accepted=True)
        await manager.connect(second, "release_1", 1, accepted=True)
        manager.disconnect(first, "user_events_1", 1)
        manager.disconnect(first, "user_events_1", 1)
        assert manager.active_connections == {"release_1": [second]}
        assert manager.user_subscriptions == {"user_1": {"release_1"}}
    asyncio.run(exercise())


def test_broadcast_rechecks_authorization_before_delivery():
    async def exercise():
        manager = ConnectionManager()
        socket = Socket()
        await manager.connect(socket, "release_1", 1, accepted=True, authorize=lambda _: False)
        await manager.broadcast_to_channel("release_1", {"secret": "log"})
        assert socket.closed == 1008
        assert socket.sent == []
        assert manager.active_connections == {}
        assert manager.user_subscriptions == {}
    asyncio.run(exercise())


@pytest.fixture
def ws_app(api_client, session_factory, monkeypatch):
    manager = ConnectionManager()
    monkeypatch.setattr(ws_api, "SessionLocal", session_factory)
    monkeypatch.setattr(ws_auth, "SessionLocal", session_factory)
    monkeypatch.setattr(ws_api, "manager", manager)
    return api_client, manager


@pytest.mark.parametrize("subscription", [
    {"type": "subscribe", "channel": "release_1"},
    {"type": "subscribe", "resource_type": "pipeline", "resource_id": 1},
    {"type": "subscribe", "resource_type": "release", "resource_id": 999999},
])
def test_invalid_or_unauthorized_subscriptions_close_with_1008(ws_app, db, auth_header, subscription):
    client, manager = ws_app
    user = _user(db, "admin", "admin")
    with client.websocket_connect(f"/api/ws/events/{user.id}") as socket:
        socket.send_json({"type": "auth", "token": auth_header(user)["Authorization"].split()[1]})
        assert socket.receive_json()["status"] == "connected"
        socket.send_json(subscription)
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008
    assert manager.active_connections == {}


def test_valid_typed_subscription_is_cleaned_after_disconnect(ws_app, db, auth_header):
    client, manager = ws_app
    user = _user(db, "admin", "admin")
    release = _release(db, user)
    with client.websocket_connect(f"/api/ws/events/{user.id}") as socket:
        socket.send_json({"type": "auth", "token": auth_header(user)["Authorization"].split()[1]})
        socket.receive_json()
        socket.send_json({"type": "subscribe", "resource_type": "release", "resource_id": release.id})
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
        assert len(manager.active_connections[f"release_{release.id}"]) == 1
    assert manager.active_connections == {}
    assert manager.connection_users == {}
