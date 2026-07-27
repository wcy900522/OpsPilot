"""Tests for Kubernetes Event deduplication and historical queries."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 - register all mapped relationships
from app.database.base import Base
from app.models.k8s import K8sCluster
from app.models.kubernetes_event import KubernetesEventRecord
from app.services.kubernetes_event_service import KubernetesEventService


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture
def cluster(db):
    item = K8sCluster(
        name="event-test",
        cluster_type="self",
        api_server="https://k8s.example.test",
        token="encrypted-token",
        status="active",
    )
    db.add(item)
    db.commit()
    return item


def event(uid: str, *, when: datetime, event_type: str = "Normal", count: int = 1, reason: str = "Scheduled"):
    return {
        "uid": uid,
        "resource_version": str(count),
        "name": f"pod-event-{uid}",
        "namespace": "default",
        "type": event_type,
        "reason": reason,
        "message": f"{reason} pod api-0",
        "count": count,
        "event_time": when.isoformat(),
        "first_event_time": when.isoformat(),
        "regarding_api_version": "v1",
        "regarding_kind": "Pod",
        "regarding_namespace": "default",
        "regarding_name": "api-0",
        "regarding_uid": "pod-api-0",
        "source_component": "kubelet",
    }


def test_event_uid_is_deduplicated_and_aggregate_is_updated(db, cluster):
    now = datetime.now(timezone.utc)
    first = KubernetesEventService.upsert_events(db, cluster.id, [event("event-1", when=now)], observed_at=now)
    db.commit()
    later = now + timedelta(minutes=3)
    second = KubernetesEventService.upsert_events(
        db,
        cluster.id,
        [event("event-1", when=later, count=4, reason="BackOff")],
        observed_at=later,
    )
    db.commit()

    records = db.scalars(select(KubernetesEventRecord)).all()
    assert first == {"observed": 1, "inserted": 1, "updated": 0, "skipped": 0}
    assert second == {"observed": 1, "inserted": 0, "updated": 1, "skipped": 0}
    assert len(records) == 1
    assert records[0].count == 4
    assert records[0].reason == "BackOff"
    assert records[0].first_observed_at != records[0].last_observed_at


def test_history_applies_time_type_namespace_and_keyword_filters(db, cluster):
    now = datetime.now(timezone.utc)
    KubernetesEventService.upsert_events(db, cluster.id, [
        event("recent-normal", when=now - timedelta(minutes=5)),
        event("older-warning", when=now - timedelta(hours=48), event_type="Warning", reason="FailedMount"),
    ], observed_at=now)
    db.commit()

    recent = KubernetesEventService.history(db, cluster.id, hours=24)
    warnings = KubernetesEventService.history(
        db,
        cluster.id,
        hours=168,
        namespace="default",
        event_type="Warning",
        keyword="FailedMount",
    )

    assert recent["total"] == 1
    assert recent["items"][0]["uid"] == "recent-normal"
    assert warnings["total"] == 1
    assert warnings["items"][0]["type"] == "Warning"
    assert warnings["items"][0]["object"] == "Pod/api-0"
