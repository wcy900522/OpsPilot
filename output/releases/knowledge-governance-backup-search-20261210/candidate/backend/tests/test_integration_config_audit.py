"""Integration configuration mutations must leave safe, committed audit snapshots."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.api import log_center, monitoring
from app.middleware import operation_log as audit
from app.models.log_center import LogProviderConfig, LogSourceConfig
from app.models.monitoring import MonitorAlert, MonitorAlertRule, MonitorAnnotation, MonitorDatasource, MonitorNotification
from app.models.user import User
from app.schemas.log_center import LogProviderCreate, LogProviderUpdate, LogSourceCreate, LogSourceUpdate
from app.schemas.monitoring import AlertRuleCreate, AlertRuleUpdate, DatasourceCreate, DatasourceUpdate, NotificationCreate, NotificationUpdate
from app.schemas.monitoring import AlertActionRequest
from app.core.exceptions import AppException
from app.services.monitoring_service import MonitoringService


CASES = [
    ("/api/monitoring/datasources", MonitorDatasource, "monitor_datasource", "监控数据源",
     {"datasource_type": "prometheus", "base_url": "https://example.com/url-secret",
      "password": "password-secret", "token": "token-secret", "labels": {"note": "label-secret"}}),
    ("/api/monitoring/notifications", MonitorNotification, "monitor_notification", "通知渠道",
     {"channel_type": "webhook", "config": {"webhook": "https://example.com/hook-secret", "note": "config-secret"},
      "policy": {"note": "policy-secret"}}),
    ("/api/log-center/providers", LogProviderConfig, "log_provider", "日志Provider",
     {"provider_type": "loki", "base_url": "https://example.com/url-secret",
      "password": "password-secret", "token": "token-secret", "labels": {"note": "label-secret"},
      "index_pattern": "index-secret"}),
    ("/api/monitoring/alert-rules", MonitorAlertRule, "monitor_alert_rule", "告警规则",
     {"promql": 'up{instance="expression-secret"}', "labels": {"note": "label-secret"},
      "annotations": {"note": "annotation-secret"}}),
    ("/api/log-center/sources", LogSourceConfig, "log_source", "日志源",
     {"source_type": "custom", "query_template": "query-secret", "path_pattern": "/path-secret",
      "labels": {"note": "label-secret"}}),
]


@pytest.fixture
def audit_sink(api_client, monkeypatch):
    # Keep real routes, authorization, services and DB commits. Only replace delivery.
    sink = AsyncMock()
    monkeypatch.setattr(audit, "_writer", sink)
    monkeypatch.setattr(audit.settings, "operation_audit_enabled", True)
    return sink


def make_user(db, role="admin"):
    user = User(username=f"integration-audit-{role}", password_hash="unused", role=role, is_active=True)
    db.add(user)
    db.commit()
    return user


@pytest.mark.parametrize("path,model,entity,label,extra", CASES)
def test_configuration_lifecycle_records_safe_snapshots(api_client, audit_sink, db, auth_header,
                                                       path, model, entity, label, extra):
    headers = auth_header(make_user(db))
    response = api_client.post(path, headers=headers, json={"name": "before", **extra})
    assert response.status_code == 200, response.text
    row_id = response.json()["data"]["id"]
    stored = db.get(model, row_id)
    encrypted = [getattr(stored, field, None) for field in ("password_encrypted", "token_encrypted")]
    if model is MonitorNotification:
        encrypted.append(stored.config["webhook"]["__encrypted__"])
    response = api_client.put(f"{path}/{row_id}", headers=headers, json={"name": "after", "enabled": False})
    assert response.status_code == 200, response.text
    response = api_client.delete(f"{path}/{row_id}", headers=headers)
    assert response.status_code == 200, response.text
    db.refresh(stored)
    assert stored.is_deleted is True

    records = [call.args[0] for call in audit_sink.submit.call_args_list]
    assert len(records) == 3
    assert [r["operation"] for r in records] == [f"新增{label}", f"编辑{label}", f"删除{label}"]
    changes = [r["request_params"]["changes"][0] for r in records]
    assert all(c["entity"] == entity and c["entity_id"] == row_id for c in changes)
    assert changes[0]["before"] is None
    assert changes[0]["after"]["name"] == "before"
    assert changes[1]["before"]["name"] == "before"
    assert changes[1]["after"]["name"] == "after"
    assert changes[1]["before"]["enabled"] is True
    assert changes[1]["after"]["enabled"] is False
    assert changes[2]["before"]["name"] == "after"
    assert changes[2]["after"] == {"deleted": True}
    serialized = json.dumps(records)
    for secret in ["url-secret", "password-secret", "token-secret", "label-secret", "hook-secret",
                   "config-secret", "policy-secret", "index-secret", "expression-secret", "annotation-secret",
                   "query-secret", "path-secret", *filter(None, encrypted)]:
        assert secret not in serialized


@pytest.mark.parametrize("path,model,entity,label,extra", CASES)
@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_configuration_permission_denial_does_not_record_changes(api_client, audit_sink, db, auth_header,
                                                                path, model, entity, label, extra, method):
    headers = auth_header(make_user(db, "operator"))
    target = path if method == "post" else f"{path}/999999"
    response = api_client.request(method, target, headers=headers, json={"name": "denied", **extra})
    assert response.status_code == 403
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)
    assert db.query(model).count() == 0


@pytest.mark.parametrize("path,model,entity,label,extra", CASES)
@pytest.mark.parametrize("method", ["put", "delete"])
def test_missing_configuration_does_not_record_success(api_client, audit_sink, db, auth_header,
                                                      path, model, entity, label, extra, method):
    response = api_client.request(method, f"{path}/999999", headers=auth_header(make_user(db)),
                                  json={"name": "missing"})
    assert response.status_code == 404
    assert "changes" not in audit_sink.submit.call_args.args[0]["request_params"]


@pytest.mark.parametrize("path,model,entity,label,extra", CASES)
def test_configuration_validation_error_never_echoes_secrets(api_client, audit_sink, db, auth_header,
                                                           path, model, entity, label, extra):
    response = api_client.post(path, headers=auth_header(make_user(db)),
                               json={"name": {"value": "nested-secret"}, **extra})
    assert response.status_code == 422
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)


@pytest.mark.parametrize("path,model,entity,label,extra", CASES)
def test_configuration_audit_masks_non_object_body_and_query(path, model, entity, label, extra):
    request = Request({"type": "http", "method": "POST", "path": path, "headers": [],
                       "query_string": b"base_url=query-secret&name=safe", "server": ("test", 80), "scheme": "http"})
    params = audit.OperationLogMiddleware._params(request, b'["body-secret"]')
    assert params == {"query": {"base_url": "***", "name": "safe"}, "body": "***"}


@pytest.mark.parametrize("path,model,entity,label,extra", CASES)
def test_invalid_configuration_id_still_redacts_body(api_client, audit_sink, db, auth_header,
                                                    path, model, entity, label, extra):
    response = api_client.put(f"{path}/invalid-id", headers=auth_header(make_user(db)),
                              json={"name": "invalid-id", **extra})
    assert response.status_code == 422
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)


@pytest.mark.parametrize("path,model,entity,label,extra", CASES)
def test_oversized_configuration_body_keeps_query_redacted(api_client, audit_sink, db, auth_header,
                                                         path, model, entity, label, extra):
    response = api_client.post(path + "?base_url=query-secret", headers=auth_header(make_user(db)),
                               json={"name": "x" * (audit._MAX_BODY_BYTES + 1), **extra})
    assert response.status_code == 422
    record = audit_sink.submit.call_args.args[0]
    assert record["request_params"]["query"]["base_url"] == "***"
    assert "not recorded" in record["request_params"]["body"]
    assert "-secret" not in json.dumps(record)


@pytest.mark.parametrize("create,update,delete,create_schema,update_schema,id_field,extra", [
    (monitoring.create_datasource, monitoring.update_datasource, monitoring.delete_datasource,
     DatasourceCreate, DatasourceUpdate, "datasource_id", CASES[0][4]),
    (monitoring.create_notification, monitoring.update_notification, monitoring.delete_notification,
     NotificationCreate, NotificationUpdate, "notification_id", CASES[1][4]),
    (log_center.create_provider, log_center.update_provider, log_center.delete_provider,
     LogProviderCreate, LogProviderUpdate, "provider_id", CASES[2][4]),
    (monitoring.create_alert_rule, monitoring.update_alert_rule, monitoring.delete_alert_rule,
     AlertRuleCreate, AlertRuleUpdate, "rule_id", CASES[3][4]),
    (log_center.create_source, log_center.update_source, log_center.delete_source,
     LogSourceCreate, LogSourceUpdate, "source_id", CASES[4][4]),
])
@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_failed_commit_does_not_attach_success_snapshot(db, monkeypatch, create, update, delete,
                                                       create_schema, update_schema, id_field, extra, operation):
    user = make_user(db)
    payload = create_schema(name="commit-test", **extra)
    row_id = None
    if operation != "create":
        row_id = create(payload=payload, db=db, user=user).data.id
    request = SimpleNamespace(scope={})

    def fail_commit():
        raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="simulated commit failure"):
        if operation == "create":
            create(payload=payload, db=db, user=user, request=request)
        elif operation == "update":
            update(**{id_field: row_id}, payload=update_schema(name="changed"), db=db, user=user, request=request)
        else:
            delete(**{id_field: row_id}, db=db, user=user, request=request)
    assert not request.scope.get("state", {}).get("audit_changes")
    db.rollback()


@pytest.mark.parametrize("path,model,entity,label,extra", CASES)
@pytest.mark.parametrize("operation", ["create", "update"])
def test_committed_configuration_keeps_snapshot_when_response_refresh_fails(
    api_client, audit_sink, db, monkeypatch, auth_header, path, model, entity, label, extra, operation,
):
    headers = auth_header(make_user(db))
    target = path
    payload = {"name": "before", **extra}
    if operation == "update":
        response = api_client.post(path, headers=headers, json=payload)
        assert response.status_code == 200, response.text
        target = f"{path}/{response.json()['data']['id']}"
        payload = {"name": "after"}
    audit_sink.reset_mock()
    original_refresh = Session.refresh

    def fail_refresh(session, instance, *args, **kwargs):
        if isinstance(instance, model):
            raise RuntimeError("response refresh failed")
        return original_refresh(session, instance, *args, **kwargs)

    monkeypatch.setattr(Session, "refresh", fail_refresh)
    response = api_client.request("post" if operation == "create" else "put", target, headers=headers, json=payload)
    assert response.status_code == 500
    record = audit_sink.submit.call_args.args[0]
    change = record["request_params"]["changes"][0]
    assert change["entity"] == entity
    assert change["after"]["name"] == payload["name"]
    assert (change["before"] is None) == (operation == "create")
    db.expire_all()
    assert db.get(model, change["entity_id"]).name == payload["name"]
    assert "-secret" not in json.dumps(record)


def make_alert(db, fingerprint, *, deleted=False):
    row = MonitorAlert(fingerprint=fingerprint, name="external-secret", summary="summary-secret",
                       description="description-secret", labels={"note": "label-secret"},
                       annotations={"note": "annotation-secret"}, is_deleted=deleted)
    db.add(row)
    db.flush()
    return row


def test_alert_lifecycle_audits_only_targeted_active_rows(api_client, audit_sink, db, auth_header):
    user = make_user(db)
    first, second = make_alert(db, "first"), make_alert(db, "second")
    deleted, other = make_alert(db, "deleted", deleted=True), make_alert(db, "other")
    db.commit()
    ids = [first.id, first.id, second.id, deleted.id, 999999]
    headers = auth_header(user)
    previous = "firing"
    for action, status, label in [("ack", "acknowledged", "确认告警"),
                                   ("recover", "resolved", "恢复告警"), ("close", "closed", "关闭告警")]:
        response = api_client.post(f"/api/monitoring/alerts/{action}", headers=headers,
                                   json={"alert_ids": ids, "comment": "comment-secret"})
        assert response.status_code == 200, response.text
        assert response.json()["data"] == {"updated": 2, "dispatched": 0}
        record = audit_sink.submit.call_args.args[0]
        assert record["operation"] == label
        changes = record["request_params"]["changes"]
        assert {c["entity_id"] for c in changes} == {first.id, second.id}
        assert len(changes) == 2
        for change in changes:
            assert change["entity"] == "monitor_alert"
            assert change["before"]["status"] == previous
            assert change["after"]["status"] == status
            assert change["after"]["updated_by"] == user.id
            if action == "ack":
                assert change["after"]["acknowledged_by"] == user.id
                assert change["after"]["acknowledged_at"] is not None
        assert "-secret" not in json.dumps(record)
        previous = status
    for row in [deleted, other]:
        db.refresh(row)
        assert row.status == "firing"
    assert db.query(MonitorAnnotation).filter(MonitorAnnotation.event_type.in_(
        ["alert.ack", "alert.recover", "alert.close"])).count() == 6


@pytest.mark.parametrize("action,status", [("ack", "acknowledged"), ("recover", "resolved"), ("close", "closed")])
def test_dispatch_failure_preserves_committed_alert_audit(api_client, audit_sink, db, auth_header, monkeypatch, action, status):
    user = make_user(db)
    alert = make_alert(db, "dispatch-failure")
    db.commit()

    def fail_dispatch(*args, **kwargs):
        raise AppException("notification dispatch unavailable", status_code=502)

    monkeypatch.setattr(MonitoringService, "dispatch_alert_notifications", fail_dispatch)
    response = api_client.post(f"/api/monitoring/alerts/{action}", headers=auth_header(user),
                               json={"alert_ids": [alert.id], "comment": "comment-secret"})
    assert response.status_code == 502
    db.refresh(alert)
    assert alert.status == status
    record = audit_sink.submit.call_args.args[0]
    assert record["status_code"] == 502
    assert record["request_params"]["changes"][0]["after"]["status"] == status
    assert "-secret" not in json.dumps(record)


@pytest.mark.parametrize("action", ["ack", "recover", "close"])
def test_alert_commit_failure_does_not_record_change_or_dispatch(db, monkeypatch, action):
    user = make_user(db)
    alert = make_alert(db, "commit-failure")
    db.commit()
    alert_id = alert.id
    request = SimpleNamespace(scope={})

    def fail_commit():
        raise RuntimeError("commit failed")

    def unexpected_dispatch(*args, **kwargs):
        pytest.fail("dispatch must not run after a failed state commit")

    monkeypatch.setattr(db, "commit", fail_commit)
    monkeypatch.setattr(MonitoringService, "dispatch_alert_notifications", unexpected_dispatch)
    with pytest.raises(RuntimeError, match="commit failed"):
        monitoring._alert_action_with_audit(db, AlertActionRequest(alert_ids=[alert_id]), action, user, request)
    assert not request.scope.get("state", {}).get("audit_changes")
    db.rollback()
    db.refresh(alert)
    assert alert.status == "firing"
    assert db.query(MonitorAnnotation).count() == 0


@pytest.mark.parametrize("action", ["ack", "recover", "close"])
def test_alert_permission_denial_cannot_change_state(api_client, audit_sink, db, auth_header, action):
    user = make_user(db, "operator")
    alert = make_alert(db, "forbidden")
    db.commit()
    response = api_client.post(f"/api/monitoring/alerts/{action}", headers=auth_header(user),
                               json={"alert_ids": [alert.id], "comment": "comment-secret"})
    assert response.status_code == 403
    db.refresh(alert)
    assert alert.status == "firing"
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)


@pytest.mark.parametrize("row_count", [1, 12])
def test_alert_snapshot_capture_does_not_add_per_row_reads(db, row_count):
    user = make_user(db)
    rows = [make_alert(db, f"batch-{i}") for i in range(row_count)]
    db.commit()
    ids, user_id = [r.id for r in rows], user.id
    statements, changes = [], []

    def record_read(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", record_read)
    try:
        result = MonitoringService.alert_action(db, ids, "ack", user_id, audit_changes=changes)
    finally:
        event.remove(engine, "before_cursor_execute", record_read)
    assert result == {"updated": row_count}
    assert len(changes) == row_count
    assert len(statements) == 1


def test_invalid_alert_action_is_rejected_without_mutation(db):
    user = make_user(db)
    alert = make_alert(db, "invalid-action")
    db.commit()
    changes = []
    with pytest.raises(AppException, match="不支持"):
        MonitoringService.alert_action(db, [alert.id], "unknown", user.id, audit_changes=changes)
    assert changes == []
    db.refresh(alert)
    assert alert.status == "firing"
    assert db.query(MonitorAnnotation).count() == 0


@pytest.mark.parametrize("action", ["ack", "recover", "close"])
def test_missing_alerts_do_not_produce_success_snapshots(api_client, audit_sink, db, auth_header, action):
    response = api_client.post(f"/api/monitoring/alerts/{action}", headers=auth_header(make_user(db)),
                               json={"alert_ids": [999999]})
    assert response.status_code == 200
    assert response.json()["data"] == {"updated": 0, "dispatched": 0}
    assert "changes" not in audit_sink.submit.call_args.args[0]["request_params"]


@pytest.mark.parametrize("action", ["ack", "recover", "close"])
def test_invalid_alert_ids_are_redacted_on_validation_failure(api_client, audit_sink, db, auth_header, action):
    response = api_client.post(f"/api/monitoring/alerts/{action}", headers=auth_header(make_user(db)),
                               json={"alert_ids": ["invalid-secret"], "comment": "comment-secret"})
    assert response.status_code == 422
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)
