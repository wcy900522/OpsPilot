"""Shared test fixtures.

By default tests run on a throwaway SQLite file, which is fast and needs no
services. Set ``TEST_DATABASE_URL`` to run the same tests against a real
PostgreSQL instead::

    TEST_DATABASE_URL=postgresql+psycopg2://cloudcmdb:PASS@localhost:5432/cloudcmdb_test \\
        .venv/bin/python -m pytest tests/ -q

This matters because SQLite silently *degrades* several constructs the
production code relies on — JSONB ``->>`` via ``.astext``, ``gin_trgm_ops``
indexes, ``FOR UPDATE SKIP LOCKED``, ``NUMERIC`` semantics. A suite that is
green only on SQLite does not prove the query actually works in production, and
the object-level authorization checks are exactly the kind of query where a
silent degradation would be a security hole rather than a bug.

Schema is created once per session. Each test runs inside a transaction that is
rolled back afterwards, so tests stay isolated without paying for 26 ``CREATE
TABLE`` statements each.
"""
from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.database.base import Base

# Importing the model modules registers every table on ``Base.metadata``.
# Without this, ``create_all`` would silently build a partial schema.
import app.models  # noqa: F401


def _database_url(tmp_path_factory) -> str:
    configured = os.environ.get("TEST_DATABASE_URL", "").strip()
    if configured:
        _assert_safe_target(configured)
        return configured
    path = tmp_path_factory.mktemp("db") / "test.db"
    return f"sqlite:///{path}"


def _assert_safe_target(url: str) -> None:
    """Refuse to run against anything that is not obviously a test database.

    The ``engine`` fixture calls ``drop_all``. One mistyped environment variable
    would otherwise wipe a real database, so the database name must opt in by
    carrying a test marker.
    """
    name = make_url(url).database or ""
    leaf = name.rsplit("/", 1)[-1].lower()
    if not any(marker in leaf for marker in ("test", "ci", "tmp")):
        raise pytest.UsageError(
            f"TEST_DATABASE_URL points at database {name!r}, which is not marked as a "
            "test database. The test suite drops and recreates every table — refusing "
            "to run. Name the database with 'test' in it (e.g. cloudcmdb_test)."
        )


@pytest.fixture(scope="session")
def db_url(tmp_path_factory) -> str:
    return _database_url(tmp_path_factory)


@pytest.fixture(scope="session")
def is_postgres(db_url: str) -> bool:
    return db_url.startswith("postgresql")


@pytest.fixture(scope="session")
def engine(db_url: str):
    engine = create_engine(db_url, future=True)
    if db_url.startswith("sqlite"):
        # Foreign keys are off by default in SQLite, which would let the tests
        # pass on data PostgreSQL would reject.
        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_connection, _record):  # pragma: no cover - wiring
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
            # pysqlite does not emit BEGIN on its own and commits DDL
            # implicitly, which breaks the SAVEPOINT-based rollback isolation
            # below (data from one test would survive into the next). This is
            # the documented SQLAlchemy workaround: take transaction control
            # away from the driver and issue BEGIN ourselves.
            dbapi_connection.isolation_level = None

        @event.listens_for(engine, "begin")
        def _begin(conn):  # pragma: no cover - wiring
            conn.exec_driver_sql("BEGIN")

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def db_connection(engine):
    """A connection with an open transaction that is rolled back after the test."""
    connection = engine.connect()
    transaction = connection.begin()
    try:
        yield connection
    finally:
        transaction.rollback()
        connection.close()


@pytest.fixture
def session_factory(db_connection):
    """Sessionmaker bound to the test's connection.

    Code under test that opens its *own* session (``SessionLocal()``) must be
    pointed at this, or it would run on a second connection and not see the
    uncommitted test data.
    """
    return sessionmaker(
        bind=db_connection,
        future=True,
        join_transaction_mode="create_savepoint",
    )


@pytest.fixture
def db(session_factory) -> Session:
    """Session for tests. ``commit()`` works and is undone after the test."""
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


# --------------------------------------------------------------------------- #
# API-layer harness
#
# Audit finding P1-06: 497 endpoints had no endpoint-level authorization
# regression coverage at all, which is why the automation BOLA and the user
# privilege-escalation path went unnoticed for so long. Service-layer tests
# cannot catch a route that simply forgot its guard — only a request through the
# real dependency chain can.
# --------------------------------------------------------------------------- #
@pytest.fixture
def security_redis(monkeypatch):
    """Use an isolated key namespace on Redis DB 15 when explicitly configured."""
    from app.services import auth_security_service
    from fake_redis import FakeRedis

    url = os.environ.get("TEST_REDIS_URL", "").strip()
    if not url:
        client = FakeRedis()
        monkeypatch.setattr(auth_security_service, "get_redis", lambda: client)
        yield client
        return

    from redis import Redis
    from urllib.parse import urlsplit

    parsed = urlsplit(url)
    if parsed.scheme not in {"redis", "rediss"} or parsed.path != "/15":
        raise pytest.UsageError("TEST_REDIS_URL must explicitly select test DB 15")
    client = Redis.from_url(url, decode_responses=True, socket_timeout=1, socket_connect_timeout=1)
    client.ping()
    prefix = f"opspilot-test:{uuid.uuid4().hex}:"
    for name in ("_FAIL_KEY", "_LOCK_KEY", "_REVOKED_KEY", "_EPOCH_KEY"):
        monkeypatch.setattr(auth_security_service, name, prefix + getattr(auth_security_service, name))
    monkeypatch.setattr(auth_security_service, "get_redis", lambda: client)
    try:
        yield client
    finally:
        keys = list(client.scan_iter(match=prefix + "*"))
        if keys:
            client.delete(*keys)
        client.close()


@pytest.fixture
def api_client(session_factory, monkeypatch, security_redis):
    """FastAPI ``TestClient`` wired to the test database.

    Deliberately constructed *without* the context-manager form so Starlette
    does not run the lifespan: startup would seed the database, launch
    APScheduler and start probing real clusters.
    """
    from fastapi.testclient import TestClient

    from app.database.session import get_db
    from app.main import app
    from app.core import audit_writer
    from app.core.config import settings as app_settings

    def _override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    # The audit writer opens its own SessionLocal, which would reach the
    # real database configured in .env rather than the test one.
    monkeypatch.setattr(app_settings, "operation_audit_enabled", False)
    monkeypatch.setattr(app_settings, "dashboard_cache_ttl_seconds", 0)
    monkeypatch.setattr(audit_writer, "SessionLocal", session_factory)
    # Rate limiting and revocation are Redis-backed; keep them exercised but
    # in-memory rather than skipped, so fail-open cannot mask a missing check.
    # One shared instance: a fresh client per call would lose the revocation
    # markers between requests and make logout look like it worked.

    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def auth_header():
    """``lambda user: {...}`` producing a valid bearer header for that user."""
    from app.core.security import create_access_token

    def _header(user) -> dict[str, str]:
        token = create_access_token(
            user.id, extra_claims={"username": user.username, "role": user.role}
        )
        return {"Authorization": f"Bearer {token}"}

    return _header
