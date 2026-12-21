"""Liveness/readiness behavior for the process and its database dependency."""
from __future__ import annotations

import asyncio
import json


def _body(response):
    return json.loads(response.body)


def test_liveness_does_not_probe_dependencies():
    from app import main

    assert asyncio.run(main.liveness()) == {
        "code": 0,
        "message": "ok",
        "data": {"status": "alive"},
    }


def test_readiness_is_healthy_when_database_query_succeeds(monkeypatch):
    from app import main

    calls = []

    class Session:
        def execute(self, statement):
            calls.append(str(statement))

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(main, "SessionLocal", Session)
    assert asyncio.run(main.readiness()) == {
        "code": 0,
        "message": "ok",
        "data": {"status": "healthy"},
    }
    assert calls == ["SELECT 1", "closed"]


def test_readiness_returns_503_without_dependency_details(monkeypatch):
    from app import main

    def unavailable():
        raise RuntimeError("postgres host name and secret details")

    monkeypatch.setattr(main, "SessionLocal", unavailable)
    response = asyncio.run(main.readiness())
    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
    assert _body(response) == {
        "code": 503,
        "message": "service unavailable",
        "data": {"status": "unready"},
    }
    assert "secret" not in response.body.decode()


def test_lifespan_refuses_to_serve_after_database_bootstrap_failure(monkeypatch):
    import pytest
    from app import main
    from app.database import init_db

    monkeypatch.setattr(init_db, "assert_schema_current", lambda: (_ for _ in ()).throw(RuntimeError("database unavailable")))
    monkeypatch.setattr(main, "start_scheduler", lambda: pytest.fail("scheduler must not start"))

    async def scenario():
        with pytest.raises(RuntimeError, match="database unavailable"):
            async with main.lifespan(main.app):
                pass

    asyncio.run(scenario())
