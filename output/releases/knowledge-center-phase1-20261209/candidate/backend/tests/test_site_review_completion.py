"""Cross-module review regressions, isolated from production and cloud APIs."""
import asyncio
from datetime import datetime, timezone
from decimal import Decimal

import pytest
import httpx
from sqlalchemy import func, select

from app.core.exceptions import AppException
from app.models.application_monitoring import ApplicationMonitoringIntegration
from app.models.automation import AutomationExecution, AutomationTemplate
from app.models.finops import BusinessSystem, CloudCostLineItem
from app.models.monitoring import MonitorDatasource
from app.schemas.application import ApplicationCreate, ApplicationMonitoringIntegrationCreate, ApplicationMonitoringIntegrationUpdate
from app.services.application_service import ApplicationService
from app.services.automation_service import AutomationService
from app.services.dashboard_service import get_cost, get_products
from tests.test_automation_authorization import _account, _grant, _host, _user


def setup_template(db):
    actor = _user(db, "template-admin", "admin")
    host = _host(db, _account(db), "visible-host")
    script = AutomationService.create_script(db, {"name": "check", "script_type": "shell", "content": "uptime", "version": "1", "status": "active"}, actor.id)
    template = AutomationTemplate(name="inspection", template_type="inspection", enabled=True, config={"job": {"script_id": script.id, "target_scope": {"resource_ids": [host.id]}, "parameters": {"a": 1}, "status": "active", "require_approval": True}})
    db.add(template)
    db.commit()
    return actor, host, template


def test_template_creates_draft_without_execution_and_merges_parameters(db):
    actor, host, template = setup_template(db)
    before = db.scalar(select(func.count(AutomationExecution.id)))
    job = AutomationService.instantiate_template(db, template.id, {"name": "draft", "parameters": {"b": 2}}, actor)
    assert job.status == "draft" and job.template_id == template.id
    assert job.parameters == {"a": 1, "b": 2} and job.require_approval
    assert job.target_scope["resource_ids"] == [host.id]
    assert db.scalar(select(func.count(AutomationExecution.id))) == before


@pytest.mark.parametrize("mode", ["disabled", "unsupported", "invalid_strategy", "missing_script"])
def test_template_rejects_unusable_blueprints(db, mode):
    actor, host, template = setup_template(db)
    if mode == "disabled":
        template.enabled = False
    else:
        config = dict(template.config["job"])
        if mode == "unsupported": config["arbitrary_steps"] = []
        if mode == "invalid_strategy": config["strategy"] = "unknown"
        if mode == "missing_script": config["script_id"] = None
        template.config = {"job": config}
    db.commit()
    with pytest.raises(AppException):
        AutomationService.instantiate_template(db, template.id, {"name": "invalid"}, actor)


def test_template_and_job_update_check_resource_scope_and_strategy(db):
    actor, host, template = setup_template(db)
    viewer = _user(db, "limited-template")
    with pytest.raises(AppException):
        AutomationService.instantiate_template(db, template.id, {"name": "denied"}, viewer)
    _grant(db, viewer, host, "view")
    job = AutomationService.instantiate_template(db, template.id, {"name": "allowed"}, viewer)
    with pytest.raises(AppException):
        AutomationService.update_job(db, job.id, {"strategy": "invalid"}, viewer)
    assert AutomationService.update_job(db, job.id, {"strategy": "serial"}, viewer).strategy == "serial"


def setup_monitoring(db):
    actor = _user(db, "monitoring-admin", "admin")
    app = ApplicationService.create_application(db, payload=ApplicationCreate(name="metrics-app", code="metrics-app"), operator_id=actor.id)
    source = MonitorDatasource(name="shared", datasource_type="prometheus", base_url="https://metrics.example.com", auth_type="none", enabled=True)
    db.add(source)
    db.commit()
    return actor, app, source


def test_shared_monitoring_stores_reference_and_uses_rotated_source(db, monkeypatch):
    actor, app, source = setup_monitoring(db)
    item = ApplicationService.create_monitoring_integration(db, app_id=app.id, operator_id=actor.id, payload=ApplicationMonitoringIntegrationCreate(provider_type="prometheus", name="shared", datasource_id=source.id))
    stored = db.get(ApplicationMonitoringIntegration, item.id)
    assert item.datasource_id == source.id
    assert stored.base_url == "" and not stored.api_token
    assert stored.config == {"datasource_id": source.id}
    source.base_url = "https://rotated.example.com"
    db.commit()
    seen = []
    def client(ds, **kwargs):
        seen.append(ds.base_url)
        return httpx.Client(base_url=ds.base_url, transport=httpx.MockTransport(lambda req: httpx.Response(200, json={})))
    monkeypatch.setattr("app.services.monitoring_service.MonitoringService._http_client", client)
    result = asyncio.run(ApplicationService.test_monitoring_integration(db, app_id=app.id, integration_id=item.id))
    assert result.status == "active" and seen == ["https://rotated.example.com"]
    assert "rotated" not in result.model_dump_json()


@pytest.mark.parametrize("mode", ["disabled", "deleted", "wrong_type", "forbidden"])
def test_shared_monitoring_rejects_unavailable_or_unauthorized_source(db, mode):
    actor, app, source = setup_monitoring(db)
    if mode == "disabled": source.enabled = False
    if mode == "deleted": source.is_deleted = True
    if mode == "wrong_type": source.datasource_type = "grafana"
    db.commit()
    operator = _user(db, "no-monitor-permission") if mode == "forbidden" else actor
    with pytest.raises(AppException):
        ApplicationService.create_monitoring_integration(db, app_id=app.id, operator_id=operator.id, payload=ApplicationMonitoringIntegrationCreate(provider_type="prometheus", name="denied", datasource_id=source.id))


def test_shared_reference_cannot_be_injected_through_config(db):
    actor, app, source = setup_monitoring(db)
    with pytest.raises(AppException):
        ApplicationService.create_monitoring_integration(db, app_id=app.id, operator_id=actor.id, payload=ApplicationMonitoringIntegrationCreate(provider_type="prometheus", name="invalid", base_url="https://metrics.example.com", config={"datasource_id": source.id}))


def test_switch_shared_monitoring_to_standalone_requires_url(db):
    actor, app, source = setup_monitoring(db)
    item = ApplicationService.create_monitoring_integration(db, app_id=app.id, operator_id=actor.id, payload=ApplicationMonitoringIntegrationCreate(provider_type="prometheus", name="shared", datasource_id=source.id))
    with pytest.raises(AppException):
        ApplicationService.update_monitoring_integration(db, app_id=app.id, integration_id=item.id, operator_id=actor.id, payload=ApplicationMonitoringIntegrationUpdate(datasource_id=None))
    ApplicationService.update_monitoring_integration(db, app_id=app.id, integration_id=item.id, operator_id=actor.id, payload=ApplicationMonitoringIntegrationUpdate(datasource_id=None, base_url="https://standalone.example.com"))
    assert "datasource_id" not in db.get(ApplicationMonitoringIntegration, item.id).config


def test_application_defaults_are_copied_once_and_explicit_values_survive(db):
    actor = _user(db, "business-admin", "admin")
    system = BusinessSystem(name="system", code="system", department="default-dept", business_line="default-line", cost_center_code="default-center")
    db.add(system); db.commit()
    app = ApplicationService.create_application(db, payload=ApplicationCreate(name="app", code="app", business_system_id=system.id, department="override"), operator_id=actor.id)
    assert (app.department, app.business_line, app.cost_center_code) == ("override", "default-line", "default-center")
    system.business_line = "changed"; db.commit(); db.refresh(app)
    assert app.business_line == "default-line"


def test_legacy_cost_adapter_uses_current_cny_facts_without_cloud_calls(db, monkeypatch):
    account = _account(db)
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    for index, (currency, amount, cycle) in enumerate([("CNY", "12.34", month), ("USD", "900", month), ("CNY", "500", "2020-01")]):
        db.add(CloudCostLineItem(account_id=account.id, cloud_type="aliyun", billing_cycle=cycle, provider_bill_id=str(index), product_name="ECS", amount=Decimal(amount), currency=currency))
    db.commit()
    monkeypatch.setattr("app.services.dashboard_service.provider_from_account", lambda *a: pytest.fail("GET must not call cloud SDK"))
    result = get_cost(db)
    assert result.total == 12.34 and result.currency == "CNY"
    assert result.by_cloud[0].supported and result.by_product[0].value == 12.34
    assert get_products(db, months=1).total == 1


def test_legacy_cost_missing_facts_remains_unsupported(db):
    _account(db)
    result = get_cost(db)
    assert result.total == 0 and not result.by_cloud[0].supported


def test_target_picker_scopes_before_pagination_and_masks_details(db, api_client, auth_header):
    from app.models.permission import Permission
    from app.models.role import Role
    actor = _user(db, "picker-editor", "picker-editor")
    permission = Permission(name="job edit", code="automation_job:edit", resource="automation_job", action="edit")
    db.add(Role(name="picker-editor", code="picker-editor", permissions=[permission]))
    account = _account(db)
    denied, allowed = _host(db, account, "denied"), _host(db, account, "allowed")
    _grant(db, actor, allowed, "view")
    response = api_client.get("/api/automation/targets?page_size=1", headers=auth_header(actor))
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["total"] == 1 and result["items"][0]["id"] == allowed.id
    assert set(result["items"][0]) == {"id", "name", "instance_id", "cloud_type", "region", "status"}
    response = api_client.get(f"/api/automation/targets?selected_ids={denied.id}", headers=auth_header(actor))
    assert response.json()["data"]["total"] == 0
    for value in ["0", "1,no", "-1"]:
        assert api_client.get(f"/api/automation/targets?selected_ids={value}", headers=auth_header(actor)).status_code == 400


def test_assignees_is_permission_gated_active_and_minimal(db, api_client, auth_header):
    actor = _user(db, "picker-admin", "admin")
    _user(db, "inactive-picker", active=False)
    response = api_client.get("/api/system/assignees", headers=auth_header(actor))
    assert response.status_code == 200, response.text
    assert all(set(item) == {"id", "name"} for item in response.json()["data"])
    assert not any(item["name"] == "inactive-picker" for item in response.json()["data"])
    viewer = _user(db, "no-picker", "viewer")
    assert api_client.get("/api/system/assignees", headers=auth_header(viewer)).status_code == 403


def test_template_http_lifecycle_and_disabled_instantiation(db, api_client, auth_header):
    actor, host, template = setup_template(db)
    headers = auth_header(actor)
    assert api_client.get(f"/api/automation/templates/{template.id}", headers=headers).status_code == 200
    response = api_client.put(f"/api/automation/templates/{template.id}", json={"enabled": False}, headers=headers)
    assert response.status_code == 200 and not response.json()["data"]["enabled"]
    assert api_client.post(f"/api/automation/templates/{template.id}/instantiate", json={"name": "blocked"}, headers=headers).status_code == 400
    assert api_client.delete(f"/api/automation/templates/{template.id}", headers=headers).status_code == 200
    assert api_client.get(f"/api/automation/templates/{template.id}", headers=headers).status_code == 404


def test_automation_health_distinguishes_worker_plan_and_execution(db):
    from app.services.platform_health_service import _automation_health
    from app.models.automation import AutomationSchedule
    actor, host, template = setup_template(db)
    job = AutomationService.instantiate_template(db, template.id, {"name": "draft"}, actor)
    db.add(AutomationSchedule(name="blocked-plan", job_id=job.id, cron_expr="0 1 * * *", timezone="Asia/Shanghai", enabled=True))
    db.commit()
    result = _automation_health(db)
    assert result["status"] == "degraded"
    assert {item["key"]: item["status"] for item in result["checks"]} == {"worker": "healthy", "plans": "blocked", "execution": "unknown"}


def test_recommendation_manager_can_pick_assignees_without_user_directory_permission(db, api_client, auth_header):
    from app.models.permission import Permission
    from app.models.role import Role
    actor = _user(db, "recommendation-picker", "recommendation-manager")
    db.add(Role(name="recommendation-manager", code="recommendation-manager", permissions=[Permission(name="recommendation manage", code="finops:recommendation_manage", resource="finops", action="recommendation_manage")]))
    db.commit()
    response = api_client.get("/api/system/assignees", headers=auth_header(actor))
    assert response.status_code == 200 and response.json()["data"]
    assert api_client.get("/api/users/", headers=auth_header(actor)).status_code == 403


def test_cloud_cost_compatibility_reads_canonical_facts_and_never_mix_currencies(db):
    from app.models.cloud_resource_center import CloudResourceCost
    from app.services.cloud_resource_center_service import CloudResourceCenterService
    account = _account(db)
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    db.add(CloudResourceCost(account_id=account.id, cloud_type="aliyun", billing_cycle=month, product_name="obsolete", amount=99999))
    for index, (currency, amount, cycle) in enumerate([("CNY", "10.10", month), ("CNY", "2.20", month), ("USD", "500", month), ("CNY", "800", "2020-01")]):
        db.add(CloudCostLineItem(account_id=account.id, cloud_type="aliyun", billing_cycle=cycle, provider_bill_id=str(index), product_name="ECS", amount=Decimal(amount), currency=currency))
    db.commit()
    result = CloudResourceCenterService.cost_summary(db)
    assert result["billing_cycle"] == month and result["currency"] == "CNY"
    assert result["total_amount"] == 12.3 and result["by_product"] == [{"name": "ECS", "value": 12.3}]
    rows = CloudResourceCenterService.list_costs(db, page=1, page_size=1, billing_cycle=month, account_id=account.id)
    assert rows.total == 3 and rows.items[0].product_name == "ECS"
