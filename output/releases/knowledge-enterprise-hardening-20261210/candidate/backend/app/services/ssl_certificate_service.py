"""TLS inspection, expiry risk, and deduplicated monitoring notifications."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import logging
import math
import socket
import ssl
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes
import httpx
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.config import settings
from app.models.monitoring import MonitorAlert, MonitorNotification
from app.models.ssl_certificate import SslCertificate
from app.schemas.ssl_certificate import CertificateInput, CertificateOut
from app.services.monitoring_service import MonitoringService
from app.services.notification_sender import _BLOCKED_HOSTNAMES, _ip_is_blocked, _resolve_external_url, send_notification

logger = logging.getLogger(__name__)
RISK_STATUSES = {"error", "not_yet_valid", "expired", "critical", "warning", "invalid"}
CERTIFICATE_FIELDS = (
    "subject", "issuer", "serial_number", "fingerprint", "san_domains",
    "not_before", "not_after", "verified", "verification_error",
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def status_expression(now: datetime, *, dialect: str = "postgresql"):
    """Evaluate dates at read time, even if the scheduler has stopped."""
    critical = SslCertificate.not_after <= now + timedelta(days=1) * SslCertificate.critical_days
    warning = SslCertificate.not_after <= now + timedelta(days=1) * SslCertificate.warning_days
    if dialect == "sqlite":
        days = func.julianday(SslCertificate.not_after) - func.julianday(now)
        critical = days <= SslCertificate.critical_days
        warning = days <= SslCertificate.warning_days
    return case(
        (SslCertificate.enabled.is_(False), "disabled"),
        (SslCertificate.probe_status == "error", "error"),
        (SslCertificate.not_after.is_(None), "pending"),
        (SslCertificate.not_before > now, "not_yet_valid"),
        (SslCertificate.not_after <= now, "expired"),
        (critical, "critical"),
        (warning, "warning"),
        (SslCertificate.verified.is_(False), "invalid"),
        else_="healthy",
    )


def certificate_status(row: SslCertificate, now: datetime) -> str:
    if not row.enabled:
        return "disabled"
    if row.probe_status == "error":
        return "error"
    if row.not_after is None:
        return "pending"
    if row.not_before and aware(row.not_before) > now:
        return "not_yet_valid"
    remaining = aware(row.not_after) - now
    if remaining.total_seconds() <= 0:
        return "expired"
    if remaining <= timedelta(days=row.critical_days):
        return "critical"
    if remaining <= timedelta(days=row.warning_days):
        return "warning"
    return "invalid" if row.verified is False else "healthy"


def certificate_out(row: SslCertificate, now: datetime | None = None) -> CertificateOut:
    now = now or utcnow()
    fields = set(CertificateOut.model_fields) - {"status", "days_remaining", "san_domains"}
    return CertificateOut(
        **{key: getattr(row, key) for key in fields},
        status=certificate_status(row, now),
        days_remaining=math.ceil((aware(row.not_after) - now).total_seconds() / 86400) if row.not_after else None,
        san_domains=row.san_domains or [],
    )


def resolve_certificate_endpoint(domain: str, port: int) -> tuple[str, str, str]:
    if settings.ssl_certificate_dns_resolver == "system":
        return _resolve_external_url(f"https://{domain}:{port}")
    # The provider URL is fixed, HTTPS-verified, and never follows redirects.
    # Public DNS avoids fake-IP answers without authorizing internal addresses.
    domain = CertificateInput(domain=domain, port=port).domain
    if domain in _BLOCKED_HOSTNAMES:
        raise AppException("禁止访问元数据服务地址", status_code=400)
    for query_type, record_type in (("A", 1), ("AAAA", 28)):
        try:
            response = httpx.get(
                "https://cloudflare-dns.com/dns-query", params={"name": domain, "type": query_type},
                headers={"accept": "application/dns-json"}, timeout=5, follow_redirects=False, trust_env=False,
            )
            response.raise_for_status()
            if len(response.content) > 65536:
                raise ValueError("oversized DNS response")
            payload = response.json()
            if not isinstance(payload, dict) or payload.get("Status") != 0:
                raise ValueError("DNS lookup failed")
            answers = payload.get("Answer", [])
            if not isinstance(answers, list) or not all(isinstance(item, dict) for item in answers):
                raise ValueError("invalid DNS response")
            addresses = [ipaddress.ip_address(item["data"]) for item in answers if item.get("type") == record_type]
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            raise AppException("公共 DNS 解析失败，请检查网络或域名配置", status_code=400) from exc
        if any(_ip_is_blocked(address) for address in addresses):
            raise AppException("禁止访问内网/回环/链路本地/元数据地址", status_code=400)
        if addresses:
            return domain, str(addresses[0]), "https"
    raise AppException("域名未解析到公网地址", status_code=400)


def inspect_certificate(domain: str, port: int) -> dict:
    # Reuse the platform's public-address policy and dial the validated address
    # directly. Hostname is retained for SNI and certificate verification.
    host, address, _ = resolve_certificate_endpoint(domain, port)
    deadline = time.monotonic() + 15

    def read(context: ssl.SSLContext) -> bytes:
        remaining = max(0.1, deadline - time.monotonic())
        with socket.create_connection((address, port), timeout=remaining) as raw:
            raw.settimeout(max(0.1, deadline - time.monotonic()))
            with context.wrap_socket(raw, server_hostname=host) as connection:
                return connection.getpeercert(binary_form=True)

    verification_error = None
    try:
        der = read(ssl.create_default_context())
    except ssl.SSLCertVerificationError as exc:
        # Expired, self-signed, and mismatched certificates still expose dates.
        # This separate observation connection does not send application data.
        verification_error = exc.verify_message
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        der = read(context)
    cert = x509.load_der_x509_certificate(der)
    try:
        sans = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        sans = []
    return {
        "subject": cert.subject.rfc4514_string(),
        "issuer": cert.issuer.rfc4514_string(),
        "serial_number": format(cert.serial_number, "x"),
        "fingerprint": cert.fingerprint(hashes.SHA256()).hex(),
        "san_domains": sans,
        "not_before": cert.not_valid_before_utc,
        "not_after": cert.not_valid_after_utc,
        "verified": verification_error is None,
        "verification_error": verification_error,
    }


def sync_alert(db: Session, row: SslCertificate, now: datetime) -> MonitorAlert | None:
    fingerprint = f"ssl_certificate:{row.id}"
    alert = db.scalar(select(MonitorAlert).where(MonitorAlert.fingerprint == fingerprint))
    status = certificate_status(row, now)
    if status not in RISK_STATUSES:
        if alert and alert.status in {"firing", "acknowledged"}:
            alert.status = "resolved"
            alert.ends_at = now
        return None
    titles = {
        "error": "SSL 证书检测失败", "not_yet_valid": "SSL 证书尚未生效",
        "expired": "SSL 证书已过期", "critical": "SSL 证书即将到期",
        "warning": "SSL 证书到期提醒", "invalid": "SSL 证书校验异常",
    }
    if alert is None:
        alert = MonitorAlert(fingerprint=fingerprint, name=titles[status], source="ssl_certificate", starts_at=now)
        db.add(alert)
    # Keep acknowledgments while the risk is unchanged; reopen on escalation.
    old_status = (alert.labels or {}).get("certificate_status")
    if alert.status not in {"firing", "acknowledged"} or old_status != status:
        alert.status = "firing"
        alert.starts_at = now
        alert.acknowledged_at = None
        alert.acknowledged_by = None
        alert.closed_at = None
    alert.ends_at = None
    alert.name = titles[status]
    alert.severity = "warning" if status == "warning" else "critical"
    expiry = aware(row.not_after).isoformat() if row.not_after else "尚未获取"
    alert.summary = f"{row.domain}:{row.port}；到期日期（UTC）：{expiry}"
    if status == "error":
        alert.summary += f"；本次检测失败：{row.last_error}（到期日期为上次成功结果）"
    elif row.verification_error:
        alert.summary += f"；校验异常：{row.verification_error}"
    alert.description = f"负责人：{row.owner or '未配置'}；提醒阈值：{row.warning_days} 天，紧急阈值：{row.critical_days} 天。"
    alert.labels = {"domain": row.domain, "port": str(row.port), "certificate_status": status}
    alert.annotations = {"not_after": expiry, "certificate_id": row.id}
    return alert


def notify_risk(db: Session, row: SslCertificate, alert: MonitorAlert | None, now: datetime, sender=None):
    if alert is None:
        row.notification_state = {}
        row.notification_error = None
        return
    sender = sender or send_notification
    # Successful channels are quiet for 24h. A new risk state or renewed
    # certificate sends immediately; failures retry at the next inspection.
    token = hashlib.sha256(f"{certificate_status(row, now)}:{row.fingerprint}".encode()).hexdigest()
    state = dict(row.notification_state or {})
    errors = []
    channels = db.scalars(select(MonitorNotification).where(
        MonitorNotification.enabled.is_(True), MonitorNotification.is_deleted.is_(False),
    )).all()
    for channel in channels:
        if not MonitoringService._notification_matches(channel.policy or {}, alert):
            continue
        prior = state.get(str(channel.id), {})
        if prior.get("token") == token and prior.get("sent_at") and (
            now - datetime.fromisoformat(prior["sent_at"]) < timedelta(hours=24)
        ):
            continue
        payload = MonitoringService._notification_payload([alert])
        try:
            sender(channel, payload)
        except Exception:  # A broken channel must not discard certificate observations.
            errors.append(f"通知渠道 #{channel.id} 发送失败，请检查通知渠道配置")
            logger.warning("SSL notification failed for certificate=%s channel=%s", row.id, channel.id)
        else:
            state[str(channel.id)] = {"token": token, "sent_at": now.isoformat()}
            row.last_notified_at = now
    row.notification_state = state
    row.notification_error = "；".join(errors) or None


def check_certificate(db: Session, row: SslCertificate, *, sender=None) -> SslCertificate:
    now = utcnow()
    if not row.enabled:
        raise AppException("请先启用证书监控", status_code=400)
    try:
        observed = inspect_certificate(row.domain, row.port)
    except (OSError, ValueError, AppException) as exc:
        row.probe_status = "error"
        row.last_error = str(exc)[:1024]
    else:
        for key in CERTIFICATE_FIELDS:
            setattr(row, key, observed[key])
        row.probe_status = "ok"
        row.last_error = None
        row.last_success_at = now
    row.last_checked_at = now
    row.next_check_at = now + timedelta(hours=row.check_interval_hours)
    alert = sync_alert(db, row, now)
    db.flush()
    notify_risk(db, row, alert, now, sender=sender)
    db.commit()
    db.refresh(row)
    return row


def apply_input(db: Session, row: SslCertificate, payload: CertificateInput, actor_id: int):
    changed_endpoint = row.id is None or (row.domain, row.port) != (payload.domain, payload.port)
    was_enabled = row.enabled
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    row.updated_by = actor_id
    if changed_endpoint:
        for key in CERTIFICATE_FIELDS + ("last_checked_at", "last_success_at", "last_error", "last_notified_at", "notification_error"):
            setattr(row, key, None)
        row.notification_state = {}
        row.probe_status = "pending"
    if not row.enabled or not was_enabled:
        # Disabling resolves the risk. Re-enabling begins a new monitoring
        # cycle, including rows disabled before this reset was introduced.
        row.notification_state = {}
        row.notification_error = None
    row.next_check_at = utcnow() if row.enabled else None
    db.add(row)
    db.flush()
    sync_alert(db, row, utcnow())


def run_due_checks() -> None:
    from app.database.session import SessionLocal

    now = utcnow()
    with SessionLocal() as db:
        ids = db.scalars(select(SslCertificate.id).where(
            SslCertificate.enabled.is_(True),
            or_(SslCertificate.next_check_at.is_(None), SslCertificate.next_check_at <= now),
        ).order_by(SslCertificate.next_check_at.asc().nullsfirst(), SslCertificate.id).limit(100)).all()
    for certificate_id in ids:
        # Isolate failures and serialize manual/scheduled checks of an endpoint.
        with SessionLocal() as db:
            try:
                row = db.scalar(select(SslCertificate).where(
                    SslCertificate.id == certificate_id, SslCertificate.enabled.is_(True),
                    or_(SslCertificate.next_check_at.is_(None), SslCertificate.next_check_at <= utcnow()),
                ).with_for_update(skip_locked=True))
                if row is not None:
                    check_certificate(db, row)
            except Exception:
                db.rollback()
                logger.exception("SSL inspection failed for certificate=%s", certificate_id)
