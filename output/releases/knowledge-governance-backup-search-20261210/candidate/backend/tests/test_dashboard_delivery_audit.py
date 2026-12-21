"""HTTP audit coverage for dashboard configuration and external delivery outcomes."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.api import monitoring
from app.middleware import operation_log as audit
from app.models.monitoring import MonitorAlert, MonitorAnnotation, MonitorDashboard, MonitorDashboardWidget, MonitorNotification
from app.models.user import User
from app.schemas.monitoring import AlertActionRequest, DashboardCreate, DashboardUpdate, WidgetCreate, WidgetUpdate


@pytest.fixture
def audit_sink(api_client, monkeypatch):
    sink = AsyncMock()
    monkeypatch.setattr(audit, "_writer", sink)
    monkeypatch.setattr(audit.settings, "operation_audit_enabled", True)
    return sink


@pytest.fixture
def actor(db):
    user = User(username="dashboard-audit", password_hash="unused", role="admin", is_active=True)
    db.add(user)
    db.commit()
    return user


@pytest.fixture(params=["dashboard", "widget"])
def configuration(request, db, actor):
    if request.param == "dashboard":
        return SimpleNamespace(
            path="/api/monitoring/dashboards", item_path="/api/monitoring/dashboards",
            entity="monitor_dashboard", label="监控Dashboard", field="name",
            payload={"name": "before", "description": "description-secret", "layout": {"note": "layout-secret"}},
            create=monitoring.create_dashboard, update=monitoring.update_dashboard,
            delete=monitoring.delete_dashboard, create_schema=DashboardCreate, update_schema=DashboardUpdate,
            id_field="dashboard_id", create_args={},
        )
    parent = MonitorDashboard(name="parent", created_by=actor.id)
    db.add(parent)
    db.commit()
    return SimpleNamespace(
        path=f"/api/monitoring/dashboards/{parent.id}/widgets", item_path="/api/monitoring/widgets",
        entity="monitor_dashboard_widget", label="监控组件", field="title",
        payload={"title": "before", "widget_type": "line", "promql": 'up{instance="expression-secret"}',
                 "options": {"note": "options-secret"}, "layout": {"note": "layout-secret"}},
        create=monitoring.create_widget, update=monitoring.update_widget, delete=monitoring.delete_widget,
        create_schema=WidgetCreate, update_schema=WidgetUpdate, id_field="widget_id",
        create_args={"dashboard_id": parent.id},
    )


def test_configuration_lifecycle(api_client, audit_sink, auth_header, actor, configuration):
    cfg = configuration
    headers = auth_header(actor)
    response = api_client.post(cfg.path, headers=headers, json=cfg.payload)
    assert response.status_code == 200, response.text
    row_id = response.json()["data"]["id"]
    target = f"{cfg.item_path}/{row_id}"
    response = api_client.put(target, headers=headers, json={cfg.field: "after", "layout": {"note": "changed-secret"}})
    assert response.status_code == 200, response.text
    assert api_client.delete(target, headers=headers).status_code == 200
    records = [call.args[0] for call in audit_sink.submit.call_args_list]
    assert [r["operation"] for r in records] == [f"新增{cfg.label}", f"编辑{cfg.label}", f"删除{cfg.label}"]
    changes = [r["request_params"]["changes"][0] for r in records]
    assert all(c["entity"] == cfg.entity and c["entity_id"] == row_id for c in changes)
    assert changes[0]["before"] is None
    assert changes[0]["after"][cfg.field] == "before"
    assert changes[1]["before"][cfg.field] == "before"
    assert changes[1]["after"][cfg.field] == "after"
    assert changes[2]["before"][cfg.field] == "after"
    assert changes[2]["after"] == {"deleted": True}
    assert "-secret" not in json.dumps(records)


@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_configuration_denial(api_client, audit_sink, db, auth_header, actor, configuration, method):
    actor.role = "operator"
    db.commit()
    cfg = configuration
    path = cfg.path if method == "post" else f"{cfg.item_path}/999999"
    response = api_client.request(method, path, headers=auth_header(actor), json=cfg.payload)
    assert response.status_code == 403
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)


@pytest.mark.parametrize("method", ["put", "delete"])
@pytest.mark.parametrize("row_id,status", [(999999, 404), ("invalid", 422)])
def test_configuration_missing_or_invalid_id(api_client, audit_sink, auth_header, actor, configuration, method, row_id, status):
    response = api_client.request(method, f"{configuration.item_path}/{row_id}",
                                  headers=auth_header(actor), json=configuration.payload)
    assert response.status_code == status
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)


def test_configuration_invalid_body(api_client, audit_sink, auth_header, actor, configuration):
    response = api_client.post(configuration.path, headers=auth_header(actor),
                               json={**configuration.payload, configuration.field: {"note": "nested-secret"}})
    assert response.status_code == 422
    assert "-secret" not in json.dumps(audit_sink.submit.call_args.args[0])


def test_configuration_non_object_redaction(configuration):
    request = Request({"type": "http", "method": "POST", "path": configuration.path,
                       "headers": [], "query_string": b"layout=query-secret", "scheme": "http"})
    assert audit.OperationLogMiddleware._params(request, b'["body-secret"]') == {
        "query": {"layout": "***"}, "body": "***",
    }


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_configuration_commit_failure(db, monkeypatch, actor, configuration, operation):
    cfg = configuration
    payload = cfg.create_schema(**cfg.payload)
    row_id = None
    if operation != "create":
        row_id = cfg.create(payload=payload, db=db, user=actor, **cfg.create_args).data.id
    request = SimpleNamespace(scope={})
    monkeypatch.setattr(db, "commit", Mock(side_effect=RuntimeError("commit failed")))
    with pytest.raises(RuntimeError, match="commit failed"):
        if operation == "create":
            cfg.create(payload=payload, db=db, user=actor, request=request, **cfg.create_args)
        elif operation == "update":
            cfg.update(**{cfg.id_field: row_id}, payload=cfg.update_schema(**{cfg.field: "after"}),
                       db=db, user=actor, request=request)
        else:
            cfg.delete(**{cfg.id_field: row_id}, db=db, user=actor, request=request)
    assert not request.scope.get("state", {}).get("audit_changes")
    db.rollback()


@pytest.mark.parametrize("operation", ["create", "update"])
def test_committed_configuration_survives_response_refresh_failure(
    api_client, audit_sink, db, monkeypatch, auth_header, actor, configuration, operation,
):
    cfg = configuration
    headers = auth_header(actor)
    target = cfg.path
    payload = cfg.payload
    model = MonitorDashboard if cfg.entity == "monitor_dashboard" else MonitorDashboardWidget
    if operation == "update":
        response = api_client.post(target, headers=headers, json=payload)
        assert response.status_code == 200, response.text
        target = f"{cfg.item_path}/{response.json()['data']['id']}"
        payload = {cfg.field: "after"}
    audit_sink.reset_mock()
    original_refresh = Session.refresh

    def failed_refresh(session, instance, *args, **kwargs):
        if isinstance(instance, model):
            raise RuntimeError("response refresh failed")
        return original_refresh(session, instance, *args, **kwargs)

    monkeypatch.setattr(Session, "refresh", failed_refresh)
    response = api_client.request("post" if operation == "create" else "put", target,
                                  headers=headers, json=payload)
    assert response.status_code == 500
    record = audit_sink.submit.call_args.args[0]
    assert record["status_code"] == 500
    change = record["request_params"]["changes"][0]
    assert change["after"][cfg.field] == payload[cfg.field]
    assert (change["before"] is None) == (operation == "create")
    db.expire_all()
    assert getattr(db.get(model, change["entity_id"]), cfg.field) == payload[cfg.field]
    assert "-secret" not in json.dumps(record)


@pytest.fixture
def delivery(db, actor, monkeypatch):
    alert = MonitorAlert(fingerprint="delivery-audit", name="name-secret", summary="summary-secret")
    channels = [
        MonitorNotification(name="matched", channel_type="webhook", config={"note": "config-secret"}),
        MonitorNotification(name="unmatched", channel_type="webhook", config={}, policy={"severity": "critical"}),
        MonitorNotification(name="disabled", channel_type="webhook", config={}, enabled=False),
        MonitorNotification(name="deleted", channel_type="webhook", config={}, is_deleted=True),
    ]
    db.add_all([alert, *channels])
    db.commit()
    sender = Mock()
    monkeypatch.setattr(monitoring, "_send_notification", sender)
    return SimpleNamespace(alert=alert, channels=channels, sender=sender)


@pytest.mark.parametrize("action", ["dispatch", "ack", "recover", "close"])
@pytest.mark.parametrize("send_fails", [False, True])
def test_delivery_outcomes(api_client, audit_sink, db, auth_header, actor, delivery, action, send_fails):
    if send_fails:
        delivery.sender.side_effect = RuntimeError("transport-secret")
    response = api_client.post(f"/api/monitoring/alerts/{action}", headers=auth_header(actor),
                               json={"alert_ids": [delivery.alert.id, delivery.alert.id, 999999], "comment": "comment-secret"})
    assert response.status_code == 200, response.text
    delivery.sender.assert_called_once()
    record = audit_sink.submit.call_args.args[0]
    changes = record["request_params"]["changes"]
    deliveries = {c["entity_id"]: c["after"] for c in changes if c["entity"] == "monitor_notification_delivery"}
    assert set(deliveries) == {c.id for c in delivery.channels[:2]}
    matched = deliveries[delivery.channels[0].id]
    assert matched == {"attempted": True, "delivered": not send_fails, "alert_count": 1,
                       "outcome": "send_failed" if send_fails else "sender_returned"}
    assert deliveries[delivery.channels[1].id] == {
        "attempted": False, "delivered": False, "alert_count": 0, "outcome": "policy_not_matched",
    }
    assert db.query(MonitorAnnotation).filter_by(event_type="alert.notification").count() == (0 if send_fails else 1)
    if action == "dispatch":
        assert record["operation"] == "分发告警通知"
    else:
        assert changes[0]["entity"] == "monitor_alert"
    assert "-secret" not in json.dumps(record)


@pytest.mark.parametrize("send_fails", [False, True])
def test_delivery_preserved_after_database_failure(db, monkeypatch, actor, delivery, send_fails):
    if send_fails:
        delivery.sender.side_effect = RuntimeError("transport-secret")
    monkeypatch.setattr(db, "commit", Mock(side_effect=RuntimeError("commit failed")))
    request = SimpleNamespace(scope={})
    with pytest.raises(RuntimeError, match="commit failed"):
        monitoring.dispatch_alert_notifications(AlertActionRequest(alert_ids=[delivery.alert.id]),
                                                 db=db, user=actor, request=request)
    delivery.sender.assert_called_once()
    changes = request.scope["state"]["audit_changes"]
    outcome = next(c["after"] for c in changes if c["entity_id"] == delivery.channels[0].id)
    assert outcome["attempted"] is True
    assert outcome["delivered"] is not send_fails
    assert "-secret" not in json.dumps(changes)
    db.rollback()


@pytest.mark.parametrize("ids", [[999999], ["invalid-secret"]])
def test_delivery_empty_or_invalid_target(api_client, audit_sink, auth_header, actor, delivery, ids):
    response = api_client.post("/api/monitoring/alerts/dispatch", headers=auth_header(actor), json={"alert_ids": ids})
    assert response.status_code == (422 if isinstance(ids[0], str) else 200)
    delivery.sender.assert_not_called()
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)


def test_delivery_denied(api_client, audit_sink, db, auth_header, actor, delivery):
    actor.role = "viewer"
    db.commit()
    response = api_client.post("/api/monitoring/alerts/dispatch", headers=auth_header(actor),
                               json={"alert_ids": [delivery.alert.id], "comment": "comment-secret"})
    assert response.status_code == 403
    delivery.sender.assert_not_called()
    record = audit_sink.submit.call_args.args[0]
    assert "changes" not in record["request_params"]
    assert "-secret" not in json.dumps(record)
