"""Status normalisation shared by providers.

Clouds report wildly different lifecycle strings (``Running``, ``Normal``,
``active``, ``InUse`` ...). We collapse them into the small canonical set in
:class:`~app.models.enums.ResourceStatus` so the dashboard's running/stopped
counters and the asset filters behave consistently across every vendor.
"""
from __future__ import annotations

from typing import Iterable

from app.models.enums import ResourceStatus

# Common "healthy / serving" states across Aliyun & Tencent services.
_RUNNING = {
    "running",
    "normal",
    "active",
    "available",  # treated as running for serving infra (db/redis/lb)
    "isnormal",
    "serving",
    "ready",
    "online",
}
_STOPPED = {
    "stopped",
    "shutdown",
    "isolated",
    "isolating",
    "offline",
    "expired",
}
# States that are merely "present" rather than running/stopped.
_PRESENT = {
    "inuse",
    "bind",
    "binded",
    "unbind",
    "associate",
    "creating",
    "pending",
}


def normalize_status(
    raw: str | None,
    *,
    running: Iterable[str] = (),
    stopped: Iterable[str] = (),
    present: Iterable[str] = (),
) -> str:
    """Map a raw provider status onto a :class:`ResourceStatus` value."""
    if not raw:
        return ResourceStatus.UNKNOWN.value
    key = str(raw).strip().lower()
    if key in {s.lower() for s in stopped} or key in _STOPPED:
        return ResourceStatus.STOPPED.value
    if key in {s.lower() for s in running} or key in _RUNNING:
        return ResourceStatus.RUNNING.value
    if key in {s.lower() for s in present} or key in _PRESENT:
        return ResourceStatus.AVAILABLE.value
    return ResourceStatus.AVAILABLE.value
