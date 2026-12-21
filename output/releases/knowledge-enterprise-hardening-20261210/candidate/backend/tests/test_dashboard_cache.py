"""Cache failures must preserve availability and permission checks."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import Mock

import pytest

from app.models.user import User
from app.services import dashboard_cache as cache
from fake_redis import FakeRedis


@pytest.fixture
def redis_cache(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(cache, "get_redis", lambda: client)
    monkeypatch.setattr(cache.settings, "dashboard_cache_ttl_seconds", 30)
    return client


def test_hit_and_expiration(redis_cache):
    compute = Mock(return_value=[])
    assert cache.cached_aggregate("regions", compute) == []
    assert cache.cached_aggregate("regions", compute) == []
    assert compute.call_count == 1
    redis_cache.advance(30)
    assert cache.cached_aggregate("regions", compute) == []
    assert compute.call_count == 2


@pytest.mark.parametrize("raw", ["not-json", "null", '{"old_schema": true}', '[{"name": "missing fields"}]'])
def test_invalid_cache_rebuilt(redis_cache, raw):
    cache.cached_aggregate("regions", lambda: [])
    key = next(iter(redis_cache.store))
    redis_cache.setex(key, 30, raw)
    compute = Mock(return_value=[])
    assert cache.cached_aggregate("regions", compute) == []
    assert cache.cached_aggregate("regions", compute) == []
    assert compute.call_count == 1


@pytest.mark.parametrize("operation", ["get", "setex"])
def test_redis_error_serves_database(redis_cache, monkeypatch, operation):
    monkeypatch.setattr(redis_cache, operation, Mock(side_effect=ConnectionError("test outage")))
    assert cache.cached_aggregate("regions", lambda: []) == []


def test_missing_redis_and_disabled_cache(monkeypatch, redis_cache):
    monkeypatch.setattr(cache, "get_redis", lambda: None)
    assert cache.cached_aggregate("regions", lambda: []) == []
    monkeypatch.setattr(cache.settings, "dashboard_cache_ttl_seconds", 0)
    monkeypatch.setattr(cache, "get_redis", Mock(side_effect=AssertionError("cache disabled")))
    assert cache.cached_aggregate("regions", lambda: []) == []


def test_failed_database_result_is_not_cached(redis_cache):
    with pytest.raises(RuntimeError, match="database"):
        cache.cached_aggregate("regions", Mock(side_effect=RuntimeError("database")))
    assert not redis_cache.store
    assert cache.cached_aggregate("regions", lambda: []) == []


def test_source_database_has_separate_namespace(redis_cache, monkeypatch):
    compute = Mock(return_value=[])
    cache.cached_aggregate("regions", compute)
    monkeypatch.setattr(cache.settings, "postgres_db", "another_test_source")
    cache.cached_aggregate("regions", compute)
    assert compute.call_count == 2
    assert len(redis_cache.store) == 2


def test_user_scoped_endpoint_names_bypass_shared_cache(redis_cache):
    for name in ("activity-feed", "governance-summary", "signal-trends", "cost"):
        compute = Mock(side_effect=[{"user": "a"}, {"user": "b"}])
        assert cache.cached_aggregate(name, compute) == {"user": "a"}
        assert cache.cached_aggregate(name, compute) == {"user": "b"}
    assert not redis_cache.store


def test_concurrent_cold_requests_compute_once(redis_cache):
    ready = Barrier(12)
    computing = Event()
    release = Event()
    def compute():
        computing.set()
        assert release.wait(5)
        return []
    counted = Mock(side_effect=compute)
    def request():
        ready.wait(timeout=5)
        return cache.cached_aggregate("regions", counted)
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(request) for _ in range(12)]
        try:
            assert computing.wait(5)
        finally:
            release.set()
        assert all(future.result(timeout=5) == [] for future in futures)
    assert counted.call_count == 1


def test_cache_hit_does_not_bypass_api_authorization(api_client, db, auth_header, monkeypatch, redis_cache):
    # api_client disables caching by default; explicitly enable this integration.
    monkeypatch.setattr(cache.settings, "dashboard_cache_ttl_seconds", 30)
    admin = User(username="cache-admin", password_hash="unused", role="admin")
    viewer = User(username="cache-viewer", password_hash="unused", role="viewer")
    db.add_all([admin, viewer])
    db.commit()
    compute = Mock(return_value=[])
    monkeypatch.setattr("app.services.dashboard_service.get_region_stats", compute)
    assert api_client.get("/api/dashboard/regions", headers=auth_header(admin)).status_code == 200
    assert api_client.get("/api/dashboard/regions", headers=auth_header(admin)).status_code == 200
    assert compute.call_count == 1
    assert api_client.get("/api/dashboard/regions", headers=auth_header(viewer)).status_code == 403
    assert api_client.get("/api/dashboard/regions").status_code == 401
    assert compute.call_count == 1
