"""Shared delivery backend for monitoring and FinOps notifications."""
from __future__ import annotations

import asyncio
import ipaddress
import smtplib
import socket
import threading
import time
from email.message import EmailMessage
from typing import Any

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

_RETRYABLE_READ_METHODS = {"GET", "HEAD", "OPTIONS"}
_EXTERNAL_RETRY_ATTEMPTS = 3
_EXTERNAL_RETRY_DELAY_SECONDS = 0.1
_EXTERNAL_FAILURE_THRESHOLD = 3
_EXTERNAL_CIRCUIT_COOLDOWN_SECONDS = 30.0


class _ExternalCircuitBreaker:
    """Small per-process breaker for external read dependencies.

    This keeps repeatedly unavailable monitoring/log providers off request
    paths. It deliberately has no distributed state: callers must still run a
    shared breaker or service mesh when deploying multiple API replicas.
    """

    def __init__(self) -> None:
        self._states: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            failures, opened_at = self._states.get(key, (0, 0.0))
            if failures < _EXTERNAL_FAILURE_THRESHOLD:
                return True
            if now - opened_at >= _EXTERNAL_CIRCUIT_COOLDOWN_SECONDS:
                self._states.pop(key, None)
                return True
            return False

    def success(self, key: str) -> None:
        with self._lock:
            self._states.pop(key, None)

    def failure(self, key: str) -> None:
        with self._lock:
            failures, _ = self._states.get(key, (0, 0.0))
            self._states[key] = (failures + 1, time.monotonic())

    def reset(self) -> None:
        with self._lock:
            self._states.clear()


_external_circuit = _ExternalCircuitBreaker()


def _ip_is_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # IPv4-mapped IPv6 (e.g. ::ffff:169.254.169.254) must be judged on the
    # embedded IPv4 address, otherwise metadata endpoints slip through.
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    return (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _resolve_external_url(url: str) -> tuple[str, str, str]:
    """Reject SSRF-prone targets before a server-initiated request is made.

    Resolves the host and refuses private/loopback/link-local/metadata
    addresses so datasource ``base_url`` and webhook targets cannot be pointed
    at ``169.254.169.254`` or internal services.
    """
    try:
        parsed = httpx.URL(url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except (httpx.InvalidURL, TypeError, ValueError) as exc:
        raise AppException("目标地址无效", status_code=400) from exc
    if parsed.scheme not in {"http", "https"}:
        raise AppException("目标地址必须是 http/https URL", status_code=400)
    if not 1 <= port <= 65535:
        raise AppException("目标地址端口无效", status_code=400)
    host = parsed.raw_host.decode("ascii")
    if parsed.userinfo or "%" in host:
        raise AppException("目标地址不能包含凭据或 IPv6 区域标识", status_code=400)
    if not host:
        raise AppException("目标地址缺少合法主机名", status_code=400)
    if host.lower().rstrip(".") in _BLOCKED_HOSTNAMES:
        raise AppException("禁止访问元数据服务地址", status_code=400)
    try:
        candidates: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [ipaddress.ip_address(host)]
    except ValueError:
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
    # Return one of the addresses that was checked. The request layer uses this
    # exact address, closing the DNS-rebinding gap between validation and connect.
    return host, str(candidates[0]), parsed.scheme


def guard_external_url(url: str) -> None:
    """Validate an external URL (public API retained for callers/tests)."""
    _resolve_external_url(url)


class PinnedExternalTransport(httpx.HTTPTransport):
    """Dial validated IPs with original Host/SNI; never pool across hostnames."""

    def __init__(self, base_url: str):
        self.origin = self._origin(httpx.URL(base_url))
        super().__init__(verify=True, trust_env=False, retries=0)

    @staticmethod
    def _origin(url: httpx.URL):
        return url.scheme, url.raw_host, url.port

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if self._origin(request.url) != self.origin:
            raise AppException("外部请求不能更换目标来源", status_code=400)
        host, address, _ = _resolve_external_url(str(request.url))
        headers = request.headers.copy()
        headers["Host"] = request.url.netloc.decode("ascii")
        pinned = httpx.Request(
            request.method, request.url.copy_with(host=address), headers=headers,
            stream=request.stream,
            extensions={**request.extensions, "sni_hostname": host},
        )
        return super().handle_request(pinned)


class PinnedExternalAsyncTransport(httpx.AsyncHTTPTransport):
    """Async variant: validate DNS at connect time and pin the checked IP."""

    def __init__(self, base_url: str):
        self.origin = PinnedExternalTransport._origin(httpx.URL(base_url))
        super().__init__(verify=True, trust_env=False, retries=0)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if PinnedExternalTransport._origin(request.url) != self.origin:
            raise AppException("外部请求不能更换目标来源", status_code=400)
        # DNS resolution is synchronous; keep it off the event loop as well.
        host, address, _ = await asyncio.to_thread(_resolve_external_url, str(request.url))
        headers = request.headers.copy()
        headers["Host"] = request.url.netloc.decode("ascii")
        pinned = httpx.Request(
            request.method, request.url.copy_with(host=address), headers=headers,
            stream=request.stream,
            extensions={**request.extensions, "sni_hostname": host},
        )
        return await super().handle_async_request(pinned)


def external_http_client(base_url: str, **kwargs) -> httpx.Client:
    """Shared transport for external notifications and monitoring/log sources."""
    return httpx.Client(base_url=base_url, transport=PinnedExternalTransport(base_url),
                        trust_env=False, follow_redirects=False, **kwargs)


def external_async_http_client(base_url: str, **kwargs) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=base_url, transport=PinnedExternalAsyncTransport(base_url),
                             trust_env=False, follow_redirects=False, **kwargs)


def resilient_external_request(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    retryable: bool | None = None,
    **kwargs: Any,
) -> httpx.Response:
    """Perform a bounded external request with read-only retry and a breaker.

    Retries are limited to idempotent reads by default. HTTP 5xx and transport
    failures count toward the breaker; 4xx proves the dependency is reachable
    and is returned to the caller unchanged.
    """
    normalized_method = method.upper()
    should_retry = normalized_method in _RETRYABLE_READ_METHODS if retryable is None else retryable
    key = str(client.base_url)
    if not _external_circuit.allow(key):
        raise AppException("外部依赖暂时不可用，请稍后重试", status_code=503, code="external_circuit_open")

    attempts = _EXTERNAL_RETRY_ATTEMPTS if should_retry else 1
    last_error: httpx.HTTPError | None = None
    for attempt in range(attempts):
        try:
            response = client.request(normalized_method, url, **kwargs)
            if response.status_code >= 500:
                response.raise_for_status()
            _external_circuit.success(key)
            return response
        except httpx.HTTPStatusError as exc:
            # Authentication/validation failures are not an availability fault.
            if exc.response.status_code < 500:
                _external_circuit.success(key)
                raise
            last_error = exc
        except httpx.TransportError as exc:
            last_error = exc
        if attempt + 1 < attempts:
            time.sleep(_EXTERNAL_RETRY_DELAY_SECONDS * (attempt + 1))

    _external_circuit.failure(key)
    assert last_error is not None
    raise last_error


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
    subject = subject or "InfraControlHub notification"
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
        # Ignore process-wide proxy variables: otherwise an HTTP proxy could
        # receive the original hostname and perform a fresh, unpinned lookup.
        with external_http_client(webhook, timeout=10) as client:
            response = client.post(webhook, json=body)
            response.raise_for_status()
        return

    raise AppException(f"不支持的通知渠道: {channel_type}", status_code=400)
