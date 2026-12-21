"""Expiry detection, real TLS parsing, reminders, scheduling, and access control."""
from datetime import datetime, timedelta, timezone
from threading import Thread
from unittest.mock import Mock
import socket
import ssl
import httpx

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.exceptions import AppException
from app.models.monitoring import MonitorAlert, MonitorNotification
from app.models.permission import Permission
from app.models.role import Role
from app.models.ssl_certificate import SslCertificate
from app.models.user import User
from app.schemas.ssl_certificate import CertificateInput
from app.services import ssl_certificate_service as service
from app.services.notification_sender import _resolve_external_url

NOW = datetime(2026, 11, 12, 6, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def system_dns_by_default(monkeypatch):
    monkeypatch.setattr(service.settings, "ssl_certificate_dns_resolver", "system")


def dns_response(payload, status=200):
    return httpx.Response(status, json=payload, request=httpx.Request("GET", "https://cloudflare-dns.com/dns-query"))


def test_public_dns_pins_public_address_and_uses_fixed_verified_provider(monkeypatch):
    monkeypatch.setattr(service.settings, "ssl_certificate_dns_resolver", "cloudflare")
    request = Mock(return_value=dns_response({"Status": 0, "Answer": [{"type": 1, "data": "1.1.1.1"}]}))
    monkeypatch.setattr(service.httpx, "get", request)
    assert service.resolve_certificate_endpoint("EXAMPLE.COM", 443) == ("example.com", "1.1.1.1", "https")
    assert request.call_args.args[0] == "https://cloudflare-dns.com/dns-query"
    assert request.call_args.kwargs["follow_redirects"] is False
    assert request.call_args.kwargs["trust_env"] is False
    assert "verify" not in request.call_args.kwargs  # HTTPX keeps TLS verification enabled.


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "198.18.0.1"])
def test_public_dns_still_rejects_blocked_and_mixed_answers(monkeypatch, address):
    monkeypatch.setattr(service.settings, "ssl_certificate_dns_resolver", "cloudflare")
    monkeypatch.setattr(service.httpx, "get", lambda *a, **k: dns_response({"Status": 0, "Answer": [
        {"type": 1, "data": "1.1.1.1"}, {"type": 1, "data": address},
    ]}))
    with pytest.raises(AppException, match="禁止访问"):
        service.resolve_certificate_endpoint("example.com", 443)


@pytest.mark.parametrize("payload,status", [({"Status": 2}, 200), ({"Status": 0}, 302), ([], 200), ({"Status": 0, "Answer": "bad"}, 200)])
def test_public_dns_fails_closed(monkeypatch, payload, status):
    monkeypatch.setattr(service.settings, "ssl_certificate_dns_resolver", "cloudflare")
    monkeypatch.setattr(service.httpx, "get", lambda *a, **k: dns_response(payload, status))
    with pytest.raises(AppException, match="公共 DNS 解析失败"):
        service.resolve_certificate_endpoint("example.com", 443)


def test_public_dns_can_resolve_ipv6_only_domain(monkeypatch):
    monkeypatch.setattr(service.settings, "ssl_certificate_dns_resolver", "cloudflare")
    request = Mock(side_effect=[dns_response({"Status": 0}), dns_response({"Status": 0, "Answer": [
        {"type": 28, "data": "2606:4700:4700::1111"},
    ]})])
    monkeypatch.setattr(service.httpx, "get", request)
    assert service.resolve_certificate_endpoint("example.com", 443)[1] == "2606:4700:4700::1111"


def observed(days=90, fingerprint="a" * 64, **changes):
    return dict(subject="CN=example.com", issuer="CN=Example CA", serial_number="1234", fingerprint=fingerprint,
                san_domains=["example.com", "www.example.com"], not_before=NOW - timedelta(days=5),
                not_after=NOW + timedelta(days=days), verified=True, verification_error=None, **changes)


def certificate(db, **changes):
    row = SslCertificate(domain="example.com", port=443, **changes)
    db.add(row)
    db.commit()
    return row


@pytest.mark.parametrize("domain", ["https://example.com", "example.com/path", "*.example.com", "localhost", "127.0.0.1", "-bad.example", "a..com"])
def test_reject_non_domain_targets(domain):
    with pytest.raises(ValidationError):
        CertificateInput(domain=domain)


def test_domain_normalization_and_threshold_validation():
    assert CertificateInput(domain=" EXAMPLE.COM. ").domain == "example.com"
    assert CertificateInput(domain="例子.中国").domain == "xn--fsqu00a.xn--fiqs8s"
    with pytest.raises(ValidationError):
        CertificateInput(domain="example.com", critical_days=31)


@pytest.mark.parametrize("address", ["127.0.0.1", "169.254.169.254", "10.0.0.1", "::1", "::ffff:169.254.169.254"])
def test_reject_internal_and_metadata_dns(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))])
    with pytest.raises(AppException):
        _resolve_external_url("https://example.com:443")


@pytest.mark.parametrize("expired,mismatch,trusted", [(False, False, True), (True, False, True), (False, True, True), (False, False, False)])
def test_real_tls_handshake_reads_invalid_certificates(tmp_path, monkeypatch, expired, mismatch, trusted):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "example.com")])
    expiry = now + timedelta(days=-1 if expired else 45)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(1234).not_valid_before(now - timedelta(days=90)).not_valid_after(expiry)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("example.com")]), critical=False)
            .sign(key, hashes.SHA256()))
    cert_path, key_path = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(2)
    listener.settimeout(5)
    port = listener.getsockname()[1]
    sni_names = []
    context.set_servername_callback(lambda _socket, name, _context: sni_names.append(name))

    def serve():
        try:
            for _ in range(2 if expired or mismatch or not trusted else 1):
                try:
                    raw, _ = listener.accept()
                except TimeoutError:
                    break
                with raw:
                    try:
                        with context.wrap_socket(raw, server_side=True):
                            pass
                    except ssl.SSLError:
                        pass
        finally:
            listener.close()

    worker = Thread(target=serve, daemon=True)
    worker.start()
    # Trust the local CA so expiration and hostname checks are exercised too.
    create_context = ssl.create_default_context
    monkeypatch.setattr(service.ssl, "create_default_context", lambda: create_context(cafile=str(cert_path)) if trusted else create_context())
    host = "wrong.example.com" if mismatch else "example.com"
    resolver = Mock(return_value=(host, "127.0.0.1", "https"))
    monkeypatch.setattr(service, "_resolve_external_url", resolver)
    try:
        result = service.inspect_certificate(host, port)
    finally:
        worker.join(timeout=6)
    assert result["not_after"] == expiry
    assert result["san_domains"] == ["example.com"]
    assert result["fingerprint"] == cert.fingerprint(hashes.SHA256()).hex()
    assert result["verified"] is (not expired and not mismatch and trusted)
    assert bool(result["verification_error"]) == (expired or mismatch or not trusted)
    assert sni_names == [host] * (2 if expired or mismatch or not trusted else 1)
    resolver.assert_called_once()


def test_expiry_escalation_notification_dedup_and_renewal(db, monkeypatch):
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    probe = Mock(return_value=observed(days=20))
    monkeypatch.setattr(service, "inspect_certificate", probe)
    row = certificate(db)
    db.add_all([
        MonitorNotification(name="mail", channel_type="smtp", config={}, enabled=True),
        MonitorNotification(name="other source", channel_type="webhook", config={}, enabled=True, policy={"source": "prometheus"}),
    ])
    db.commit()
    sender = Mock()
    service.check_certificate(db, row, sender=sender)
    alert = db.scalar(select(MonitorAlert))
    assert alert.source == "ssl_certificate" and alert.status == "firing" and alert.severity == "warning"
    assert row.next_check_at.replace(tzinfo=timezone.utc) == NOW + timedelta(hours=6)
    assert row.last_notified_at is not None
    assert "2026-12-02" in sender.call_args.args[1]["message"]
    service.check_certificate(db, row, sender=sender)
    assert sender.call_count == 1

    probe.return_value = observed(days=5)
    service.check_certificate(db, row, sender=sender)
    assert alert.severity == "critical" and sender.call_count == 2

    # A fresh certificate restores the existing alert and resets reminder state.
    probe.return_value = observed(days=90, fingerprint="b" * 64)
    service.check_certificate(db, row, sender=sender)
    assert alert.status == "resolved" and alert.ends_at is not None
    assert row.notification_state == {} and sender.call_count == 2


def test_notification_failures_retry_only_failed_channels(db, monkeypatch):
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    monkeypatch.setattr(service, "inspect_certificate", lambda *_: observed(days=-1))
    row = certificate(db)
    channels = [MonitorNotification(name=name, channel_type="webhook", config={}, enabled=True) for name in ("good", "broken")]
    db.add_all(channels)
    db.commit()
    deliveries = []

    def sender(channel, _payload):
        deliveries.append(channel.name)
        if channel.name == "broken":
            raise RuntimeError("secret webhook token")

    service.check_certificate(db, row, sender=sender)
    service.check_certificate(db, row, sender=sender)
    assert deliveries == ["good", "broken", "broken"]
    assert "secret" not in row.notification_error
    assert service.certificate_status(row, NOW) == "expired"
    monkeypatch.setattr(service, "utcnow", lambda: NOW + timedelta(hours=25))
    service.check_certificate(db, row, sender=sender)
    assert deliveries[-2:] == ["good", "broken"]


def test_failed_probe_keeps_last_certificate_and_raises_alert(db, monkeypatch):
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    probe = Mock(return_value=observed())
    monkeypatch.setattr(service, "inspect_certificate", probe)
    row = certificate(db)
    service.check_certificate(db, row)
    probe.side_effect = TimeoutError("TLS handshake timed out")
    service.check_certificate(db, row)
    assert row.last_error and row.not_after.replace(tzinfo=timezone.utc) == NOW + timedelta(days=90)
    assert service.certificate_out(row, NOW).status == "error"
    assert "检测失败" in db.scalar(select(MonitorAlert)).name


def test_reenabled_monitor_starts_a_new_notification_cycle(db, monkeypatch, admin):
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    monkeypatch.setattr(service, "inspect_certificate", lambda *_: observed(days=5))
    row = certificate(db)
    db.add(MonitorNotification(name="mail", channel_type="smtp", config={}, enabled=True))
    db.commit()
    sender = Mock()
    service.check_certificate(db, row, sender=sender)
    assert sender.call_count == 1 and row.notification_state
    alert = db.scalar(select(MonitorAlert))
    row.notification_error = "旧渠道发送失败"

    service.apply_input(db, row, CertificateInput(domain=row.domain, enabled=False), admin.id)
    db.commit()
    assert alert.status == "resolved"
    assert row.notification_state == {} and row.notification_error is None
    # Keep the historical timestamp visible even while monitoring is stopped.
    assert row.last_notified_at is not None

    service.apply_input(db, row, CertificateInput(domain=row.domain), admin.id)
    db.commit()
    service.check_certificate(db, row, sender=sender)
    assert alert.status == "firing" and sender.call_count == 2
    service.check_certificate(db, row, sender=sender)
    assert sender.call_count == 2


def test_reenable_clears_legacy_disabled_notification_state(db, monkeypatch, admin):
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    row = certificate(db, enabled=False, notification_state={"1": {"token": "old"}}, notification_error="旧错误")
    service.apply_input(db, row, CertificateInput(domain=row.domain), admin.id)
    db.commit()
    assert row.notification_state == {} and row.notification_error is None


def test_changing_endpoint_clears_previous_certificate(db, monkeypatch, admin):
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    monkeypatch.setattr(service, "inspect_certificate", lambda *_: observed(days=5))
    row = certificate(db)
    service.check_certificate(db, row)
    assert db.scalar(select(MonitorAlert)).status == "firing"
    service.apply_input(db, row, CertificateInput(domain="renewed.example.com", port=8443), admin.id)
    db.commit()
    assert row.not_after is None and row.fingerprint is None and row.last_success_at is None
    assert row.last_checked_at is None and row.notification_state == {}
    assert service.certificate_out(row, NOW).status == "pending"
    assert db.scalar(select(MonitorAlert)).status == "resolved"


@pytest.mark.parametrize("days,status", [(31, "healthy"), (30, "warning"), (7, "critical"), (0, "expired"), (-1, "expired")])
def test_read_time_status_matches_sql_filter(db, days, status):
    row = certificate(db, probe_status="ok", verified=True, not_before=NOW - timedelta(days=1), not_after=NOW + timedelta(days=days))
    assert service.certificate_out(row, NOW).status == status
    expression = service.status_expression(NOW, dialect=db.get_bind().dialect.name)
    assert db.scalar(select(SslCertificate.id).where(expression == status)) == row.id


def test_scheduler_processes_due_enabled_records_only(db, monkeypatch, session_factory):
    from app.database import session as database
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    probe = Mock(return_value=observed())
    monkeypatch.setattr(service, "inspect_certificate", probe)
    rows = [
        SslCertificate(domain="due.example.com", next_check_at=NOW - timedelta(hours=1)),
        SslCertificate(domain="later.example.com", next_check_at=NOW + timedelta(hours=1)),
        SslCertificate(domain="disabled.example.com", enabled=False),
    ]
    db.add_all(rows)
    db.commit()
    service.run_due_checks()
    probe.assert_called_once_with("due.example.com", 443)
    db.expire_all()
    assert rows[0].last_checked_at is not None and rows[1].last_checked_at is None and rows[2].last_checked_at is None


def test_scheduler_continues_after_an_individual_check_fails(db, monkeypatch, session_factory):
    from app.database import session as database
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    rows = [SslCertificate(domain=f"{name}.example.com", next_check_at=NOW) for name in ("broken", "healthy")]
    db.add_all(rows)
    db.commit()
    real_check = service.check_certificate

    def check(db, row):
        if row.domain == "broken.example.com":
            raise RuntimeError("isolated check failure")
        return real_check(db, row)

    monkeypatch.setattr(service, "check_certificate", check)
    monkeypatch.setattr(service, "inspect_certificate", lambda *_: observed())
    service.run_due_checks()
    db.expire_all()
    assert rows[0].last_checked_at is None
    assert rows[1].last_checked_at is not None


@pytest.fixture
def admin(db):
    user = User(username="ssl-admin", password_hash="x", role="admin", is_active=True)
    db.add(user)
    db.commit()
    return user


def test_api_crud_duplicate_disable_and_delete(api_client, db, admin, auth_header, monkeypatch):
    monkeypatch.setattr(service, "utcnow", lambda: NOW)
    headers = auth_header(admin)
    path = "/api/monitoring/certificates"
    response = api_client.post(path, json={"domain": "EXAMPLE.COM."}, headers=headers)
    assert response.status_code == 200, response.text
    row = response.json()["data"]
    assert row["domain"] == "example.com" and row["status"] == "pending"
    assert api_client.post(path, json={"domain": "example.com"}, headers=headers).status_code == 409
    monkeypatch.setattr(service, "inspect_certificate", lambda *_: observed(days=-1))
    check = api_client.post(f"{path}/{row['id']}/check", headers=headers)
    assert check.status_code == 200 and check.json()["data"]["status"] == "expired"
    assert api_client.get(path, params={"status": "expired", "keyword": "example"}, headers=headers).json()["data"]["total"] == 1
    assert api_client.get(path, params={"page_size": 0}, headers=headers).status_code == 422
    assert api_client.put(f"{path}/{row['id']}", json={"domain": "example.com", "enabled": False}, headers=headers).status_code == 200
    assert db.scalar(select(MonitorAlert)).status == "resolved"
    assert api_client.post(f"{path}/{row['id']}/check", headers=headers).status_code == 400
    assert api_client.delete(f"{path}/{row['id']}", headers=headers).status_code == 200
    assert api_client.get(path, headers=headers).json()["data"]["total"] == 0


@pytest.mark.parametrize("method,suffix,payload", [("GET", "", None), ("GET", "/1", None), ("POST", "", {"domain": "example.com"}), ("PUT", "/1", {"domain": "example.com"}), ("DELETE", "/1", None), ("POST", "/1/check", None)])
def test_api_authentication_and_permission_guards(api_client, db, auth_header, method, suffix, payload):
    user = User(username="ssl-no-access", password_hash="x", role="ssl-no-access", is_active=True)
    db.add(user)
    db.commit()
    path = f"/api/monitoring/certificates{suffix}"
    assert api_client.request(method, path, json=payload).status_code == 401
    assert api_client.request(method, path, json=payload, headers=auth_header(user)).status_code == 403


def test_read_only_monitor_cannot_change_certificate(api_client, db, auth_header):
    permission = Permission(name="ssl monitor view", code="monitor:view", resource="monitor", action="view")
    db.add(Role(name="ssl reader", code="ssl-reader", permissions=[permission]))
    user = User(username="ssl-reader", password_hash="x", role="ssl-reader", is_active=True)
    db.add(user)
    db.commit()
    headers = auth_header(user)
    path = "/api/monitoring/certificates"
    assert api_client.get(path, headers=headers).status_code == 200
    row = certificate(db)
    result = api_client.get(f"{path}/{row.id}", headers=headers)
    assert result.status_code == 200 and result.json()["data"]["id"] == row.id
    assert "notification_state" not in result.json()["data"]
    assert api_client.get(f"{path}/{row.id + 1}", headers=headers).status_code == 404
    assert api_client.post(path, json={"domain": "example.com"}, headers=headers).status_code == 403
