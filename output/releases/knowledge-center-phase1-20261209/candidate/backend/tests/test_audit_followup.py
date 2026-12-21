"""End-to-end boundaries missed by the earlier audit closure notes."""
import asyncio
import ast
import base64
import importlib.util
import json
import logging
import socket
import ssl
from pathlib import Path

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text

from app.core import ws_auth
from app.core.exceptions import AppException, AuthError
from app.core.request_metrics import RequestMetrics
from app.core.security import hash_password, decode_access_token
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.operations import OpsHostCredential
from app.models.user import User
from app.services.credential_encryption import CredentialEncryptionService
from app.services import notification_sender as sender


@pytest.mark.parametrize("path", ["/api/auth/change-password", "/api/users/me/change-password", "/api/auth/logout"])
def test_password_change_session_endpoints_still_require_auth(api_client, path):
    response = api_client.post(path, json={"old_password": "Temporary-Pass9!", "new_password": "Personal-Pass9!"})
    assert response.status_code == 401


def test_credential_key_rotation_reencrypts_ssh_credentials_in_a_transaction(db):
    session = db
    account = CloudAccount(name="rotation-account", cloud_type="aliyun", access_key="ak", secret_key="sk")
    session.add(account)
    session.flush()
    resource = CloudResource(
        account_id=account.id,
        cloud_type="aliyun",
        resource_type="ECS",
        instance_id="rotation-instance",
    )
    session.add(resource)
    session.flush()
    old = CredentialEncryptionService(master_key="audit-test-old-key")
    credential = OpsHostCredential(
        resource_id=resource.id,
        username="root",
        password_encrypted=old.encrypt("old-password"),
        private_key_encrypted=old.encrypt("private-key"),
    )
    session.add(credential)
    session.flush()

    result = old.rotate_key("audit-test-new-key", session)
    session.refresh(credential)
    assert result == {
        "ops_host_credentials": [
            (credential.id, "password_encrypted"),
            (credential.id, "private_key_encrypted"),
        ]
    }
    new = CredentialEncryptionService(master_key="audit-test-new-key")
    assert new.decrypt(credential.password_encrypted) == "old-password"
    assert new.decrypt(credential.private_key_encrypted) == "private-key"
    with pytest.raises(ValueError, match="Failed to decrypt credential"):
        old.decrypt(credential.password_encrypted)

    unchanged = credential.password_encrypted
    session.add(
        OpsHostCredential(
            resource_id=resource.id,
            username="corrupted-record",
            password_encrypted="not-a-valid-ciphertext",
        )
    )
    session.flush()
    with pytest.raises(ValueError, match="Failed to decrypt credential"):
        new.rotate_key("audit-test-third-key", session)
    session.refresh(credential)
    assert credential.password_encrypted == unchanged


def test_credential_encryption_uses_versioned_random_salts_and_reads_legacy_records():
    service = CredentialEncryptionService(master_key="audit-test-master-key")
    first = service.encrypt("test-secret")
    second = service.encrypt("test-secret")
    assert first.startswith("v2.")
    assert second.startswith("v2.")
    assert first.split(".", 2)[1] != second.split(".", 2)[1]
    assert service.decrypt(first) == "test-secret"
    assert service.decrypt(second) == "test-secret"

    # Records written before v2 had base64(Fernet-token) and a fixed salt.
    legacy = base64.b64encode(service._legacy_cipher.encrypt(b"legacy-secret")).decode()
    assert service.decrypt(legacy) == "legacy-secret"


def test_credential_encryption_never_falls_back_to_aes_key_in_production(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "credential_master_key", "")
    monkeypatch.setattr(settings, "aes_secret_key", "legacy-aes-key")
    monkeypatch.delenv("CREDENTIAL_MASTER_KEY", raising=False)
    monkeypatch.delenv("AES_SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="CREDENTIAL_MASTER_KEY"):
        CredentialEncryptionService()


def test_reset_login_restriction_and_password_change(api_client, db, auth_header, monkeypatch, session_factory):
    admin = User(username="reset-admin", password_hash="unused", role="admin", is_active=True)
    user = User(username="reset-target", password_hash=hash_password("Original-Pass9!"), role="viewer", is_active=True)
    db.add_all([admin, user])
    db.commit()
    headers = auth_header(admin)
    old = auth_header(user)
    reset = api_client.post(f"/api/users/{user.id}/reset-password", headers=headers, json={})
    assert reset.status_code == 200
    temporary_password = reset.json()["data"]["temporary_password"]
    assert api_client.get("/api/auth/me", headers=old).status_code == 401
    # JWT iat is second-granularity. Advance issuance beyond the revoke epoch,
    # without sleeping or weakening revocation checks.
    from app.services import auth_security_service as security
    client = security.get_redis()
    client.setex(security._EPOCH_KEY.format(user_id=user.id), 86400, "1")
    login = api_client.post("/api/auth/login", json={"username": user.username, "password": temporary_password})
    assert login.status_code == 200
    data = login.json()["data"]
    assert data["must_change_password"] is True
    restricted = {"Authorization": f"Bearer {data['access_token']}"}
    profile = api_client.get("/api/auth/me", headers=restricted)
    assert profile.status_code == 200
    assert profile.json()["data"]["permissions"] == []
    assert profile.json()["data"]["must_change_password"] is True
    for method, path in [("GET", "/api/users/"), ("POST", "/api/auth/refresh")]:
        response = api_client.request(method, path, headers=restricted)
        assert response.status_code == 403
        assert response.json()["data"]["reason"] == "password_change_required"
    monkeypatch.setattr(ws_auth, "SessionLocal", session_factory)
    assert ws_auth.authenticate_websocket_token(data["access_token"]) is None
    guard = ws_auth.WebSocketSessionGuard(user, lambda *args: True)
    guard.payload = decode_access_token(data["access_token"])
    with pytest.raises(AuthError):
        guard.check(force=True)
    bad = api_client.post("/api/auth/change-password", headers=restricted,
                          json={"old_password": "wrong", "new_password": "Personal-Pass9!"})
    assert bad.status_code == 400
    success = api_client.post("/api/users/me/change-password", headers=restricted,
                              json={"old_password": temporary_password, "new_password": "Personal-Pass9!"})
    assert success.status_code == 200
    db.refresh(user)
    assert not user.must_change_password
    assert api_client.get("/api/auth/me", headers=restricted).status_code == 401


def test_password_column_migration_backfills_and_downgrades(tmp_path, monkeypatch):
    module_path = Path(__file__).parents[1] / "alembic/versions/0004_user_must_change_password.py"
    spec = importlib.util.spec_from_file_location("password_migration", module_path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine(f"sqlite:///{tmp_path / 'migration.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT)"))
        connection.execute(text("INSERT INTO users VALUES (1, 'existing')"))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(connection)))
        migration.upgrade()
        assert connection.execute(text("SELECT must_change_password FROM users")).scalar_one() == 0
        migration.downgrade()
        assert connection.execute(text("SELECT username FROM users")).scalar_one() == "existing"
    engine.dispose()


@pytest.fixture
def public_dns(monkeypatch):
    lookups = []
    def resolve(host, port, **kwargs):
        lookups.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
    monkeypatch.setattr(sender.socket, "getaddrinfo", resolve)
    return lookups


def test_pinned_transport_preserves_hostname_port_tls_and_target(public_dns, monkeypatch):
    # Exercise real HTTPX -> HTTPCore TLS/HTTP/1.1 flow, intercepting only TCP.
    from httpcore._backends.sync import SyncBackend
    connections, tls, wire = [], [], []
    class Stream:
        def start_tls(self, ssl_context, server_hostname, timeout):
            assert ssl_context.check_hostname
            assert ssl_context.verify_mode == ssl.CERT_REQUIRED
            tls.append(server_hostname)
            return self
        def get_extra_info(self, name):
            return None
        def write(self, data, timeout):
            wire.append(data)
        def read(self, max_bytes, timeout):
            return b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}"
        def close(self):
            pass
    def connect(self, host, port, **kwargs):
        connections.append((host, port))
        return Stream()
    monkeypatch.setattr(SyncBackend, "connect_tcp", connect)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9999")
    with sender.external_http_client("https://hooks.example:8443", timeout=5) as client:
        response = client.post("/notify?q=1", json={"message": "test"})
    assert response.status_code == 200
    assert connections == [("93.184.216.34", 8443)]
    assert public_dns == ["hooks.example"]
    assert tls == ["hooks.example"]
    assert b"Host: hooks.example:8443\r\n" in b"".join(wire)
    assert b"POST /notify?q=1 HTTP/1.1" in b"".join(wire)


@pytest.mark.parametrize("url", ["http://127.0.0.1", "http://[::ffff:127.0.0.1]", "http://metadata.google.internal.",
    "http://user:pass@example.org", "ftp://example.org", "http://1.1.1.1:99999", "http://[fe80::1%25eth0]",
    "http://100.64.0.1", "http://[::ffff:100.64.0.1]"])
def test_invalid_or_private_external_urls_are_rejected(url):
    with pytest.raises(AppException):
        sender.guard_external_url(url)


def test_mixed_dns_answer_fails_closed(monkeypatch):
    monkeypatch.setattr(sender.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", (ip, 80)) for ip in ["93.184.216.34", "127.0.0.1"]])
    with pytest.raises(AppException):
        sender.guard_external_url("http://hooks.example")


def test_redirect_not_followed_and_origin_cannot_change(public_dns, monkeypatch):
    calls = []
    def handle(self, request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/"})
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    with sender.external_http_client("https://hooks.example") as client:
        assert client.get("/").status_code == 302
        with pytest.raises(AppException):
            client.get("https://another.example/")
    assert len(calls) == 1


def test_external_read_retries_transient_failures_without_retrying_post(monkeypatch):
    sender._external_circuit.reset()
    monkeypatch.setattr(sender.time, "sleep", lambda _: None)

    class Client:
        base_url = httpx.URL("https://metrics.example")
        def __init__(self):
            self.calls = []
        def request(self, method, url, **kwargs):
            self.calls.append((method, url))
            if len(self.calls) < 3:
                raise httpx.ConnectError("temporary upstream failure")
            return httpx.Response(200, json={"ok": True})

    client = Client()
    response = sender.resilient_external_request(client, "GET", "/ready")
    assert response.status_code == 200
    assert client.calls == [("GET", "/ready")] * 3

    post_client = Client()
    with pytest.raises(httpx.ConnectError):
        sender.resilient_external_request(post_client, "POST", "/notify")
    assert post_client.calls == [("POST", "/notify")]


def test_external_read_circuit_opens_after_repeated_final_failures(monkeypatch):
    sender._external_circuit.reset()
    monkeypatch.setattr(sender.time, "sleep", lambda _: None)

    class Client:
        base_url = httpx.URL("https://logs.example")
        def __init__(self):
            self.calls = 0
        def request(self, method, url, **kwargs):
            self.calls += 1
            raise httpx.ConnectError("down")

    client = Client()
    for _ in range(3):
        with pytest.raises(httpx.ConnectError):
            sender.resilient_external_request(client, "GET", "/health")
    calls_before_open_check = client.calls
    with pytest.raises(AppException) as error:
        sender.resilient_external_request(client, "GET", "/health")
    assert error.value.status_code == 503
    assert error.value.code == "external_circuit_open"
    assert client.calls == calls_before_open_check
    sender._external_circuit.reset()


def test_request_ids_cover_error_cors_and_concurrent_requests(monkeypatch, caplog):
    from app.main import CorrelatedFastAPI, handle_app_exception, handle_unexpected
    from app.middleware.request_id import JsonLogFormatter, request_id_var
    from starlette.middleware.cors import CORSMiddleware
    from fastapi import Request
    app = CorrelatedFastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=["https://ui.example"], expose_headers=["X-Request-ID"])
    app.add_exception_handler(AppException, handle_app_exception)
    app.add_exception_handler(Exception, handle_unexpected)
    @app.get("/items/{item_id}")
    async def item(item_id: str, request: Request):
        await asyncio.sleep(0)
        assert request.state.request_id == request_id_var.get()
        request.state.user_id = 42
        return {"id": request_id_var.get()}
    @app.get("/error")
    async def error():
        raise RuntimeError("test failure")
    @app.get("/controlled-error")
    async def controlled_error():
        raise AppException("safe client message", status_code=503, code="upstream_unavailable")
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as client:
            responses = await asyncio.gather(*[client.get(f"/items/private-{i}", headers={"X-Request-ID": "forged"}) for i in range(3)])
            ids = [r.headers["x-request-id"] for r in responses]
            assert len(set(ids)) == 3 and "forged" not in ids
            assert all(r.json()["id"] == r.headers["x-request-id"] for r in responses)
            error = await client.get("/error")
            assert error.status_code == 500 and error.headers["x-request-id"]
            controlled = await client.get("/controlled-error")
            assert controlled.status_code == 503 and controlled.headers["x-request-id"]
            preflight = await client.options("/items/1", headers={"Origin": "https://ui.example", "Access-Control-Request-Method": "GET"})
            assert preflight.status_code == 200 and preflight.headers["x-request-id"]
        assert request_id_var.get() == "-"
    with caplog.at_level(logging.INFO, logger="opspilot.http"):
        asyncio.run(run())
    assert "private-" not in caplog.text
    request_logs = [record for record in caplog.records if record.name == "opspilot.http"]
    item_log = next(record for record in request_logs if getattr(record, "path", None) == "/items/{item_id}")
    payload = json.loads(JsonLogFormatter().format(item_log))
    assert payload["event"] == "http_request"
    assert payload["method"] == "GET"
    assert payload["path"] == "/items/{item_id}"
    assert payload["status_code"] == 200
    assert payload["request_id"]
    assert payload["user_id"] == 42
    assert isinstance(payload["latency_ms"], float)
    internal_error_log = next(record for record in request_logs if getattr(record, "path", None) == "/error")
    assert json.loads(JsonLogFormatter().format(internal_error_log))["error_code"] == "internal_error"
    controlled_error_log = next(record for record in request_logs if getattr(record, "path", None) == "/controlled-error")
    assert json.loads(JsonLogFormatter().format(controlled_error_log))["error_code"] == "upstream_unavailable"


def test_request_metrics_use_bounded_labels_and_prometheus_text():
    metrics = RequestMetrics()
    metrics.record(method="get", path="/items/{item_id}", status_code=200, latency_seconds=0.012)
    metrics.record(method="GET", path="/items/{item_id}", status_code=503, latency_seconds=0.3)
    output = metrics.prometheus_text()
    assert 'opspilot_http_requests_total{method="GET",path="/items/{item_id}",status_code="200"} 1' in output
    assert 'opspilot_http_requests_total{method="GET",path="/items/{item_id}",status_code="503"} 1' in output
    assert 'opspilot_http_request_duration_seconds_bucket{method="GET",path="/items/{item_id}",le="0.025"} 1' in output
    assert 'opspilot_http_request_duration_seconds_count{method="GET",path="/items/{item_id}"} 2' in output
    assert "request_id" not in output
    assert "private-" not in output


def test_metrics_endpoint_exposes_prometheus_content_without_authentication():
    from app.main import app

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.get("/metrics")

    response = asyncio.run(run())
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain; version=0.0.4")
    assert response.headers["x-request-id"]
    assert "# TYPE opspilot_http_requests_total counter" in response.text


def test_api_routes_without_await_are_synchronous_threadpool_routes():
    """Avoid keeping pure synchronous route work on the event-loop thread.

    The former guard only noticed literal ``db.commit()`` calls.  A route that
    passes a synchronous SQLAlchemy Session to a service/helper has the same
    blocking behaviour, so every decorated route without an ``await`` must be
    a plain ``def`` and let FastAPI execute it in its thread pool.
    """
    offenders = []
    for path in sorted((Path(__file__).parents[1] / "app" / "api").glob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if not isinstance(node, ast.AsyncFunctionDef) or not node.decorator_list:
                continue
            if not any(isinstance(child, ast.Await) for child in ast.walk(node)):
                offenders.append(f"{path.name}:{node.name}")
    assert offenders == []
