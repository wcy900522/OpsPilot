"""Shared delivery backend for monitoring and FinOps notifications."""
from __future__ import annotations

import ipaddress
import smtplib
import socket
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.crypto import decrypt
from app.core.exceptions import AppException
from app.models.monitoring import MonitorNotification


# Hostnames that must never be reachable from a server-initiated request even
# though they may not resolve to an obviously private address in every network.
_BLOCKED_HOSTNAMES = {
    "metadata",
    "metadata.google.internal",
    "metadata.goog",
}


def _ip_is_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # IPv4-mapped IPv6 (e.g. ::ffff:169.254.169.254) must be judged on the
    # embedded IPv4 address, otherwise metadata endpoints slip through.
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def guard_external_url(url: str) -> None:
    """Reject SSRF-prone targets before a server-initiated request is made.

    Resolves the host and refuses private/loopback/link-local/metadata
    addresses so datasource ``base_url`` and webhook targets cannot be pointed
    at ``169.254.169.254`` or internal services.
    """
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"}:
        raise AppException("目标地址必须是 http/https URL", status_code=400)
    host = parsed.hostname
    if not host:
        raise AppException("目标地址缺少合法主机名", status_code=400)
    if host.lower() in _BLOCKED_HOSTNAMES:
        raise AppException("禁止访问元数据服务地址", status_code=400)
    try:
        candidates: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [ipaddress.ip_address(host)]
    except ValueError:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        except OSError as exc:
            raise AppException(f"目标主机无法解析: {host}", status_code=400) from exc
        candidates = []
        for info in infos:
            try:
                candidates.append(ipaddress.ip_address(info[4][0]))
            except ValueError:
                continue
    if not candidates:
        raise AppException(f"目标主机无法解析: {host}", status_code=400)
    if any(_ip_is_blocked(ip) for ip in candidates):
        raise AppException("禁止访问内网/回环/链路本地/元数据地址", status_code=400)


def _decrypt_config(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"__encrypted__"}:
            return decrypt(value.get("__encrypted__")) or ""
        return {key: _decrypt_config(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_decrypt_config(item) for item in value]
    return value


def send_notification(
    channel_or_type: MonitorNotification | str,
    config_or_payload: dict[str, Any],
    payload: Any | None = None,
) -> None:
    if isinstance(channel_or_type, MonitorNotification):
        channel_type = channel_or_type.channel_type
        config = _decrypt_config(channel_or_type.config or {})
        payload_data = config_or_payload
    else:
        channel_type = channel_or_type
        config = config_or_payload
        payload_data = payload

    subject = getattr(payload_data, "subject", None) if payload_data is not None else None
    body_text = getattr(payload_data, "message", None) if payload_data is not None else None
    target = getattr(payload_data, "target", None) if payload_data is not None else None
    if isinstance(payload_data, dict):
        subject = payload_data.get("subject")
        body_text = payload_data.get("message")
        target = payload_data.get("target")
    subject = subject or "OpsPilot notification"
    body_text = body_text or ""

    if channel_type == "smtp":
        host = config.get("host")
        port = int(config.get("port") or 25)
        sender = config.get("from") or config.get("sender") or config.get("username")
        recipient = target or config.get("to") or config.get("recipient")
        if not host or not sender or not recipient:
            raise AppException("SMTP 配置必须包含 host/from/to", status_code=400)
        email_message = EmailMessage()
        email_message["Subject"] = subject
        email_message["From"] = sender
        email_message["To"] = recipient
        email_message.set_content(str(body_text))
        smtp_context = smtplib.SMTP_SSL(host, port, timeout=10) if config.get("ssl") else smtplib.SMTP(host, port, timeout=10)
        with smtp_context as smtp:
            if config.get("tls"):
                smtp.starttls()
            if config.get("username"):
                smtp.login(config["username"], config.get("password") or "")
            smtp.send_message(email_message)
        return

    webhook = target or config.get("webhook") or config.get("url")
    if channel_type in {"webhook", "wechat_work", "dingtalk", "feishu", "slack", "telegram"}:
        if not webhook:
            raise AppException("Webhook 通知必须配置 webhook/url", status_code=400)
        guard_external_url(webhook)
        body = {"msgtype": "text", "text": {"content": body_text}, "subject": subject}
        with httpx.Client(timeout=10) as client:
            response = client.post(webhook, json=body)
            response.raise_for_status()
        return

    raise AppException(f"不支持的通知渠道: {channel_type}", status_code=400)
