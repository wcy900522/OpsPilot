"""Parsing helpers used when normalising heterogeneous cloud SDK payloads."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, List, Optional


def recent_months(count: int) -> List[str]:
    """Return the trailing ``count`` billing months as ``YYYY-MM``, newest first.

    Used by billing queries that only accept a single month per call, so the
    caller iterates to cover a window (e.g. last 6 months).
    """
    today = datetime.now(timezone.utc).date()
    year, month = today.year, today.month
    out: List[str] = []
    for _ in range(max(1, count)):
        out.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return out


def parse_datetime(value: Any) -> Optional[datetime]:
    """Best-effort parse of the many datetime formats cloud APIs return.

    Handles ISO-8601 (with ``Z`` or offset), ``YYYY-MM-DD HH:MM:SS`` and epoch
    seconds/milliseconds. Returns ``None`` if it cannot be parsed.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        # Heuristic: treat large numbers as milliseconds.
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        normalized = text.replace("Z", "+00:00")
        for candidate in (normalized, text):
            try:
                return datetime.fromisoformat(candidate)
            except ValueError:
                pass
        for fmt in (
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f%z",
            "%Y/%m/%d %H:%M:%S",
        ):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
    return None


def first_non_empty(*values: Any) -> Optional[str]:
    """Return the first value that is a non-empty string."""
    for v in values:
        if isinstance(v, str) and v.strip():
            return v
        if v not in (None, "", [], {}):
            return str(v)
    return None


def join_ips(ips: Optional[Iterable[Any]]) -> Optional[str]:
    """Join an iterable of IP strings into a single comma-separated string."""
    if not ips:
        return None
    if isinstance(ips, str):
        return ips.strip() or None
    out: list[str] = []
    for ip in ips:
        if isinstance(ip, str) and ip.strip():
            out.append(ip.strip())
        elif isinstance(ip, dict):
            # tencent/aliyun sometimes wrap addresses in objects
            cand = ip.get("IpAddress") or ip.get("Address") or ip.get("ip")
            if cand:
                out.append(str(cand))
    return ",".join(dict.fromkeys(out)) or None


def to_tag_dict(tags: Any) -> Optional[dict[str, str]]:
    """Normalise the various tag shapes clouds use into ``{key: value}``.

    Accepts already-dict tags, ``[{"Key": k, "Value": v}]`` (Tencent /
    Aliyun OpenAPI), ``[{"TagKey": k, "TagValue": v}]`` and similar.
    """
    if not tags:
        return None
    if isinstance(tags, dict):
        # could be {"Tag": [...]} wrapper
        if "Tag" in tags and isinstance(tags["Tag"], list):
            return to_tag_dict(tags["Tag"])
        return {str(k): str(v) for k, v in tags.items()}
    result: dict[str, str] = {}
    if isinstance(tags, list):
        for item in tags:
            if not isinstance(item, dict):
                continue
            key = (
                item.get("Key")
                or item.get("TagKey")
                or item.get("key")
                or item.get("tagKey")
            )
            val = (
                item.get("Value")
                or item.get("TagValue")
                or item.get("value")
                or item.get("tagValue")
                or ""
            )
            if key is not None:
                result[str(key)] = str(val)
    return result or None
