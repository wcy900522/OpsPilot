"""Safe committed audit records for archive and saved-query creation."""
import json
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.orm import Session

from app.middleware import operation_log as audit
from app.api import log_center
from app.models.log_center import LogArchive, LogProviderConfig, LogSavedQuery, LogSourceConfig
from app.models.user import User
from app.services.log_center_service import LogCenterService


@pytest.fixture
def actor(db):
    user = User(username="log-retention-audit", password_hash="unused", role="admin", is_active=True)
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def audit_sink(api_client, monkeypatch):
    sink = AsyncMock()
    monkeypatch.setattr(audit, "_writer", sink)
    monkeypatch.setattr(audit.settings, "operation_audit_enabled", True)
    return sink


CASES = [
    ("/api/log-center/providers", LogProviderConfig, "log_provider", "新增日志Provider", {
        "name": "provider", "provider_type": "loki", "base_url": "https://provider-secret.test",
        "token": "token-secret", "labels": {"query": "query-secret"},
    }),
    ("/api/log-center/sources", LogSourceConfig, "log_source", "新增日志源", {
        "name": "source", "source_type": "custom", "path_pattern": "/secret/source",
        "query_template": "query-secret", "labels": {"query": "query-secret"},
    }),
    ("/api/log-center/archives", LogArchive, "log_archive", "创建日志归档任务", {
        "name": "archive", "provider_id": None, "storage_type": "minio", "storage_path": "/secret/archive",
        "scope": {"query": "query-secret"}, "compression": "tar.gz",
    }),
    ("/api/log-center/saved-queries", LogSavedQuery, "log_saved_query", "保存日志查询", {
        "name": "saved", "description": "description-secret", "query": {"query": "query-secret"}, "is_public": True,
    }),
]


@pytest.mark.parametrize("path,model,entity,label,payload", CASES)
def test_create_records_allowlisted_snapshot(api_client, audit_sink, db, auth_header, actor, path, model, entity, label, payload):
    response = api_client.post(path, headers=auth_header(actor), json=payload)
    assert response.status_code == 200, response.text
    row_id = response.json()["data"]["id"]
    assert db.get(model, row_id)
    record = audit_sink.submit.call_args.args[0]
    change = record["request_params"]["changes"][0]
    assert record["operation"] == label
    assert change["entity"] == entity and change["entity_id"] == row_id and change["before"] is None
    assert "-secret" not in json.dumps(record)
    assert "/secret/archive" not in json.dumps(record)


@pytest.mark.parametrize("path,model,entity,label,payload", CASES)
def test_rejected_create_redacts_freeform_inputs(api_client, audit_sink, auth_header, actor, path, model, entity, label, payload):
    response = api_client.post(path + "?scope=query-secret", headers=auth_header(actor), json={**payload, "name": {"value": "nested-secret"}})
    assert response.status_code == 422
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "secret" not in json.dumps(record)


@pytest.mark.parametrize("path,model,entity,label,payload", CASES)
def test_snapshot_survives_response_refresh_failure(api_client, audit_sink, db, monkeypatch, auth_header, actor, path, model, entity, label, payload):
    original_refresh = Session.refresh

    def fail_refresh(session, instance, *args, **kwargs):
        if isinstance(instance, model):
            raise RuntimeError("response refresh failed")
        return original_refresh(session, instance, *args, **kwargs)

    monkeypatch.setattr(Session, "refresh", fail_refresh)
    response = api_client.post(path, headers=auth_header(actor), json=payload)
    assert response.status_code == 500
    record = audit_sink.submit.call_args.args[0]
    change = record["request_params"]["changes"][0]
    assert change["entity"] == entity
    db.expire_all()
    assert db.get(model, change["entity_id"]).name == payload["name"]
    assert "secret" not in json.dumps(record)


@pytest.mark.parametrize("fails", [False, True])
def test_provider_connection_test_records_safe_committed_outcome(api_client, audit_sink, db, monkeypatch, auth_header, actor, fails):
    provider = LogProviderConfig(name=f"provider-{fails}", provider_type="loki", base_url="https://provider-secret.test")
    db.add(provider)
    db.commit()

    class FakeClient:
        def __init__(self, _provider):
            pass

        def test(self):
            if fails:
                raise RuntimeError("transport-secret")
            return {"response": "response-secret"}

    monkeypatch.setattr(log_center, "LogCenterService", LogCenterService)
    monkeypatch.setattr("app.services.log_center_service.LogProviderClient", FakeClient)
    response = api_client.post(f"/api/log-center/providers/{provider.id}/test", headers=auth_header(actor))
    assert response.status_code == (502 if fails else 200)
    record = audit_sink.submit.call_args.args[0]
    assert record["operation"] == "测试日志Provider连接"
    change = record["request_params"]["changes"][0]
    assert change["entity"] == "log_provider_runtime"
    assert change["after"]["delivered"] is not fails
    assert "secret" not in json.dumps(record)


def test_provider_connection_commit_failure_has_no_success_snapshot(db, monkeypatch):
    provider = LogProviderConfig(name="commit-provider", provider_type="loki", base_url="https://provider.test")
    db.add(provider)
    db.commit()

    class FakeClient:
        def __init__(self, _provider):
            pass

        def test(self):
            return {"status": "active"}

    monkeypatch.setattr("app.services.log_center_service.LogProviderClient", FakeClient)
    monkeypatch.setattr(db, "commit", lambda: (_ for _ in ()).throw(RuntimeError("commit failed")))
    changes = []
    with pytest.raises(RuntimeError, match="commit failed"):
        LogCenterService.test_provider(db, provider.id, audit_changes=changes)
    assert changes == []
    db.rollback()


def test_private_saved_queries_are_scoped_to_their_creator(db):
    owner = User(username="saved-query-owner", password_hash="unused", is_active=True)
    viewer = User(username="saved-query-viewer", password_hash="unused", is_active=True)
    db.add_all([owner, viewer])
    db.commit()
    own_private = LogSavedQuery(
        name="viewer-private", query={"query": "viewer only"}, is_public=False, created_by=viewer.id,
    )
    foreign_private = LogSavedQuery(
        name="owner-private", query={"query": "private incident selector"}, is_public=False, created_by=owner.id,
    )
    shared = LogSavedQuery(
        name="owner-shared", query={"query": "shared selector"}, is_public=True, created_by=owner.id,
    )
    db.add_all([own_private, foreign_private, shared])
    db.commit()

    page = log_center.list_saved_queries(page=1, page_size=20, db=db, user=viewer).data

    assert page.total == 2
    assert {item.id for item in page.items} == {own_private.id, shared.id}
    assert foreign_private.id not in {item.id for item in page.items}
