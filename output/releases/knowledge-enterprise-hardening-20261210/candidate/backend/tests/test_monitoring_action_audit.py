"""Committed audit outcomes for monitoring tests, syncs and SLA calculations."""
import json
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.api import monitoring
from app.middleware import operation_log as audit
from app.models.automation import AutomationTemplate
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.monitoring import MonitorAlertRule, MonitorDatasource, MonitorNotification
from app.models.user import User
from app.core.security import hash_password
from app.services.monitoring_service import MonitoringService


@pytest.fixture
def actor(db):
    user = User(username="monitoring-action-audit", password_hash="unused", role="admin", is_active=True)
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def audit_sink(api_client, monkeypatch):
    sink = AsyncMock()
    monkeypatch.setattr(audit, "_writer", sink)
    monkeypatch.setattr(audit.settings, "operation_audit_enabled", True)
    return sink


def datasource(db):
    row = MonitorDatasource(name="audit-datasource", datasource_type="prometheus", base_url="https://example.test")
    db.add(row)
    db.commit()
    return row


class Client:
    base_url = "https://example.test"

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def request(self, *_args, **_kwargs):
        return httpx.Response(200, json=self.payload, request=httpx.Request("GET", "https://example.test/check"))


class FailingClient(Client):
    def request(self, *_args, **_kwargs):
        raise httpx.ConnectError("transport-secret", request=httpx.Request("GET", "https://example.test/check"))


@pytest.mark.parametrize("action,payload,expected", [
    ("test", {"status": "success"}, {"connection_tested": True, "delivered": True}),
    ("sync_targets", {"data": {"activeTargets": [], "droppedTargets": []}}, {"sync_type": "targets", "delivered": True, "synced": 0}),
    ("sync_metrics", {"data": {}}, {"sync_type": "metrics", "delivered": True, "synced": 0}),
    ("sync_alerts", {"data": {"alerts": []}}, {"sync_type": "alerts", "delivered": True, "synced": 0}),
])
def test_datasource_actions_emit_safe_committed_outcomes(db, monkeypatch, action, payload, expected):
    row = datasource(db)
    monkeypatch.setattr(MonitoringService, "_http_client", lambda _row: Client(payload))
    changes = []
    method = getattr(MonitoringService, "test_datasource" if action == "test" else action)
    if action == "test":
        method(db, row.id, audit_changes=changes)
    else:
        method(db, row.id, 7, audit_changes=changes)
    assert len(changes) == 1
    change = changes[0]
    assert change["entity"] == "monitor_datasource_runtime"
    assert change["before"]["status"] == "unknown"
    assert change["after"].items() >= expected.items()
    assert "response" not in str(change)


@pytest.mark.parametrize("action,payload", [
    ("test", {"status": "success"}),
    ("sync_targets", {"data": {"activeTargets": [], "droppedTargets": []}}),
    ("sync_metrics", {"data": {}}),
    ("sync_alerts", {"data": {"alerts": []}}),
])
def test_datasource_actions_do_not_audit_uncommitted_changes(db, monkeypatch, action, payload):
    row = datasource(db)
    monkeypatch.setattr(MonitoringService, "_http_client", lambda _row: Client(payload))
    monkeypatch.setattr(db, "commit", Mock(side_effect=RuntimeError("commit failed")))
    changes = []
    method = getattr(MonitoringService, "test_datasource" if action == "test" else action)
    with pytest.raises(RuntimeError, match="commit failed"):
        if action == "test":
            method(db, row.id, audit_changes=changes)
        else:
            method(db, row.id, 7, audit_changes=changes)
    assert changes == []
    db.rollback()


def test_datasource_failure_records_only_safe_outcome(db, monkeypatch):
    row = datasource(db)
    monkeypatch.setattr(MonitoringService, "_http_client", lambda _row: FailingClient({}))
    changes = []
    with pytest.raises(Exception):
        MonitoringService.test_datasource(db, row.id, audit_changes=changes)
    db.refresh(row)
    assert row.last_error == "external request failed"
    assert changes[0]["after"]["delivered"] is False
    assert "secret" not in str(changes)


@pytest.mark.parametrize("path,service_name", [
    ("test", "test_datasource"), ("sync-targets", "sync_targets"),
    ("sync-metrics", "sync_metrics"), ("sync-alerts", "sync_alerts"),
])
def test_datasource_route_delivers_service_outcomes(api_client, audit_sink, auth_header, actor, monkeypatch, path, service_name):
    def fake(*_args, audit_changes=None, **_kwargs):
        audit_changes.append({"entity": "monitor_datasource_runtime", "entity_id": 99,
                              "before": {"status": "unknown"}, "after": {"status": "active", "delivered": True}})
        return {"synced": 0}
    monkeypatch.setattr(MonitoringService, service_name, fake)
    response = api_client.post(f"/api/monitoring/datasources/99/{path}", headers=auth_header(actor))
    assert response.status_code == 200, response.text
    record = audit_sink.submit.call_args.args[0]
    assert record["request_params"]["changes"][0]["entity"] == "monitor_datasource_runtime"
    assert record["operation"] != "POST /api/monitoring/datasources/99/" + path


def test_alert_rule_test_records_only_safe_result(api_client, audit_sink, db, auth_header, actor, monkeypatch):
    source = datasource(db)
    rule = MonitorAlertRule(datasource_id=source.id, name="rule", promql='up{secret="value"}')
    db.add(rule)
    db.commit()
    monkeypatch.setattr(MonitoringService, "validate_promql", lambda *_: {"valid": True, "raw": "result-secret"})
    response = api_client.post(f"/api/monitoring/alert-rules/{rule.id}/test", headers=auth_header(actor))
    assert response.status_code == 200
    change = audit_sink.submit.call_args.args[0]["request_params"]["changes"][0]
    assert change == {"entity": "monitor_alert_rule_evaluation", "entity_id": rule.id,
                      "before": None, "after": {"evaluated": True, "result_recorded": True}}
    assert "secret" not in str(audit_sink.submit.call_args.args[0])


@pytest.mark.parametrize("fails", [False, True])
def test_notification_test_records_result_without_config_or_error(api_client, audit_sink, db, auth_header, actor, monkeypatch, fails):
    row = MonitorNotification(name=f"notification-{fails}", channel_type="webhook", config={"url": "https://secret.example"})
    db.add(row)
    db.commit()
    sender = Mock(side_effect=RuntimeError("transport-secret") if fails else None)
    monkeypatch.setattr(monitoring, "_send_notification", sender)
    response = api_client.post(f"/api/monitoring/notifications/{row.id}/test", headers=auth_header(actor), json={})
    assert response.status_code == (502 if fails else 200)
    change = audit_sink.submit.call_args.args[0]["request_params"]["changes"][0]
    assert change["after"] == {"attempted": True, "delivered": not fails, "test_recorded": True}
    assert "secret" not in str(audit_sink.submit.call_args.args[0])


def test_sla_compute_records_aggregate(api_client, audit_sink, auth_header, actor):
    response = api_client.post("/api/monitoring/sla/compute", headers=auth_header(actor), json={
        "scope_type": "global", "start": "2026-01-01T00:00:00Z", "end": "2026-01-02T00:00:00Z",
    })
    assert response.status_code == 200, response.text
    change = audit_sink.submit.call_args.args[0]["request_params"]["changes"][0]
    assert change["entity"] == "monitor_sla"
    assert set(change["after"]) == {"scope_type", "scope_id", "availability", "incident_count", "alert_count"}


@pytest.mark.parametrize("path,body,expected", [
    ("/api/monitoring/prometheus/query", {"datasource_id": 7, "query": "query-secret", "time": "2026-01-01T00:00:00Z"},
     {"datasource_id": 7, "query": "***", "time": "***"}),
    ("/api/monitoring/prometheus/query-range", {"datasource_id": 7, "query": "query-secret", "start": "start-secret", "end": "end-secret", "step": "60s"},
     {"datasource_id": 7, "query": "***", "start": "***", "end": "***", "step": "***"}),
    ("/api/monitoring/prometheus/validate", {"datasource_id": 7, "query": "query-secret"},
     {"datasource_id": 7, "query": "***"}),
    ("/api/log-center/search", {"provider_id": 7, "query": "query-secret", "keyword": "keyword-secret", "page": 2, "page_size": 10},
     {"provider_id": 7, "query": "***", "keyword": "***", "page": 2, "page_size": 10}),
    ("/api/log-center/tail", {"provider_id": 7, "query": "query-secret", "lines": 10},
     {"provider_id": 7, "query": "***", "lines": 10}),
])
def test_query_actions_never_audit_query_text(path, body, expected):
    request = Request({"type": "http", "method": "POST", "path": path, "headers": [],
                       "query_string": b"query=query-secret&provider_id=7", "scheme": "http"})
    params = audit.OperationLogMiddleware._params(request, json.dumps(body).encode())
    assert params == {"query": {"query": "***", "provider_id": "***"}, "body": expected}
    assert "query-secret" not in str(params)


@pytest.mark.parametrize("path,body", [
    ("/api/automation/scripts", {"name": "script-secret", "content": "command-secret", "tags": {"token": "tag-secret"}}),
    ("/api/automation/jobs", {"name": "job-secret", "parameters": {"token": "parameter-secret"}, "target_scope": {"tags": {"env": "prod"}}}),
    ("/api/automation/execute", {"parameters": {"token": "parameter-secret"}, "target_scope": {"resource_ids": [1]}}),
    ("/api/automation/executions/7/approve", {"approved": True, "comment": "comment-secret"}),
])
def test_automation_actions_redact_entire_request(path, body):
    request = Request({"type": "http", "method": "POST", "path": path, "headers": [],
                       "query_string": b"note=query-secret", "scheme": "http"})
    params = audit.OperationLogMiddleware._params(request, json.dumps(body).encode())
    assert params == {"query": "***", "body": "***"}
    assert "secret" not in str(params)


@pytest.mark.parametrize("path,body", [
    ("/api/accounts", {"name": "account-secret", "provider_config": {"endpoint": "config-secret"}, "access_key": "key-secret"}),
    ("/api/kubernetes/clusters/7/helm/releases", {"values": {"token": "value-secret"}, "repository_url": "https://repo-secret.test"}),
    ("/api/kubernetes/clusters/7/resources/deployments", {"manifest": {"data": "manifest-secret"}}),
    ("/api/kubernetes/clusters/7/resources/deployments/app", {"patch": {"data": "patch-secret"}}),
    ("/api/applications/7/releases", {"version": "v1", "config": {"token": "release-secret"}, "notes": "note-secret"}),
    ("/api/applications/7/monitoring/integrations", {"provider_id": 2, "config": {"endpoint": "integration-secret"}}),
    ("/api/ops/credentials", {"username": "operator", "password": "password-secret", "remark": "remark-secret"}),
    ("/api/ops/unified/credentials", {"resource_id": 7, "private_key": "private-secret", "remark": "remark-secret"}),
    ("/api/terminal/sessions", {"resource_id": 7, "command": "command-secret"}),
    ("/api/roles/7/permissions", {"permission_ids": [1, 2], "comment": "comment-secret"}),
    ("/api/finops/allocation-rules", {"name": "rule", "rule_definition": {"tag": "rule-secret"}}),
    ("/api/finops/budgets", {"billing_cycle": "2026-01", "amount": 100, "note": "budget-secret"}),
    ("/api/cloud-resource-center/resources/7/lifecycle", {"action": "restart", "parameters": {"token": "parameter-secret"}}),
    ("/api/system/dictionaries/", {"name": "dictionary", "key": "key-secret", "value": "value-secret"}),
    ("/api/resources/7/tags", {"tags": {"owner": "tag-secret"}}),
    ("/api/windows/servers", {"hostname": "host-secret", "credentials": {"password": "password-secret"}}),
])
def test_sensitive_platform_actions_redact_entire_request(path, body):
    request = Request({"type": "http", "method": "POST", "path": path, "headers": [],
                       "query_string": b"namespace=query-secret", "scheme": "http"})
    params = audit.OperationLogMiddleware._params(request, json.dumps(body).encode())
    assert params == {"query": "***", "body": "***"}
    assert "secret" not in str(params)


def test_cloud_lifecycle_audits_committed_task_without_parameters(api_client, audit_sink, db, auth_header, actor):
    account = CloudAccount(
        name="audit-lifecycle-account", cloud_type="aliyun", access_key="cipher-ak", secret_key="cipher-sk",
        status="active",
    )
    db.add(account)
    db.flush()
    resource = CloudResource(
        account_id=account.id, cloud_type="aliyun", resource_type="ECS", instance_id="audit-lifecycle-1",
        instance_name="private-instance-name", region="cn-test", status="Running",
    )
    db.add(resource)
    db.commit()

    response = api_client.post(
        f"/api/cloud-resource-center/resources/{resource.id}/lifecycle",
        headers=auth_header(actor),
        json={"action": "restart", "force": True, "parameters": {"token": "parameter-secret"}},
    )

    assert response.status_code == 200, response.text
    record = audit_sink.submit.call_args.args[0]
    change = record["request_params"]["changes"][0]
    assert change == {
        "entity": "cloud_lifecycle_task",
        "entity_id": response.json()["data"]["id"],
        "before": None,
        "after": {
            "id": response.json()["data"]["id"], "action": "restart", "resource_id": resource.id,
            "account_id": account.id, "cloud_type": "aliyun", "resource_type": "ECS",
            "region": "cn-test", "status": "queued", "retry_count": 0, "created_by": actor.id,
        },
    }
    assert "parameter-secret" not in json.dumps(record)
    assert "private-instance-name" not in json.dumps(record)


def test_self_password_change_audits_only_safe_committed_state(api_client, audit_sink, db, auth_header, actor):
    actor.password_hash = hash_password("Current-Password-123!")
    actor.must_change_password = True
    db.commit()

    response = api_client.post(
        "/api/auth/change-password", headers=auth_header(actor),
        json={"old_password": "Current-Password-123!", "new_password": "Next-Password-456!"},
    )

    assert response.status_code == 200, response.text
    record = audit_sink.submit.call_args.args[0]
    assert record["request_params"]["body"] == {"old_password": "***", "new_password": "***"}
    assert record["request_params"]["changes"] == [{
        "entity": "user_password_change", "entity_id": actor.id,
        "before": {"force_change_required": True},
        "after": {
            "force_change_required": False,
            "authentication_material_rotated": True,
            "sessions_revoked": True,
        },
    }]
    assert "Password-123" not in json.dumps(record)
    assert "Password-456" not in json.dumps(record)


def test_template_creation_audits_only_safe_fingerprint(api_client, audit_sink, db, auth_header, actor):
    response = api_client.post("/api/automation/templates", headers=auth_header(actor), json={
        "name": "template", "template_type": "remediation", "description": "description-secret",
        "config": {"token": "config-secret", "command": "command-secret"}, "enabled": True,
    })
    assert response.status_code == 200, response.text
    row_id = response.json()["data"]["id"]
    assert db.get(AutomationTemplate, row_id)
    record = audit_sink.submit.call_args.args[0]
    change = record["request_params"]["changes"][0]
    assert record["operation"] == "新增自动化模板"
    assert change["entity"] == "automation_template" and change["entity_id"] == row_id
    assert len(change["after"]["config_sha256"]) == 64
    assert "secret" not in json.dumps(record)
