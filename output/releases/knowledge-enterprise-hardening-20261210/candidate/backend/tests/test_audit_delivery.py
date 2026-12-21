"""Real ASGI capture and durable audit delivery without external services."""
import asyncio
import json
import stat
import time
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI, Body, Request
from fastapi.responses import JSONResponse

from app.core import audit_writer as delivery
from app.middleware import operation_log as audit


@pytest.fixture
def captured(monkeypatch):
    sink = AsyncMock()
    monkeypatch.setattr(audit, "_writer", sink)
    monkeypatch.setattr(audit.settings, "operation_audit_enabled", True)
    monkeypatch.setattr(audit.settings, "trusted_proxy_cidrs", "")
    return sink


def test_real_fastapi_failure_captures_redacted_details(captured):
    async def scenario():
        app = FastAPI()
        app.add_middleware(audit.OperationLogMiddleware)

        @app.post("/api/check")
        async def reject(body: dict = Body(...)):
            return JSONResponse({"message": "update rejected", "credentials": {"token": "response-secret"}}, status_code=400)

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/check", json={"name": "check", "password": "request-secret"})
        assert response.json()["credentials"]["token"] == "response-secret"
        row = captured.submit.call_args.args[0]
        assert row["status_code"] == 400
        assert row["request_params"]["body"]["password"] == "***"
        assert json.loads(row["error_detail"]) == {"message": "update rejected", "credentials": "***"}
        assert "secret" not in json.dumps(row)
    asyncio.run(scenario())


def test_real_validation_error_does_not_record_echoed_input(captured):
    async def scenario():
        app = FastAPI()
        app.add_middleware(audit.OperationLogMiddleware)

        @app.post("/api/check")
        async def endpoint(value: int = Body(...)):
            return value

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/check", json={"password": "request-secret"})
        assert response.status_code == 422
        row = captured.submit.call_args.args[0]
        assert "request-secret" not in json.dumps(row)
        assert json.loads(row["error_detail"])["detail"][0]["input"] == "***"
    asyncio.run(scenario())


def test_audit_uses_generated_response_request_id(captured):
    from app.main import CorrelatedFastAPI

    async def scenario():
        app = CorrelatedFastAPI()
        app.add_middleware(audit.OperationLogMiddleware)

        @app.post("/api/check")
        async def endpoint(body: dict = Body(...)):
            return {"ok": True}

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/check", headers={"X-Request-ID": "forged"},
                                         json={"request_id": "body-forged", "password": "secret"})
        row = captured.submit.call_args.args[0]
        assert row["request_params"]["request_id"] == response.headers["x-request-id"]
        assert row["request_params"]["request_id"] not in {"forged", "body-forged"}
        assert row["request_params"]["body"]["password"] == "***"
    asyncio.run(scenario())


def test_successful_endpoint_change_is_captured_redacted_and_bounded(captured):
    from app.core.audit_change import record_audit_change

    async def scenario():
        app = FastAPI()
        app.add_middleware(audit.OperationLogMiddleware)

        @app.put("/api/users/7/role")
        async def update_role(request: Request):
            record_audit_change(
                request,
                entity="user",
                entity_id=7,
                before={"role": "operator", "password": "never-store"},
                after={"role": "admin", "token": "never-store"},
            )
            return {"ok": True}

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.put("/api/users/7/role")
        assert response.status_code == 200
        row = captured.submit.call_args.args[0]
        change = row["request_params"]["changes"][0]
        assert change["before"]["role"] == "operator"
        assert change["after"]["role"] == "admin"
        assert change["before"]["password"] == "***"
        assert change["after"]["token"] == "***"
        assert "never-store" not in json.dumps(row)

    asyncio.run(scenario())


@pytest.mark.parametrize("large_snapshot", [False, True])
def test_batch_audit_reports_real_count_when_snapshots_are_truncated(captured, large_snapshot):
    from app.core.audit_change import record_audit_change

    async def scenario():
        app = FastAPI()
        app.add_middleware(audit.OperationLogMiddleware)

        @app.post("/api/batch")
        async def batch(request: Request):
            for entity_id in range(60):
                record_audit_change(request, entity="row", entity_id=entity_id, before=None,
                                    after={"status": "x" * 500 if large_snapshot else "closed"})
            return {"ok": True}

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post("/api/batch")).status_code == 200
        params = captured.submit.call_args.args[0]["request_params"]
        assert params["change_count"] == 60
        assert params["changes_truncated"] is True
        if large_snapshot:
            assert params["truncated"] is True
        else:
            assert len(params["changes"]) == 50

    asyncio.run(scenario())


def test_complete_supported_grant_batch_remains_below_operation_log_cap(captured):
    from app.api.permissions import MAX_COMPLETE_BATCH_GRANTS
    from app.core.audit_change import record_audit_change

    async def scenario():
        app = FastAPI()
        app.add_middleware(audit.OperationLogMiddleware)

        @app.post("/api/ops/permissions/batch-grant")
        async def batch(request: Request):
            grants = [
                {
                    "id": index, "subject_type": "user", "subject_id": 1000 + index,
                    "resource_id": 2000 + index, "permission": "view",
                    "status": "active", "granted_by": 1,
                }
                for index in range(MAX_COMPLETE_BATCH_GRANTS)
            ]
            record_audit_change(
                request, entity="ops_resource_grant_batch", entity_id="user",
                before={"grants": []},
                after={"created_count": len(grants), "grants": grants, "grants_truncated": False},
            )
            return {"ok": True}

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post("/api/ops/permissions/batch-grant")).status_code == 200
        params = captured.submit.call_args.args[0]["request_params"]
        assert params.get("truncated") is None
        change = params["changes"][0]["after"]
        assert len(change["grants"]) == MAX_COMPLETE_BATCH_GRANTS
        assert change["grants_truncated"] is False

    asyncio.run(scenario())


@pytest.mark.parametrize("suffix", ["", "/stream", "/download"])
def test_sensitive_pod_log_reads_are_audited(captured, suffix):
    async def scenario():
        app = FastAPI()
        app.add_middleware(audit.OperationLogMiddleware)
        path = f"/api/kubernetes/clusters/41/pods/production/api-7/logs{suffix}"
        async def read_pod_log():
            return {"code": 0, "data": {"content": "synthetic log content"}}
        app.add_api_route(path, read_pod_log, methods=["GET"])

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(path)
        assert response.status_code == 200
        row = captured.submit.call_args.args[0]
        assert row["method"] == "GET"
        assert row["request_path"] == path
    asyncio.run(scenario())


async def exchange(captured, *, chunks, status=400, headers=None, incoming=None, fail=False):
    incoming = list(incoming or [{"type": "http.request", "body": b"", "more_body": False}])
    messages = [{"type": "http.response.start", "status": status,
                 "headers": headers or [(b"content-type", b"application/json"), (b"x-test", b"unchanged")]}]
    messages += [{"type": "http.response.body", "body": chunk, "more_body": index < len(chunks)-1}
                 for index, chunk in enumerate(chunks)]
    seen = []

    async def app(scope, receive, send):
        while (await receive()).get("more_body"):
            pass
        for message in messages:
            await send(message)
        if fail:
            raise RuntimeError("do not log this secret")

    async def receive():
        return incoming.pop(0)

    async def send(message):
        seen.append(message)

    scope = {"type": "http", "method": "POST", "path": "/api/check", "headers": [],
             "query_string": b"", "client": ("198.51.100.8", 1000), "server": ("test", 80), "scheme": "http"}
    handler = audit.OperationLogMiddleware(app)
    if fail:
        with pytest.raises(RuntimeError):
            await handler(scope, receive, send)
    else:
        await handler(scope, receive, send)
    assert seen == messages
    return captured.submit.call_args.args[0]


def test_split_error_stream_is_preserved_and_redacted(captured):
    row = asyncio.run(exchange(captured, chunks=[b'{"message":"failed","pass', b'word":"hidden"}']))
    assert json.loads(row["error_detail"]) == {"message": "failed", "password": "***"}


@pytest.mark.parametrize("chunks,headers,expected", [
    ([b'x' * (audit._MAX_BODY_BYTES + 1)], None, "<error response exceeds capture limit>"),
    ([b'password=hidden'], [(b'content-type', b'text/plain')], "<non-json error response>"),
    ([b'{"password":"hidden"'], None, "<invalid JSON error response>"),
    ([b''], None, None),
])
def test_unstructured_and_oversized_errors_are_not_logged_raw(captured, chunks, headers, expected):
    row = asyncio.run(exchange(captured, chunks=chunks, headers=headers))
    assert row["error_detail"] == expected


def test_success_body_not_captured(captured):
    row = asyncio.run(exchange(captured, chunks=[b'{"token":"secret"}'], status=200))
    assert row["error_detail"] is None


def test_large_request_is_forwarded_and_only_size_is_logged(captured):
    incoming = [{"type": "http.request", "body": b'x' * audit._MAX_BODY_BYTES, "more_body": True},
                {"type": "http.request", "body": b'secret', "more_body": False}]
    row = asyncio.run(exchange(captured, chunks=[b'{}'], incoming=incoming))
    assert row["request_params"]["body"].endswith("bytes, not recorded>")
    assert "secret" not in json.dumps(row)


def test_unhandled_exception_still_submits_audit(captured):
    row = asyncio.run(exchange(captured, chunks=[], fail=True))
    assert row["error_detail"] == "<response interrupted>"


def test_enqueue_failure_is_visible_but_does_not_change_response(captured, caplog):
    captured.submit.side_effect = OSError("disk full")
    asyncio.run(exchange(captured, chunks=[b'{}']))
    assert "audit durable enqueue failed (OSError)" in caplog.text


async def wait_until(predicate):
    async with asyncio.timeout(5):
        while not predicate():
            await asyncio.sleep(0.01)


def test_durable_acceptance_and_shutdown_drain(tmp_path):
    writer = delivery.AuditWriter(tmp_path / "spool")
    saved = []
    writer._persist = lambda batch: saved.extend(batch)

    async def scenario():
        await writer.submit({"operation": "first"})
        await writer.submit({"operation": "second"})
        await writer.close()
    asyncio.run(scenario())
    assert {row["operation"] for row in saved} == {"first", "second"}
    assert not list(writer.directory.glob("*.json"))
    assert stat.S_IMODE(writer.directory.stat().st_mode) == 0o700
    assert all(row["created_at"].tzinfo is not None for row in saved)


def test_failure_retains_batch_then_retries(tmp_path):
    writer = delivery.AuditWriter(tmp_path)
    saved, attempts = [], []

    def persist(batch):
        attempts.append(batch)
        if len(attempts) == 1:
            raise RuntimeError("database down")
        saved.extend(batch)
    writer._persist = persist

    async def scenario():
        await writer.submit({"operation": "keep-me"})
        await wait_until(lambda: len(attempts) == 1)
        assert len(list(tmp_path.glob("*.json"))) == 1
        await wait_until(lambda: bool(saved))
        await writer.close()
    asyncio.run(scenario())
    assert len(saved) == 1
    assert attempts[0] == attempts[1]
    assert not list(tmp_path.glob("*.json"))


def test_restart_replays_accepted_records_with_original_time(tmp_path):
    first = delivery.AuditWriter(tmp_path)
    first._append({"operation": "before-restart", "created_at": "2026-09-11T01:00:00+00:00"})
    assert stat.S_IMODE(next(tmp_path.glob("*.json")).stat().st_mode) == 0o600
    saved = []
    second = delivery.AuditWriter(tmp_path)
    second._persist = lambda batch: saved.extend(batch)

    async def scenario():
        second.start()
        await second.close()
    asyncio.run(scenario())
    assert saved[0]["operation"] == "before-restart"
    assert saved[0]["created_at"].isoformat() == "2026-09-11T01:00:00+00:00"


def test_outage_shutdown_retains_files(tmp_path):
    writer = delivery.AuditWriter(tmp_path)
    writer._persist = lambda _: (_ for _ in ()).throw(RuntimeError("down"))

    async def scenario():
        await writer.submit({"operation": "pending"})
        await writer.close()
    asyncio.run(scenario())
    assert len(list(tmp_path.glob("*.json"))) == 1
    assert writer._task.done()


def test_batch_limit_does_not_drop_overflow(tmp_path, monkeypatch):
    monkeypatch.setattr(delivery, "_BATCH_SIZE", 2)
    writer = delivery.AuditWriter(tmp_path)
    saved = []
    writer._persist = lambda batch: saved.extend(batch)
    for index in range(7):
        writer._append({"operation": str(index)})

    async def scenario():
        writer.start()
        await writer.close()
    asyncio.run(scenario())
    assert len(saved) == 7
    assert {row["operation"] for row in saved} == {str(i) for i in range(7)}


def test_concurrent_consumers_do_not_deliver_same_batch(tmp_path):
    first, second = delivery.AuditWriter(tmp_path), delivery.AuditWriter(tmp_path)
    saved = []

    def persist(batch):
        time.sleep(0.05)
        saved.extend(batch)
    first._persist = second._persist = persist
    first._append({"operation": "once"})

    async def scenario():
        return await asyncio.gather(asyncio.to_thread(first._deliver_batch), asyncio.to_thread(second._deliver_batch))
    assert sum(asyncio.run(scenario())) == 1
    assert len(saved) == 1


def test_corrupt_file_is_quarantined_without_losing_valid_records(tmp_path):
    writer = delivery.AuditWriter(tmp_path)
    saved = []
    writer._persist = lambda batch: saved.extend(batch)
    (tmp_path / "corrupt.json").write_text("incomplete")
    writer._append({"operation": "valid"})
    writer._deliver_batch()
    assert len(saved) == 1
    assert (tmp_path / "corrupt.invalid").exists()


def test_deleted_actor_does_not_block_outbox(db, session_factory, monkeypatch):
    from app.models.operation_log import OperationLog
    monkeypatch.setattr(delivery, "SessionLocal", session_factory)
    delivery.AuditWriter._persist([{"operation": "former actor", "user_id": 999999, "username": "deleted-user"}])
    row = db.query(OperationLog).one()
    assert row.user_id is None
    assert row.username == "deleted-user"


def test_shutdown_timeout_keeps_inflight_file(tmp_path):
    import threading
    writer = delivery.AuditWriter(tmp_path)
    entered, release = threading.Event(), threading.Event()

    def blocked(_):
        entered.set()
        release.wait(5)
        raise RuntimeError("database stalled")
    writer._persist = blocked

    async def scenario():
        await writer.submit({"operation": "pending"})
        await wait_until(entered.is_set)
        try:
            await writer.close(timeout=0.02)
            assert writer._task.done()
            assert len(list(tmp_path.glob("*.json"))) == 1
        finally:
            release.set()
    asyncio.run(scenario())


def test_startup_and_shutdown_wire_durable_writer(monkeypatch):
    from unittest.mock import Mock
    from app import main
    from app.database import init_db
    writer = Mock()
    writer.close = AsyncMock()
    monkeypatch.setattr(main, "audit_writer", writer)
    monkeypatch.setattr(main.settings, "operation_audit_enabled", True)
    monkeypatch.setattr(init_db, "main", lambda **_kwargs: None)
    monkeypatch.setattr(init_db, "assert_schema_current", lambda: None)
    monkeypatch.setattr(main, "start_scheduler", lambda: None)
    monkeypatch.setattr(main, "shutdown_scheduler", lambda: None)

    async def scenario():
        async with main.lifespan(main.app):
            writer.start.assert_called_once()
        writer.close.assert_awaited_once()
    asyncio.run(scenario())


def test_deeply_nested_error_remains_bounded(captured):
    row = asyncio.run(exchange(captured, chunks=[b'[' * 2000 + b'"sensitive-body"' + b']' * 2000]))
    assert row["error_detail"] is not None
    assert len(row["error_detail"]) < 200
    assert "sensitive-body" not in row["error_detail"]


def test_nonfinite_json_does_not_poison_database_batch():
    assert audit.sanitize({"value": float("nan")}) == {"value": "<non-finite number>"}
