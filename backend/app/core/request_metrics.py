"""Small process-local Prometheus metrics for inbound HTTP traffic.

This deliberately has no request identifiers, users, query strings or raw
paths in its labels.  It can therefore be exposed to a trusted Prometheus
scraper without turning the metrics endpoint into a secondary request log.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from threading import Lock


_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def _label(value: object) -> str:
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _labels(**values: object) -> str:
    return "{" + ",".join(f'{key}="{_label(value)}"' for key, value in values.items()) + "}"


@dataclass
class _DurationTotals:
    count: int = 0
    total: float = 0.0
    buckets: list[int] = field(default_factory=lambda: [0] * len(_BUCKETS))


class RequestMetrics:
    """Thread-safe request counter and latency histogram for one process."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._requests: Counter[tuple[str, str, int]] = Counter()
        self._durations: dict[tuple[str, str], _DurationTotals] = {}

    def record(self, *, method: str, path: str, status_code: int, latency_seconds: float) -> None:
        # ``path`` comes from a Starlette route template or the fixed
        # ``<unmatched>`` fallback in RequestIdMiddleware.
        safe_path = path if path else "<unmatched>"
        key = (method.upper(), safe_path, int(status_code))
        duration_key = (key[0], safe_path)
        with self._lock:
            self._requests[key] += 1
            duration = max(0.0, latency_seconds)
            totals = self._durations.setdefault(duration_key, _DurationTotals())
            totals.count += 1
            totals.total += duration
            for index, bucket in enumerate(_BUCKETS):
                if duration <= bucket:
                    totals.buckets[index] += 1

    def prometheus_text(self) -> str:
        with self._lock:
            requests = sorted(self._requests.items())
            durations = [
                (key, totals.count, totals.total, tuple(totals.buckets))
                for key, totals in sorted(self._durations.items())
            ]

        lines = [
            "# HELP opspilot_http_requests_total Total completed HTTP requests.",
            "# TYPE opspilot_http_requests_total counter",
        ]
        for (method, path, status_code), count in requests:
            lines.append(
                f"opspilot_http_requests_total{_labels(method=method, path=path, status_code=status_code)} {count}"
            )

        lines.extend([
            "# HELP opspilot_http_request_duration_seconds Completed HTTP request latency in seconds.",
            "# TYPE opspilot_http_request_duration_seconds histogram",
        ])
        for (method, path), count, total, buckets in durations:
            labels = {"method": method, "path": path}
            for bucket, bucket_count in zip(_BUCKETS, buckets):
                lines.append(
                    "opspilot_http_request_duration_seconds_bucket"
                    f"{_labels(**labels, le=bucket)} {bucket_count}"
                )
            lines.append(
                "opspilot_http_request_duration_seconds_bucket"
                f"{_labels(**labels, le='+Inf')} {count}"
            )
            lines.append(
                f"opspilot_http_request_duration_seconds_count{_labels(**labels)} {count}"
            )
            lines.append(
                f"opspilot_http_request_duration_seconds_sum{_labels(**labels)} {total:.9g}"
            )
        return "\n".join(lines) + "\n"


request_metrics = RequestMetrics()
