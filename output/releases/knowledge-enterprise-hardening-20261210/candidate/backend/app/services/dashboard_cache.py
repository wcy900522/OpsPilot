"""Short-lived cache for permission-independent dashboard aggregates only."""
from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from threading import Lock

from fastapi.encoders import jsonable_encoder
from pydantic import TypeAdapter, ValidationError

from app.core.config import settings
from app.core.redis_client import get_redis
from app.schemas.dashboard import (
    CloudDistributionItem, OperationsSummaryOut, RegionStat, ResourceTypeStat, SummaryOut,
)

logger = logging.getLogger(__name__)
# Bound locks to the fixed endpoint set, never attacker-controlled query keys.
_schemas = {
    "summary": TypeAdapter(SummaryOut),
    "operations-summary": TypeAdapter(OperationsSummaryOut),
    "cloud": TypeAdapter(list[CloudDistributionItem]),
    "types": TypeAdapter(list[ResourceTypeStat]),
    "regions": TypeAdapter(list[RegionStat]),
}
_locks = {name: Lock() for name in _schemas}


def _read(client, key: str, name: str):
    raw = client.get(key)
    if raw is None:
        return None
    try:
        # Treat stale/incompatible values as misses so a previous release or a
        # corrupt cache cannot turn a healthy database response into HTTP 500.
        value = _schemas[name].validate_json(raw)
        return _schemas[name].dump_python(value, mode="json")
    except (ValidationError, ValueError, TypeError):
        logger.warning("Invalid Dashboard cache entry for %s; rebuilding", name)
        return None


def cached_aggregate(name: str, compute: Callable):
    ttl = settings.dashboard_cache_ttl_seconds
    if ttl == 0 or name not in _locks:
        return compute()
    # Namespaced by source database, with no password in the key.
    source = f"{settings.postgres_host}:{settings.postgres_port}/{settings.postgres_db}"
    namespace = hashlib.sha256(source.encode()).hexdigest()[:16]
    key = f"dashboard:v2:{namespace}:{name}"
    client = get_redis()
    if client is None:
        return compute()
    try:
        cached = _read(client, key, name)
        if cached is not None:
            return cached
    except Exception:
        logger.warning("Dashboard cache unavailable; reading database")
        return compute()
    # Coalesce concurrent misses in this worker; Redis shares completed values
    # across workers. Cold starts in different workers may each compute once.
    with _locks[name]:
        try:
            cached = _read(client, key, name)
            if cached is not None:
                return cached
        except Exception:
            return compute()
        value = compute()  # Database errors propagate and are never cached.
        try:
            client.setex(key, ttl, json.dumps(jsonable_encoder(value), allow_nan=False))
        except Exception:
            logger.warning("Dashboard cache write failed; serving database result")
        return value
