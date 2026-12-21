"""Lazy Redis client for authentication security state.

Redis holds the two pieces of auth state that must not live in a stateless JWT:
brute-force counters and token revocation markers. It is treated as an
required dependency for authentication in protected environments. This helper
returns ``None`` when unreachable; authentication callers then fail closed.
Only explicit development/test configurations may opt into fail-open behavior.

Connection failures are cached for ``_RETRY_COOLDOWN_SECONDS`` so a dead Redis
does not add a socket timeout to every single request.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Optional

import redis

from app.core.config import settings

logger = logging.getLogger(__name__)

# How long to stop retrying after a connection failure.
_RETRY_COOLDOWN_SECONDS = 30.0
# Keep auth checks off the critical path even when Redis is degraded.
_SOCKET_TIMEOUT_SECONDS = 1.0

_lock = threading.Lock()
_client: Optional["redis.Redis"] = None
_unavailable_until: float = 0.0


def get_redis() -> Optional["redis.Redis"]:
    """Return a live Redis client, or ``None`` when Redis is unreachable.

    The client is created once and reused. After a failure the helper stays in a
    cooldown window before trying to reconnect.
    """
    global _client, _unavailable_until

    now = time.monotonic()
    if _client is not None:
        return _client
    if now < _unavailable_until:
        return None

    with _lock:
        # Re-check under the lock: another thread may have connected already.
        if _client is not None:
            return _client
        if time.monotonic() < _unavailable_until:
            return None
        try:
            client = redis.Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_timeout=_SOCKET_TIMEOUT_SECONDS,
                socket_connect_timeout=_SOCKET_TIMEOUT_SECONDS,
                health_check_interval=30,
            )
            client.ping()
        except Exception as exc:  # noqa: BLE001 - any driver error means "unavailable"
            _unavailable_until = time.monotonic() + _RETRY_COOLDOWN_SECONDS
            logger.warning(
                "Redis unavailable for auth security state (%s); "
                "brute-force protection and token revocation are degraded for "
                "the next %.0fs",
                exc,
                _RETRY_COOLDOWN_SECONDS,
            )
            return None
        _client = client
        _unavailable_until = 0.0
        return _client


def reset_redis_client() -> None:
    """Drop the cached client. Used by tests and after a config reload."""
    global _client, _unavailable_until
    with _lock:
        if _client is not None:
            try:
                _client.close()
            except Exception:  # noqa: BLE001 - best-effort teardown
                logger.debug("Redis client close failed", exc_info=True)
        _client = None
        _unavailable_until = 0.0
