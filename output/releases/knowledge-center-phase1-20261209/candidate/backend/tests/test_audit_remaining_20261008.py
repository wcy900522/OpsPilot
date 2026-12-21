"""Focused regressions for follow-up audit remediation."""
from __future__ import annotations

import asyncio
import json
import threading
import time
from types import SimpleNamespace

import httpx
import pytest

from app.core.exceptions import AppException
from app.core import ws_auth
from app.core import ws_terminal_manager
from app.providers.ci.github import GitHubActionsProvider
from app.services import notification_sender


def test_ci_transport_pins_checked_ip_and_preserves_credential_host(monkeypatch):
    captured = []

    def checked_url(url):
        assert url == "https://ci.example.com/api/v1/build"
        return "ci.example.com", "93.184.215.14", "https"

    async def record_request(_self, request):
        captured.append(request)
        return httpx.Response(200, request=request)

    monkeypatch.setattr(notification_sender, "_resolve_external_url", checked_url)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", record_request)

    async def exercise():
        async with notification_sender.external_async_http_client("https://ci.example.com") as client:
            response = await client.get("/api/v1/build", headers={"Authorization": "Bearer secret"})
            assert response.status_code == 200
            with pytest.raises(AppException):
                await client.get("https://other.example.com/api/v1/build", headers={"Authorization": "Bearer secret"})

    asyncio.run(exercise())
    assert len(captured) == 1
    assert captured[0].url.host == "93.184.215.14"
    assert captured[0].headers["host"] == "ci.example.com"
    assert captured[0].extensions["sni_hostname"] == "ci.example.com"


def test_ci_transport_rejects_private_dns_rebind_before_network_io(monkeypatch):
    calls = []

    def rebinding_lookup(_host, _port, **_kwargs):
        return [(None, None, None, None, ("169.254.169.254", 443))]

    async def unexpected_network(_self, _request):
        calls.append(1)
        raise AssertionError("private DNS result must never reach the socket layer")

    monkeypatch.setattr(notification_sender.socket, "getaddrinfo", rebinding_lookup)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", unexpected_network)

    async def exercise():
        async with notification_sender.external_async_http_client("https://ci.example.com") as client:
            with pytest.raises(AppException, match="元数据|内网"):
                await client.get("/api/v1/build", headers={"Authorization": "Bearer secret"})

    asyncio.run(exercise())
    assert calls == []


def test_github_provider_binds_requests_to_api_origin():
    provider = GitHubActionsProvider("github", "https://github.com", "secret")
    assert provider._request_base_url() == "https://api.github.com"
    client = provider._client(timeout=10)
    try:
        assert isinstance(client._transport, notification_sender.PinnedExternalAsyncTransport)
        assert client._transport.origin == ("https", b"api.github.com", None)
    finally:
        asyncio.run(client.aclose())


def test_websocket_message_authentication_runs_sync_checks_off_loop(monkeypatch):
    thread_names = []
    user = SimpleNamespace(id=7)

    def fake_authenticate(_token):
        thread_names.append(threading.current_thread().name)
        return user

    class FakeWebSocket:
        async def receive_text(self):
            return json.dumps({"type": "auth", "token": "token"})

    monkeypatch.setattr(ws_auth, "authenticate_websocket_token", fake_authenticate)
    assert asyncio.run(ws_auth.authenticate_websocket_message(FakeWebSocket())) is user
    assert thread_names and thread_names[0] != threading.main_thread().name


def test_websocket_guard_recheck_runs_sync_checks_off_loop(monkeypatch):
    thread_names = []
    guard = ws_auth.WebSocketSessionGuard(SimpleNamespace(id=7), lambda *_args: True)
    monkeypatch.setattr(guard, "check", lambda **_kwargs: thread_names.append(threading.current_thread().name))
    asyncio.run(guard.check_async(force=True))
    assert thread_names and thread_names[0] != threading.main_thread().name


def test_websocket_cancellation_waits_for_inflight_authorization_thread(monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    guard = ws_auth.WebSocketSessionGuard(SimpleNamespace(id=7), lambda *_args: True)

    def slow_check(**_kwargs):
        entered.set()
        assert release.wait(timeout=5)

    monkeypatch.setattr(guard, "check", slow_check)

    async def exercise():
        task = asyncio.create_task(guard.check_async(force=True))
        try:
            for _ in range(100):
                if entered.is_set():
                    break
                await asyncio.sleep(0.001)
            assert entered.is_set()
            task.cancel()
            await asyncio.sleep(0.01)
            assert not task.done()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(exercise())


def test_websocket_session_rechecks_do_not_overlap(monkeypatch):
    guard = ws_auth.WebSocketSessionGuard(SimpleNamespace(id=7), lambda *_args: True)
    state = {"active": 0, "maximum": 0}
    state_lock = threading.Lock()

    def slow_check(**_kwargs):
        with state_lock:
            state["active"] += 1
            state["maximum"] = max(state["maximum"], state["active"])
        time.sleep(0.02)
        with state_lock:
            state["active"] -= 1

    monkeypatch.setattr(guard, "check", slow_check)

    async def exercise():
        await asyncio.gather(*(guard.check_async(force=True) for _ in range(3)))

    asyncio.run(exercise())
    assert state["maximum"] == 1


def test_ssh_handshake_does_not_block_websocket_event_loop(monkeypatch):
    entered = threading.Event()
    release = threading.Event()

    class FakeSSH:
        def connect(self):
            entered.set()
            return release.wait(timeout=5)

        def open_shell(self):
            return SimpleNamespace(close=lambda: None)

        def disconnect(self):
            pass

    class FakeWebSocket:
        client = SimpleNamespace(host="127.0.0.1")

        async def close(self, **_kwargs):
            pass

    monkeypatch.setattr(ws_terminal_manager, "SessionLocal", lambda: SimpleNamespace(
        query=lambda *_args: SimpleNamespace(filter_by=lambda **_kwargs: SimpleNamespace(first=lambda: None)),
        close=lambda: None,
    ))
    session = ws_terminal_manager.TerminalSession("nonblocking", 1, 2, 3, FakeSSH())
    monkeypatch.setattr(session, "_save_session_to_db", lambda **_kwargs: None)
    monkeypatch.setattr(session, "_save_login_log", lambda **_kwargs: None)

    async def exercise():
        task = asyncio.create_task(session.connect(FakeWebSocket(), accepted=True))
        try:
            for _ in range(100):
                if entered.is_set():
                    break
                await asyncio.sleep(0.001)
            assert entered.is_set()
            # The event loop can still advance while the SSH library blocks.
            await asyncio.wait_for(asyncio.sleep(0.01), timeout=0.5)
            assert not task.done()
            release.set()
            assert await asyncio.wait_for(task, timeout=2)
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            await session.disconnect()

    asyncio.run(exercise())
