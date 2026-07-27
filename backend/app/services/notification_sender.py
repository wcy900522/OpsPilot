"""Shared delivery backend for monitoring and FinOps notifications."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any

import httpx

from app.core.crypto import decrypt
from app.core.exceptions import AppException
from app.models.monitoring import MonitorNotification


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
        body = {"msgtype": "text", "text": {"content": body_text}, "subject": subject}
        with httpx.Client(timeout=10) as client:
            response = client.post(webhook, json=body)
            response.raise_for_status()
        return

    raise AppException(f"不支持的通知渠道: {channel_type}", status_code=400)
