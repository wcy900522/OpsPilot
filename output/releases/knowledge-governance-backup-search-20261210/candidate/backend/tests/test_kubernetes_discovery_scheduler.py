"""Per-cluster Kubernetes discovery scheduling policy tests."""
from datetime import datetime, timedelta, timezone

from app.models.k8s import K8sCluster
from app.tasks.scheduler import _discovery_is_due, _in_discovery_maintenance_window


def cluster(**values) -> K8sCluster:
    defaults = {
        "name": "scheduled-cluster",
        "api_server": "https://k8s.example.test",
        "discovery_enabled": True,
        "discovery_interval_minutes": 30,
        "discovery_timeout_seconds": 180,
        "discovery_maintenance_start": None,
        "discovery_maintenance_end": None,
    }
    defaults.update(values)
    return K8sCluster(**defaults)


def test_discovery_due_honors_enablement_and_per_cluster_interval():
    now = datetime(2026, 7, 21, 4, 0, tzinfo=timezone.utc)
    assert _discovery_is_due(cluster(), None, now) is True
    assert _discovery_is_due(cluster(), now - timedelta(minutes=29), now) is False
    assert _discovery_is_due(cluster(), now - timedelta(minutes=30), now) is True
    assert _discovery_is_due(cluster(discovery_enabled=False), None, now) is False


def test_discovery_pause_window_uses_shanghai_timezone_and_crosses_midnight():
    daytime = cluster(
        discovery_maintenance_start="02:00",
        discovery_maintenance_end="04:00",
    )
    assert _in_discovery_maintenance_window(
        daytime, datetime(2026, 7, 20, 18, 30, tzinfo=timezone.utc)
    ) is True
    assert _in_discovery_maintenance_window(
        daytime, datetime(2026, 7, 20, 20, 30, tzinfo=timezone.utc)
    ) is False

    overnight = cluster(
        discovery_maintenance_start="23:00",
        discovery_maintenance_end="02:00",
    )
    assert _in_discovery_maintenance_window(
        overnight, datetime(2026, 7, 20, 16, 30, tzinfo=timezone.utc)
    ) is True
    assert _in_discovery_maintenance_window(
        overnight, datetime(2026, 7, 21, 4, 0, tzinfo=timezone.utc)
    ) is False
