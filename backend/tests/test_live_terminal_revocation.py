"""Exercise live SSH/Pod Exec handlers with real auth/grant checks, fake remotes."""
import asyncio
import json
from contextlib import contextmanager
from threading import Event, RLock
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from starlette.websockets import WebSocketDisconnect

from app.api import terminal, kubernetes_center as k8s
from app.core import ws_auth
from app.core.config import settings
from app.core.security import create_access_token, decode_access_token
from app.core.ws_terminal_manager import TerminalSession
from app.models.k8s import K8sCluster
from app.models.kubernetes_access import KubernetesAccessGrant
from app.models.kubernetes_exec import KubernetesExecSession
from app.models.operations import OpsResourceGrant
from app.services import auth_security_service
from test_ops_resource_access import _resource
from test_ws_channel_authorization import _user, _role_with


class Socket:
    client = SimpleNamespace(host="127.0.0.1")
    headers = {}

    def __init__(self, token):
        self.incoming = asyncio.Queue()
        self.incoming.put_nowait(json.dumps({"type": "auth", "token": token}))
        self.ready = asyncio.Event()
        self.messages = []
        self.closes = []

    async def accept(self):
        pass

    async def receive_text(self):
        value = await self.incoming.get()
        if isinstance(value, Exception):
            raise value
        return value

    async def send_json(self, value):
        self.messages.append(value)
        if value.get("type") == "connected":
            self.ready.set()

    async def close(self, code=1000, reason=""):
        self.closes.append(code)


class Remote:
    def __init__(self):
        self.ws = None
        self.closed = False
        self.is_active = False
        self.inputs = []
        self.output = asyncio.Queue()

    async def connect(self, socket, *, accepted):
        self.ws = socket
        self.is_active = True
        await socket.send_json({"type": "connected"})
        return True

    async def disconnect(self):
        self.closed = True
        self.is_active = False
        self.ws = None

    async def poll_output(self):
        await asyncio.sleep(0)

    async def handle_input(self, value):
        self.inputs.append(value)

    async def log_command(self, value):
        pass

    async def send_message(self, kind, value):
        await self.ws.send_json({"type": kind, "data": value})

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        self.closed = True

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.output.get()

    async def send(self, value):
        self.inputs.append(value)


@pytest.fixture(params=["ssh", "pod"])
def live_session(request, db, session_factory, security_redis, monkeypatch):
    kind = request.param
    role = _role_with(db, "shell_operator", "ops:terminal_connect", "k8s:exec")
    user = _user(db, "shell-user", role.code)
    remote = Remote()
    if kind == "ssh":
        resource = _resource(db)
        grant = OpsResourceGrant(subject_type="user", subject_id=user.id,
                                 resource_id=resource.id, permission="terminal", status="active")
        remote.user_id = user.id
        remote.resource_id = resource.id
        manager = terminal.WebSocketManager()
        manager.sessions["test-shell"] = remote
        monkeypatch.setattr(terminal, "ws_manager", manager)
        handler = lambda socket: terminal.websocket_terminal("test-shell", socket)
    else:
        cluster = K8sCluster(name="exec-test", api_server="http://test.invalid")
        db.add(cluster)
        db.flush()
        grant = KubernetesAccessGrant(cluster_id=cluster.id, user_id=user.id, namespace="test", enabled=True)
        # The shared test connection cannot run savepoint transactions from
        # multiple worker threads at once. Production SessionLocal gives each
        # operation its own connection; serialize this fixture's one connection.
        db_lock = RLock()

        @contextmanager
        def serialized_session():
            with db_lock:
                with session_factory() as audit_db:
                    yield audit_db

        monkeypatch.setattr(k8s, "SessionLocal", serialized_session)
        monkeypatch.setattr(k8s.K8sService, "_k8s_headers", lambda _: {})
        monkeypatch.setattr(k8s.websockets, "connect", lambda *a, **kw: remote)
        handler = lambda socket: k8s.pod_exec_websocket(socket, cluster.id, "test", "pod")
    db.add(grant)
    db.commit()
    monkeypatch.setattr(
        ws_auth, "SessionLocal",
        serialized_session if kind == "pod" else session_factory,
    )
    monkeypatch.setattr(ws_auth, "SESSION_AUTH_CHECK_SECONDS", 0.01)
    monkeypatch.setattr(settings, "auth_security_fail_open", False)
    token = create_access_token(user.id)
    return SimpleNamespace(kind=kind, user=user, role=role, grant=grant, remote=remote,
                           token=token, handler=handler)


def invalidate(case, state, db, monkeypatch):
    if case == "logout":
        auth_security_service.revoke_token(decode_access_token(state.token))
    elif case == "password_or_role_reset":
        auth_security_service.revoke_user_tokens(state.user.id)
    elif case == "disabled":
        state.user.is_active = False
        db.commit()
    elif case == "permission_removed":
        state.role.permissions.clear()
        db.commit()
    elif case == "scope_removed":
        if state.kind == "ssh":
            state.grant.status = "revoked"
        else:
            state.grant.enabled = False
        db.commit()
    elif case == "expired":
        now = decode_access_token(state.token)["exp"] + 1
        monkeypatch.setattr(ws_auth, "time", SimpleNamespace(time=lambda: now, monotonic=lambda: now))
    elif case == "redis_unavailable":
        monkeypatch.setattr(auth_security_service, "get_redis", lambda: None)
    elif case == "database_unavailable":
        monkeypatch.setattr(ws_auth, "SessionLocal", Mock(side_effect=RuntimeError("database unavailable")))
    else:
        raise AssertionError(case)


@pytest.mark.parametrize("case", ["logout", "password_or_role_reset", "disabled", "permission_removed",
                                 "scope_removed", "expired", "redis_unavailable", "database_unavailable"])
@pytest.mark.parametrize("idle", [True, False], ids=["idle", "input"])
def test_live_shell_revocation(live_session, db, monkeypatch, case, idle):
    state = live_session

    async def exercise():
        if not idle:
            monkeypatch.setattr(ws_auth, "SESSION_AUTH_CHECK_SECONDS", 3600)
        socket = Socket(state.token)
        task = asyncio.create_task(state.handler(socket))
        try:
            await asyncio.wait_for(socket.ready.wait(), 2)
            # Let all pumps enter their waits before changing security state.
            await asyncio.sleep(0.02)
            invalidate(case, state, db, monkeypatch)
            if not idle:
                socket.incoming.put_nowait("whoami\r")
            await asyncio.wait_for(task, 2)
            assert socket.closes[0] == 1008
            assert state.remote.closed
            assert state.remote.inputs == []
            if state.kind == "ssh":
                assert terminal.ws_manager.sessions == {}
            else:
                record = db.query(KubernetesExecSession).one()
                assert record.status == "failed"
                assert record.error == "Session authorization revoked"
                assert record.ended_at is not None
            assert not [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    asyncio.run(exercise())


@pytest.mark.parametrize("case", ["permission_removed", "scope_removed"])
def test_pending_shell_rechecks_grants_before_connect(live_session, db, monkeypatch, case):
    invalidate(case, live_session, db, monkeypatch)

    async def exercise():
        socket = Socket(live_session.token)
        await live_session.handler(socket)
        assert socket.closes == [1008]
        assert not socket.ready.is_set()
        assert not live_session.remote.is_active
    asyncio.run(exercise())


@pytest.mark.parametrize("cancel", [False, True], ids=["disconnect", "cancel"])
def test_live_shell_normal_input_and_cleanup(live_session, cancel):
    async def exercise():
        socket = Socket(live_session.token)
        task = asyncio.create_task(live_session.handler(socket))
        try:
            await asyncio.wait_for(socket.ready.wait(), 2)
            socket.incoming.put_nowait("whoami\r")
            for _ in range(100):
                if live_session.remote.inputs:
                    break
                await asyncio.sleep(0.01)
            assert live_session.remote.inputs == (["whoami\r"] if live_session.kind == "ssh" else [b"\x00whoami\r"])
            if cancel:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                socket.incoming.put_nowait(WebSocketDisconnect())
                await asyncio.wait_for(task, 2)
            assert live_session.remote.closed
            assert 1008 not in socket.closes
            assert not [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    asyncio.run(exercise())


def test_ssh_disconnect_closes_remote_even_when_audit_fails(monkeypatch):
    db = Mock()
    db.query.side_effect = RuntimeError("audit unavailable")

    @contextmanager
    def failed_session():
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr("app.core.ws_terminal_manager.SessionLocal", failed_session)
    ssh = Mock()
    session = TerminalSession("test", 1, 1, 1, ssh)
    channel = Mock()
    session.channel = channel
    session.is_active = True
    asyncio.run(session.disconnect())
    channel.close.assert_called_once()
    ssh.disconnect.assert_called_once()
    db.close.assert_called_once()
    assert not session.is_active


def test_ssh_audit_write_does_not_block_socket_event_loop(monkeypatch):
    entered = Event()
    release = Event()
    ssh = Mock()
    ssh.connect.return_value = True
    ssh.open_shell.return_value = Mock()
    session = TerminalSession("slow-audit", 1, 1, 1, ssh)

    def slow_audit(*, status):
        entered.set()
        assert release.wait(2)

    monkeypatch.setattr(session, "_save_session_to_db", slow_audit)
    monkeypatch.setattr(session, "_save_login_log", lambda **_kwargs: None)
    monkeypatch.setattr(session, "_close_audit_record", lambda: None)
    socket = Mock()
    socket.client.host = "127.0.0.1"
    socket.send_json = lambda _message: asyncio.sleep(0)
    socket.close = lambda **_kwargs: asyncio.sleep(0)

    async def exercise():
        task = asyncio.create_task(session.connect(socket, accepted=True))
        try:
            for _ in range(100):
                if entered.is_set():
                    break
                await asyncio.sleep(0.001)
            assert entered.is_set()
            await asyncio.wait_for(asyncio.sleep(0.01), 0.5)
            assert not task.done()
            release.set()
            assert await asyncio.wait_for(task, 2)
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            await session.disconnect()

    asyncio.run(exercise())
