"""Focused tests for cost governance facts, scopes and workflow invariants."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import event, select
from starlette.requests import Request

from app.models.application import Application
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.finops import (
    ApplicationResourceBinding,
    BusinessSystem,
    CloudBillSnapshot,
    CloudCostLineItem,
    FinOpsAllocationRun,
    FinOpsAllocationResult,
    FinOpsAuditLog,
    FinOpsBudget,
    CostAllocationRule,
    FinOpsRecommendation,
    FinOpsTask,
)
from app.models.cloud_resource_center import CloudResourceMonitor
from app.models.environment import Environment
from app.models.monitoring import MonitorAnnotation, MonitorDatasource, MonitorNotification, MonitorTarget
from app.models.user import User
from app.schemas.finops import (
    ApplicationComponentCreate,
    BusinessMetricUpsert,
    BusinessSystemCreate,
    CostAllocationRuleCreate,
    ResourceRequirementCreate,
)
from app.services import finops_service as module
from app.services.finops_service import FinOpsService
from app.services.finops_dashboard_service import FinOpsDashboardService
from app.services.providers.base import CostLineItem, CostLineItemsResult
from app.models.cloud_resource_center import CloudResourceCost
from app.api.finops import (
    _audit_allocation_rule_snapshot,
    _audit_budget_snapshot,
    _audit_business_system_snapshot,
    _audit_recommendation_snapshot,
    _audit_task_snapshot,
    _audit_binding_snapshot,
    _audit_component_snapshot,
    _audit_requirement_snapshot,
    create_business_system,
    create_requirement,
    sync_cost_line_items,
    upsert_business_metric as upsert_business_metric_route,
)


def seed(db):
    admin = User(username="admin-finops", password_hash="x", role="admin")
    owner = User(username="owner-finops", password_hash="x", role="developer")
    other = User(username="other-finops", password_hash="x", role="developer")
    db.add_all([admin, owner, other])
    db.flush()
    account = CloudAccount(name="billing-account", cloud_type="aliyun", access_key="ak", secret_key="sk", status="active")
    system = BusinessSystem(code="payments", name="支付系统", owner_id=owner.id)
    other_system = BusinessSystem(code="search", name="搜索系统", owner_id=other.id)
    db.add_all([account, system, other_system])
    db.flush()
    application = Application(name="payment-api", code="payment-api", owner_id=owner.id, business_system_id=system.id)
    other_application = Application(name="search-api", code="search-api", owner_id=other.id, business_system_id=other_system.id)
    db.add_all([application, other_application])
    db.flush()
    resource = CloudResource(
        account_id=account.id, cloud_type="aliyun", resource_type="ECS", instance_id="i-pay",
        instance_name="payment-api-1", region="cn-test", status="Running", inventory_state="active",
        tags={"ops:application": "payment-api", "ops:environment": "prod", "ops:owner": "payments", "ops:cost-center": "CC-1"},
    )
    platform_resource = CloudResource(
        account_id=account.id, cloud_type="aliyun", resource_type="LB", instance_id="lb-shared",
        instance_name="shared-lb", region="cn-test", status="Active", inventory_state="active",
    )
    db.add_all([resource, platform_resource])
    db.flush()
    db.add_all([
        ApplicationResourceBinding(
            application_id=application.id, cloud_resource_id=resource.id, ownership_type="dedicated",
            mapping_source="manual", confidence="confirmed", allocation_ratio=1, valid_from="2026-07",
        ),
        ApplicationResourceBinding(
            application_id=application.id, cloud_resource_id=platform_resource.id, ownership_type="platform",
            mapping_source="manual", confidence="confirmed", allocation_ratio=1, valid_from="2026-07",
        ),
    ])
    db.commit()
    return SimpleNamespace(
        admin=admin, owner=owner, other=other, account=account, system=system, other_system=other_system,
        application=application, other_application=other_application, resource=resource, platform_resource=platform_resource,
    )


def test_list_bindings_serializes_resource_ownership(db):
    data = seed(db)

    rows = FinOpsService.list_bindings(db, data.application.id)

    assert len(rows) == 2
    assert {row["resource_name"] for row in rows} == {"payment-api-1", "shared-lb"}
    assert {row["ownership_type"] for row in rows} == {"dedicated", "platform"}


def test_bill_sync_persists_complete_finance_fields_snapshot_and_audit(db, monkeypatch):
    data = seed(db)
    result = CostLineItemsResult(supported=True, items=[CostLineItem(
        provider_bill_id="bill-1", resource_identifier=data.resource.instance_id, product_name="ECS", amount=68,
        original_amount=100, payable_amount=72, paid_amount=68, discount_amount=20, coupon_amount=4,
        refund_amount=1, arrears_amount=3, billing_status="billed", raw_data={"native": "bill"},
    )])
    monkeypatch.setattr(module, "provider_from_account", lambda _: SimpleNamespace(get_cost_line_items=lambda cycle: result))

    output = FinOpsService.sync_cost_line_items(db, billing_cycle="2026-07", user_id=data.admin.id)

    row = db.scalar(select(CloudCostLineItem))
    assert output["items"][0]["matched"] == 1
    assert (row.original_amount, row.payable_amount, row.paid_amount) == (100, 72, 68)
    assert (row.coupon_amount, row.refund_amount, row.arrears_amount, row.billing_status) == (4, 1, 3, "billed")
    assert row.source_synced_at is not None
    snapshot = db.scalar(select(CloudBillSnapshot))
    assert snapshot.status == "success" and snapshot.item_count == 1
    assert snapshot.raw_payload == {"items": [{"native": "bill"}]}
    assert db.scalar(select(FinOpsAuditLog).where(FinOpsAuditLog.action == "cost.sync")) is not None


def test_bill_sync_preserves_micro_amount_with_fixed_decimal_precision(db, monkeypatch):
    data = seed(db)
    micro = Decimal("0.0000060298")
    result = CostLineItemsResult(supported=True, items=[CostLineItem(
        provider_bill_id="micro-bill", resource_identifier=data.resource.instance_id,
        product_name="ECS", amount=micro, billing_date="2026-07-17T02:38:26Z",
    )])
    monkeypatch.setattr(module, "provider_from_account", lambda _: SimpleNamespace(get_cost_line_items=lambda cycle: result))

    FinOpsService.sync_cost_line_items(db, billing_cycle="2026-07", user_id=data.admin.id)

    row = db.scalar(select(CloudCostLineItem).where(CloudCostLineItem.provider_bill_id == "micro-bill"))
    snapshot = db.scalar(select(CloudBillSnapshot).where(CloudBillSnapshot.sync_batch_no.isnot(None)))
    assert row.billing_date == date(2026, 7, 17)
    assert row.amount == Decimal("0.000006029800")
    assert snapshot.total_amount == Decimal("0.000006029800")


def test_aliyun_resync_upgrades_retained_line_and_preserves_last_complete_read(db, monkeypatch):
    from app.services.providers import build_provider

    data = seed(db)
    common = {"BillAccountName": "acct", "InstanceID": "i-1", "BillingDate": "2026-11-01",
              "ProductName": "ECS", "BillingItem": "compute"}
    rows = [{**common, "Item": "usage", "PretaxAmount": "0.1325071536"},
            {**common, "Item": "discount", "PretaxAmount": "-0.0025071536"}]
    legacy = CloudCostLineItem(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-11",
        provider_bill_id="acct-i-1-2026-11-01-compute", product_name="ECS",
        raw_data=rows[0], amount=Decimal("0.1325071536"),
    )
    db.add(legacy)
    db.commit()
    old_id = legacy.id
    provider = build_provider("aliyun", "ak", "sk")
    monkeypatch.setattr(module, "provider_from_account", lambda _: provider)
    monkeypatch.setattr(provider, "_billing_client", lambda: None)
    payload = {"Data": {"Items": {"Item": rows}, "TotalCount": 2}}
    monkeypatch.setattr(provider, "_billing_call", lambda *_: payload)

    def sync():
        return FinOpsService.sync_cost_line_items(db, billing_cycle="2026-11")["items"][0]

    for _ in range(2):
        assert sync()["written"] == 2
        lines = db.scalars(select(CloudCostLineItem)).all()
        assert sum(r.amount for r in lines) == Decimal("0.130000000000")
        assert db.get(CloudCostLineItem, old_id).raw_data["Item"] == "usage"
        rows.reverse()
    payload["Data"] = {"Items": {"Item": []}, "TotalCount": 2}
    assert sync()["status"] == "failed"
    assert len(db.scalars(select(CloudCostLineItem)).all()) == 2
    payload["Data"]["TotalCount"] = 0
    assert sync()["written"] == 0
    assert not db.scalars(select(CloudCostLineItem)).all()
    snapshots = db.scalars(select(CloudBillSnapshot).order_by(CloudBillSnapshot.id)).all()
    assert [s.status for s in snapshots] == ["success", "success", "failed", "success"]


def test_allocation_history_preserves_micro_amount_beyond_display_precision(db):
    data = seed(db)
    db.add(CloudCostLineItem(
        account_id=data.account.id,
        cloud_type="aliyun",
        billing_cycle="2026-07",
        provider_bill_id="micro-allocation",
        cloud_resource_id=data.resource.id,
        resource_identifier=data.resource.instance_id,
        product_name="ECS",
        amount=Decimal("0.000006029800"),
    ))
    db.commit()

    result = FinOpsService.recalculate_allocations(
        db, billing_cycle="2026-07", user_id=data.admin.id
    )

    run = db.get(FinOpsAllocationRun, result["run_id"])
    allocation = db.scalar(select(FinOpsAllocationResult).where(
        FinOpsAllocationResult.allocation_run_id == run.id
    ))
    assert run.total_amount == Decimal("0.000006029800")
    assert run.allocated_amount == Decimal("0.000006029800")
    assert allocation.amount == Decimal("0.000006029800")


def test_refund_allocation_preserves_signed_evidence_and_snapshot(db):
    data = seed(db)
    db.add(CloudCostLineItem(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07",
        provider_bill_id="refund-1", cloud_resource_id=data.resource.id,
        resource_identifier=data.resource.instance_id, product_name="ECS",
        amount=Decimal("-10"), currency="CNY",
    ))
    db.commit()

    breakdown = FinOpsService.cost_breakdown(db, billing_cycle="2026-07", include_evidence=True)
    assert breakdown["total"] == -10
    assert breakdown["business_allocated"] == -10
    assert sum(item["amount"] for item in breakdown["allocation_evidence"]) == -10
    snapshot = FinOpsService.recalculate_allocations(db, billing_cycle="2026-07", user_id=data.admin.id)
    run = db.get(FinOpsAllocationRun, snapshot["run_id"])
    assert (run.total_amount, run.allocated_amount, run.currency) == (-10, -10, "CNY")
    result = db.scalar(select(FinOpsAllocationResult).where(FinOpsAllocationResult.allocation_run_id == run.id))
    assert (result.amount, result.currency) == (-10, "CNY")


def test_mixed_currency_breakdown_requires_explicit_currency(db):
    data = seed(db)
    db.add_all([
        CloudCostLineItem(account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07",
                          provider_bill_id=f"bill-{code}", cloud_resource_id=data.resource.id,
                          resource_identifier=data.resource.instance_id, product_name="ECS", amount=100, currency=code)
        for code in ("CNY", "USD")
    ])
    db.commit()

    with pytest.raises(Exception, match="多个币种"):
        FinOpsService.cost_breakdown(db, billing_cycle="2026-07")
    assert FinOpsService.cost_breakdown(db, billing_cycle="2026-07", currency="CNY")["total"] == 100
    assert FinOpsService.cost_breakdown(db, billing_cycle="2026-07", currency="USD")["currency"] == "USD"


def test_resource_bill_replaces_only_same_currency_product_summary(db):
    data = seed(db)
    db.add(CloudCostLineItem(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07",
        provider_bill_id="cny-resource", cloud_resource_id=data.resource.id,
        resource_identifier=data.resource.instance_id, product_name="ECS", amount=100, currency="CNY",
    ))
    db.add(CloudResourceCost(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07",
        product_name="USD product", amount=30, currency="USD",
    ))
    db.commit()

    usd = FinOpsService.cost_breakdown(db, billing_cycle="2026-07", currency="USD")
    assert (usd["total"], usd["product_billed"], usd["currency"]) == (30, 30, "USD")


def test_allocation_separates_business_platform_and_keeps_versioned_evidence(db):
    data = seed(db)
    db.add_all([
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="ecs",
            cloud_resource_id=data.resource.id, resource_identifier="i-pay", product_name="ECS", amount=100,
        ),
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="lb",
            cloud_resource_id=data.platform_resource.id, resource_identifier="lb-shared", product_name="LB", amount=40,
        ),
    ])
    db.commit()

    breakdown = FinOpsService.cost_breakdown(db, billing_cycle="2026-07", include_evidence=True)
    assert breakdown["business_allocated"] == 100
    assert breakdown["platform"] == 40
    assert breakdown["allocated"] == 140
    assert breakdown["unallocated"] == 0

    first = FinOpsService.recalculate_allocations(db, billing_cycle="2026-07", user_id=data.admin.id)
    second = FinOpsService.recalculate_allocations(db, billing_cycle="2026-07", user_id=data.admin.id)
    assert (first["calculation_version"], second["calculation_version"]) == (1, 2)
    scopes = set(db.execute(select(FinOpsAllocationResult.allocation_scope)).scalars().all())
    assert scopes == {"business_system", "platform"}


def test_business_owner_scope_excludes_other_system(db):
    data = seed(db)
    system_ids, application_ids = FinOpsService.data_scope(db, user_id=data.owner.id, role="developer")
    assert system_ids == {data.system.id}
    assert application_ids == {data.application.id}
    assert [item["id"] for item in FinOpsService.list_business_systems(db, system_ids=system_ids)] == [data.system.id]


def test_recommendation_timeline_requires_order_and_records_execution_evidence(db):
    data = seed(db)
    recommendation = FinOpsRecommendation(
        recommendation_type="low_cpu_utilization", title="调整 payment-api 规格", application_id=data.application.id,
        cloud_resource_id=data.resource.id, estimated_monthly_saving=30, status="open",
        due_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(recommendation)
    db.commit()

    approved = FinOpsService.transition_recommendation(
        db, recommendation_id=recommendation.id, target_status="approved", user_id=data.admin.id,
        assignee_id=data.owner.id,
    )
    assert approved.approved_at is not None and approved.assignee_id == data.owner.id
    executed = FinOpsService.transition_recommendation(
        db, recommendation_id=recommendation.id, target_status="executed", user_id=data.admin.id,
        execution_reference="CHG-2026-0716", rollback_plan="恢复原实例规格",
    )
    assert executed.executed_at is not None
    assert executed.execution_reference == "CHG-2026-0716"
    assert executed.rollback_plan == "恢复原实例规格"
    verified = FinOpsService.transition_recommendation(
        db, recommendation_id=recommendation.id, target_status="verified", user_id=data.admin.id,
        verified_saving=28,
    )
    assert verified.verified_at is not None and verified.verified_saving == 28
    actions = set(db.execute(select(FinOpsAuditLog.action)).scalars().all())
    assert {"recommendation.approved", "recommendation.executed", "recommendation.verified"} <= actions


def test_unified_finops_audit_snapshots_keep_governance_facts_but_exclude_free_text(db):
    """P1-05 snapshots must not turn cost/configuration text into another secret store."""
    data = seed(db)
    data.system.description = "内部业务说明"
    data.system.tags = {"owner_email": "owner@example.test"}
    rule = CostAllocationRule(
        name="shared-cost", business_system_id=data.system.id, allocation_ratio=Decimal("0.25"),
        rule_definition={"tag_expression": "environment=prod"},
    )
    budget = FinOpsBudget(
        scope_type="business_system", scope_id=data.system.id, billing_cycle="2026-09",
        amount=Decimal("1234.56"), note="内部预算备注",
    )
    recommendation = FinOpsRecommendation(
        recommendation_type="low_cpu_utilization", title="不应记录的建议标题",
        status="open", risk_level="low", estimated_monthly_saving=Decimal("12.34"),
        evidence={"raw": "provider payload"}, note="不应记录的备注",
        execution_reference="CHG-private", rollback_plan="内部回滚方案",
    )
    db.add_all([rule, budget, recommendation])
    db.commit()

    business = _audit_business_system_snapshot(data.system)
    allocation = _audit_allocation_rule_snapshot(rule)
    budget_snapshot = _audit_budget_snapshot(budget)
    recommendation_snapshot = _audit_recommendation_snapshot(recommendation)

    assert business["description_configured"] and business["tags_configured"]
    assert "description" not in business and "tags" not in business
    assert allocation["allocation_ratio"] == "0.25000000"
    assert allocation["rule_definition_configured"] and "rule_definition" not in allocation
    assert budget_snapshot["amount"] == "1234.560000000000"
    assert budget_snapshot["note_configured"] and "note" not in budget_snapshot
    assert recommendation_snapshot["estimated_monthly_saving"] == "12.340000000000"
    assert recommendation_snapshot["evidence_configured"]
    assert not {"title", "evidence", "note", "execution_reference", "rollback_plan"} & recommendation_snapshot.keys()


def test_business_system_route_attaches_a_committed_safe_change_snapshot(db):
    data = seed(db)
    request = Request({"type": "http", "method": "POST", "path": "/api/finops/business-systems", "headers": []})

    create_business_system(
        BusinessSystemCreate(
            code="audited-system", name="审计业务系统", description="不得写入统一审计", tags={"secret": "value"},
        ),
        db=db,
        user=data.admin,
        request=request,
    )

    changes = request.scope["state"]["audit_changes"]
    assert len(changes) == 1
    assert changes[0]["entity"] == "finops_business_system"
    assert changes[0]["before"] is None
    assert changes[0]["after"]["description_configured"]
    assert changes[0]["after"]["tags_configured"]
    assert "description" not in changes[0]["after"]
    assert "tags" not in changes[0]["after"]


def test_component_creation_uses_actor_as_default_owner_without_duplicate_keyword(db):
    data = seed(db)

    component = FinOpsService.create_component(
        db,
        application_id=data.application.id,
        payload=ApplicationComponentCreate(code="worker", name="后台任务"),
        user_id=data.admin.id,
    )

    assert component.owner_id == data.admin.id
    assert component.application_id == data.application.id


def test_application_fact_snapshots_and_route_exclude_specs_and_descriptions(db):
    data = seed(db)
    component = FinOpsService.create_component(
        db, application_id=data.application.id,
        payload=ApplicationComponentCreate(code="audited", name="审计组件", description="private", tags={"private": "value"}),
        user_id=data.admin.id,
    )
    binding = db.scalar(select(ApplicationResourceBinding))
    request = Request({"type": "http", "method": "POST", "path": "/api/finops/applications/1/resource-requirements", "headers": []})

    create_requirement(
        data.application.id,
        ResourceRequirementCreate(
            resource_type="RDS", desired_spec={"password": "not-audit"},
            capacity_baseline={"private": "not-audit"}, description="private description",
        ),
        db=db, user=data.admin, request=request,
    )

    component_snapshot = _audit_component_snapshot(component)
    binding_snapshot = _audit_binding_snapshot(binding)
    requirement_change = request.scope["state"]["audit_changes"][0]
    requirement_snapshot = requirement_change["after"]
    assert component_snapshot["description_configured"] and component_snapshot["tags_configured"]
    assert not {"description", "tags"} & component_snapshot.keys()
    assert binding_snapshot["note_configured"] is False and "note" not in binding_snapshot
    assert requirement_snapshot["desired_spec_configured"]
    assert requirement_snapshot["capacity_baseline_configured"]
    assert requirement_snapshot["description_configured"]
    assert not {"desired_spec", "capacity_baseline", "description"} & requirement_snapshot.keys()


def test_finops_task_snapshot_excludes_payload_results_and_error_text(db):
    task = FinOpsTask(
        task_no="finops-test-1", action="cost_line_items_sync", dedupe_key="audit-test",
        payload={"account": "private"}, result={"provider_response": "private"},
        error_message="provider endpoint and token must not enter the operation audit",
    )
    db.add(task)
    db.commit()

    snapshot = _audit_task_snapshot(task)

    assert snapshot["payload_configured"] and snapshot["result_configured"] and snapshot["error_present"]
    assert not {"payload", "result", "error_message", "dedupe_key"} & snapshot.keys()


def test_finops_sync_route_records_only_accepted_task_metadata(db):
    data = seed(db)
    request = Request({"type": "http", "method": "POST", "path": "/api/finops/costs/sync", "headers": []})

    sync_cost_line_items(
        billing_cycle="2026-09", cloud_type=None, background_tasks=None,
        db=db, user=data.admin, request=request,
    )

    changes = request.scope["state"]["audit_changes"]
    assert len(changes) == 1
    assert changes[0]["entity"] == "finops_task"
    assert changes[0]["after"]["action"] == "cost_line_items_sync"
    assert changes[0]["after"]["payload_configured"]
    assert "payload" not in changes[0]["after"]


def test_business_metric_route_records_safe_before_and_after_snapshots(db):
    data = seed(db)
    request = Request({"type": "http", "method": "POST", "path": "/api/finops/business-metrics", "headers": []})
    payload = BusinessMetricUpsert(
        business_system_id=data.system.id, billing_cycle="2026-09", metric_name="orders",
        metric_value=10, unit="count", note="private business explanation",
    )
    upsert_business_metric_route(payload, db=db, user=data.admin, request=request)
    payload = payload.model_copy(update={"metric_value": 20})
    upsert_business_metric_route(payload, db=db, user=data.admin, request=request)

    created, updated = request.scope["state"]["audit_changes"]
    assert created["before"] is None
    assert updated["before"]["metric_value"] == 10
    assert updated["after"]["metric_value"] == 20
    assert updated["after"]["note_configured"]
    assert "note" not in updated["after"]


def test_unit_cost_uses_governed_business_metric(db):
    data = seed(db)
    cycle = FinOpsService.current_cycle()
    db.add(CloudCostLineItem(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle, provider_bill_id="unit-cost",
        cloud_resource_id=data.resource.id, resource_identifier="i-pay", product_name="ECS", amount=120,
    ))
    db.commit()
    FinOpsService.upsert_business_metric(db, payload=BusinessMetricUpsert(
        business_system_id=data.system.id, billing_cycle=cycle, metric_name="completed_orders",
        metric_value=3000, unit="单",
    ), user_id=data.admin.id)

    rows = FinOpsService.unit_costs(db, billing_cycle=cycle)
    assert len(rows) == 1
    assert rows[0]["cost"] == 120
    assert rows[0]["unit_cost"] == 0.04


def test_scoped_dashboard_quality_and_cloud_comparison_use_same_cost_facts(db):
    data = seed(db)
    cycle = FinOpsService.current_cycle()
    db.add(CloudCostLineItem(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle, provider_bill_id="dashboard",
        cloud_resource_id=data.resource.id, resource_identifier="i-pay", product_name="ECS", amount=90,
    ))
    db.commit()

    summary = FinOpsService.executive_summary(db, billing_cycle=cycle, system_ids={data.system.id})
    quality = FinOpsService.data_quality(db)
    comparison = FinOpsService.cloud_cost_comparison(db, billing_cycle=cycle, system_ids={data.system.id})
    lines = FinOpsService.list_cost_line_items(db, billing_cycle=cycle, system_ids={data.system.id})

    assert summary["total"] == 90
    assert summary["allocation_coverage"] == 100
    assert quality["resource_ownership_rate"] == 100
    assert quality["bill_match_rate"] == 100
    assert comparison[0]["average_cost"] == 90
    assert lines["total"] == 1


def test_cost_analytics_keeps_real_daily_granularity_and_provider_matrix(db):
    data = seed(db)
    db.add_all([
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="daily-1",
            cloud_resource_id=data.resource.id, product_name="ECS", billing_date=date(2026, 7, 1),
            amount=10, payable_amount=8, currency="CNY",
        ),
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="monthly-only",
            cloud_resource_id=data.resource.id, product_name="ECS", billing_date=None,
            amount=20, payable_amount=18, currency="CNY",
        ),
    ])
    db.commit()

    daily = FinOpsService.cost_analytics_summary(
        db, start_date=date(2026, 7, 1), end_date=date(2026, 7, 31), granularity="day",
    )
    monthly = FinOpsService.cost_analytics_summary(
        db, start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), granularity="month",
    )
    matrix = FinOpsService.provider_cost_matrix(db, anchor_date=date(2026, 7, 1))

    assert daily["total"] == 10
    assert daily["trend"] == [{"bucket": "2026-07-01", "amount": 10.0}]
    assert daily["data_quality"]["undated_line_count"] == 1
    assert monthly["total"] == 30
    quarterly = FinOpsService.cost_analytics_summary(
        db, start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), granularity="quarter",
    )
    assert quarterly["trend"] == [{"bucket": "2026-Q3", "amount": 30.0}]
    assert matrix["items"][0]["quarter"] == {"amount": 30.0, "available": True}
    assert matrix["items"][0]["day"] == {"amount": 10.0, "available": True}
    assert matrix["items"][0]["month"]["amount"] == 30
    assert matrix["items"][0]["completeness"] == 50


def test_cost_flow_uses_only_bill_resource_and_confirmed_ownership_facts(db):
    data = seed(db)
    unbound_resource = CloudResource(
        account_id=data.account.id, cloud_type="aliyun", resource_type="RDS", instance_id="rds-unbound",
        instance_name="unbound-db", region="cn-test", status="Running", inventory_state="active",
    )
    db.add(unbound_resource)
    db.flush()
    db.add_all([
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="flow-ecs",
            cloud_resource_id=data.resource.id, resource_identifier=data.resource.instance_id,
            product_name="ECS", amount=100, currency="CNY",
        ),
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="flow-lb",
            cloud_resource_id=data.platform_resource.id, resource_identifier=data.platform_resource.instance_id,
            product_name="SLB", amount=20, currency="CNY",
        ),
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="flow-rds",
            cloud_resource_id=unbound_resource.id, resource_identifier=unbound_resource.instance_id,
            product_name="RDS", amount=30, currency="CNY",
        ),
    ])
    db.commit()

    result = FinOpsDashboardService.cost_flow(db, billing_cycle="2026-07")
    nodes = {item["id"]: item for item in result["nodes"]}
    links = {(item["source"], item["target"]): item["amount"] for item in result["links"]}

    assert result["flow_total"] == 150
    assert result["unallocated"] == 30
    assert nodes["business:%s" % data.system.id]["amount"] == 100
    assert nodes["platform:shared"]["amount"] == 20
    assert nodes["unallocated:governance"]["amount"] == 30
    assert links[("product:ECS", "resource:ECS")] == 100
    assert links[("resource:ECS", "business:%s" % data.system.id)] == 100
    assert links[("resource:RDS", "unallocated:governance")] == 30


def test_cost_flow_does_not_promote_unconfirmed_binding_or_fabricate_relation(db):
    data = seed(db)
    proposed_resource = CloudResource(
        account_id=data.account.id, cloud_type="aliyun", resource_type="Redis", instance_id="redis-proposed",
        instance_name="candidate-cache", region="cn-test", status="Running", inventory_state="active",
    )
    db.add(proposed_resource)
    db.flush()
    db.add(ApplicationResourceBinding(
        application_id=data.application.id, cloud_resource_id=proposed_resource.id,
        ownership_type="dedicated", mapping_source="auto", confidence="proposed",
        allocation_ratio=1, valid_from="2026-07",
    ))
    db.add(CloudCostLineItem(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="flow-proposed",
        cloud_resource_id=proposed_resource.id, resource_identifier=proposed_resource.instance_id,
        product_name="Redis", amount=45, currency="CNY",
    ))
    db.commit()

    result = FinOpsDashboardService.cost_flow(db, billing_cycle="2026-07")
    terminal_links = {(item["source"], item["target"]) for item in result["links"]}

    assert ("resource:Redis", "unallocated:governance") in terminal_links
    assert ("resource:Redis", "business:%s" % data.system.id) not in terminal_links
    assert result["unallocated"] == 45


def test_cost_flow_honors_business_data_scope_and_hides_global_unallocated(db):
    data = seed(db)
    other_resource = CloudResource(
        account_id=data.account.id, cloud_type="aliyun", resource_type="ECS", instance_id="i-search",
        instance_name="search-api-1", region="cn-test", status="Running", inventory_state="active",
    )
    db.add(other_resource)
    db.flush()
    db.add(ApplicationResourceBinding(
        application_id=data.other_application.id, cloud_resource_id=other_resource.id,
        ownership_type="dedicated", mapping_source="manual", confidence="confirmed",
        allocation_ratio=1, valid_from="2026-07",
    ))
    db.add_all([
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="flow-owner",
            cloud_resource_id=data.resource.id, resource_identifier=data.resource.instance_id,
            product_name="ECS", amount=60, currency="CNY",
        ),
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="flow-other",
            cloud_resource_id=other_resource.id, resource_identifier=other_resource.instance_id,
            product_name="ECS", amount=90, currency="CNY",
        ),
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-07", provider_bill_id="flow-global-unmatched",
            cloud_resource_id=None, resource_identifier="orphan", product_name="OSS", amount=25, currency="CNY",
        ),
    ])
    db.commit()

    result = FinOpsDashboardService.cost_flow(
        db, billing_cycle="2026-07", system_ids={data.system.id}, application_ids={data.application.id},
    )
    node_ids = {item["id"] for item in result["nodes"]}

    assert result["flow_total"] == 60
    assert result["unallocated"] == 0
    assert "business:%s" % data.system.id in node_ids
    assert "business:%s" % data.other_system.id not in node_ids
    assert "unallocated:governance" not in node_ids


def test_efficiency_engine_uses_cost_and_p95_evidence(db):
    data = seed(db)
    cycle = FinOpsService.current_cycle()
    data.resource.status = "Stopped"
    db.add(CloudCostLineItem(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle, provider_bill_id="idle",
        cloud_resource_id=data.resource.id, resource_identifier="i-pay", product_name="ECS", amount=50,
    ))
    now = datetime.now(timezone.utc)
    db.add_all([
        CloudResourceMonitor(
            resource_id=data.resource.id, account_id=data.account.id, cloud_type="aliyun",
            metric_name="cpu_utilization", metric_value=5, unit="percent",
            collected_at=now - timedelta(minutes=index * 5),
        )
        for index in range(24)
    ])
    db.commit()

    findings = FinOpsService.efficiency_findings(db)
    resource_findings = [item for item in findings if item["resource_id"] == data.resource.id]
    types = {item["type"] for item in resource_findings}
    assert "stopped_but_retained" in types
    assert "low_cpu_utilization" in types
    low_utilization = next(item for item in resource_findings if item["type"] == "low_cpu_utilization")
    assert low_utilization["metric"]["p99"] == 5
    assert low_utilization["dependency"]["topology_complete"] is False


def test_recommendation_generation_prefetches_existing_findings_once(db, monkeypatch):
    data = seed(db)
    resource_id = data.resource.id
    admin_id = data.admin.id
    db.add(FinOpsRecommendation(
        recommendation_type="low_cpu_utilization",
        title="already open",
        cloud_resource_id=resource_id,
        status="open",
    ))
    db.commit()
    findings = [
        {"resource_id": resource_id, "type": "low_cpu_utilization", "name": "payment-api-1"},
        {"resource_id": resource_id, "type": "unowned_resource", "name": "payment-api-1"},
        {"resource_id": resource_id, "type": "cost_anomaly", "name": "payment-api-1"},
        {"resource_id": resource_id, "type": "unowned_resource", "name": "payment-api-1"},
    ]
    monkeypatch.setattr(FinOpsService, "efficiency_findings", lambda _db: findings)
    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        result = FinOpsService.generate_recommendations(db, user_id=admin_id)
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert result == {"created": 2, "existing": 2}
    # bindings + eager applications + current-cycle costs + active keys.
    assert len(selects) == 4
    assert len(db.scalars(select(FinOpsRecommendation)).all()) == 3
    assert len(db.scalars(select(FinOpsAuditLog).where(
        FinOpsAuditLog.action == "recommendation.generate"
    )).all()) == 2
    assert FinOpsService.generate_recommendations(db, user_id=admin_id) == {"created": 0, "existing": 4}


def test_usage_ratio_rule_uses_explicit_usage_evidence(db):
    data = seed(db)
    db.add(CloudResourceCost(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle="2026-06",
        product_name="shared-k8s", amount=200,
    ))
    db.commit()
    FinOpsService.create_allocation_rule(db, payload=CostAllocationRuleCreate(
        name="按请求量分摊", business_system_id=data.system.id, cloud_type="aliyun",
        product_name="shared-k8s", allocation_method="usage_ratio", allocation_ratio=1,
        rule_definition={"usage_value": 2500, "total_usage": 10000},
    ), user_id=data.admin.id)

    breakdown = FinOpsService.cost_breakdown(db, billing_cycle="2026-06")
    assert breakdown["business_allocated"] == 50
    assert breakdown["unallocated"] == 150


@pytest.mark.parametrize("bill_count", [1, 12])
@pytest.mark.parametrize("denominator", [0, 100])
def test_usage_ratio_reads_metrics_once_per_rule_and_refreshes_next_request(db, bill_count, denominator):
    data = seed(db)
    numerator_id, denominator_id = data.resource.id, data.platform_resource.id
    account_id = data.account.id
    now = datetime.now(timezone.utc)
    db.add_all([
        CloudResourceCost(account_id=account_id, cloud_type="aliyun", billing_cycle="2026-06",
                          product_name=f"shared-{index}", amount=100)
        for index in range(bill_count)
    ])
    db.add(CostAllocationRule(
        name="measured usage", business_system_id=data.system.id, allocation_method="usage_ratio",
        allocation_ratio=1, rule_definition={"metric_name": "requests", "resource_ids": [numerator_id],
                                           "total_resource_ids": [denominator_id], "window_days": 7},
    ))
    for resource_id, value, metric_name, timestamp in [
        (numerator_id, 25, "requests", now),
        (denominator_id, denominator, "requests", now),
        (numerator_id, 900, "requests", now - timedelta(days=8)),
        (numerator_id, 900, "other_metric", now),
    ]:
        db.add(CloudResourceMonitor(resource_id=resource_id, account_id=account_id, cloud_type="aliyun",
                                    metric_name=metric_name, metric_value=value, collected_at=timestamp))
    db.commit()
    statements = []

    def count_reads(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", count_reads)
    try:
        result = FinOpsService.cost_breakdown(db, billing_cycle="2026-06", include_evidence=True)
    finally:
        event.remove(engine, "before_cursor_execute", count_reads)
    expected = bill_count * 25 if denominator else 0
    assert result["business_allocated"] == expected
    assert result["unallocated"] == bill_count * 100 - expected
    assert sum("FROM cloud_resource_monitor" in stmt for stmt in statements) == 1
    assert not any("FROM cloud_resources" in stmt for stmt in statements)
    assert sum(float(item["amount"]) for item in result["allocation_evidence"]) == bill_count * 100

    # Cache must not survive into another request, even for a zero denominator.
    db.add(CloudResourceMonitor(resource_id=denominator_id, account_id=account_id, cloud_type="aliyun",
                                metric_name="requests", metric_value=100, collected_at=now + timedelta(seconds=1)))
    db.commit()
    refreshed = FinOpsService.cost_breakdown(db, billing_cycle="2026-06")
    assert refreshed["business_allocated"] == bill_count * (12.5 if denominator else 25)


def test_tag_ratio_rules_prefetch_resource_tags_for_all_billed_resources(db):
    data = seed(db)
    cycle = FinOpsService.current_cycle()
    resources = [
        CloudResource(
            account_id=data.account.id, cloud_type="aliyun", resource_type="ECS",
            instance_id=f"i-tag-{index}", instance_name=f"tagged-{index}", region="cn-test",
            status="Running", inventory_state="active", tags={"team": "payments"},
        )
        for index in range(2)
    ]
    db.add_all(resources)
    db.flush()
    db.add(CostAllocationRule(
        name="team tag allocation", business_system_id=data.system.id, account_id=data.account.id,
        allocation_method="tag_ratio", allocation_ratio=1, rule_definition={"tags": {"team": "payments"}},
    ))
    db.add_all([
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle,
            provider_bill_id=f"tagged-{index}", cloud_resource_id=resource.id,
            resource_identifier=resource.instance_id, product_name="ECS", amount=10,
        )
        for index, resource in enumerate(resources)
    ])
    db.commit()
    statements = []
    engine = db.get_bind()

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        breakdown = FinOpsService.cost_breakdown(db, billing_cycle=cycle)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert breakdown["business_allocated"] == 20
    tag_queries = [statement for statement in statements if "FROM cloud_resources" in statement]
    assert len(tag_queries) == 1
    assert " IN " in tag_queries[0]


def test_nonprod_night_rule_requires_samples_across_multiple_nights(db):
    data = seed(db)
    environment = Environment(application_id=data.application.id, name="测试", env_type="test")
    db.add(environment)
    db.flush()
    binding = db.scalar(select(ApplicationResourceBinding).where(
        ApplicationResourceBinding.cloud_resource_id == data.resource.id
    ))
    binding.environment_id = environment.id
    now = datetime.now(timezone.utc)
    local_now = now.astimezone(module.ZoneInfo("Asia/Shanghai"))
    samples = []
    for day_offset in range(1, 4):
        local_night = (local_now - timedelta(days=day_offset)).replace(hour=23, minute=0, second=0, microsecond=0)
        for minute_offset in range(0, 20, 5):
            samples.append(CloudResourceMonitor(
                resource_id=data.resource.id, account_id=data.account.id, cloud_type="aliyun",
                metric_name="cpu_utilization", metric_value=4, unit="percent",
                collected_at=(local_night + timedelta(minutes=minute_offset)).astimezone(timezone.utc),
            ))
    db.add_all(samples)
    db.commit()

    findings = FinOpsService.efficiency_findings(db)
    night = next(item for item in findings if item["type"] == "nonprod_night_running")
    assert night["metric"] == {"name": "night_activity", "sample_count": 12, "night_count": 3}


def test_executive_summary_includes_environment_cost_share(db):
    data = seed(db)
    environment = Environment(application_id=data.application.id, name="生产", env_type="prod")
    db.add(environment)
    db.flush()
    binding = db.scalar(select(ApplicationResourceBinding).where(
        ApplicationResourceBinding.cloud_resource_id == data.resource.id
    ))
    binding.environment_id = environment.id
    cycle = FinOpsService.current_cycle()
    db.add(CloudCostLineItem(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle, provider_bill_id="env-cost",
        cloud_resource_id=data.resource.id, resource_identifier=data.resource.instance_id, product_name="ECS", amount=80,
    ))
    db.commit()

    summary = FinOpsService.executive_summary(db, billing_cycle=cycle)
    assert summary["by_environment"] == [{"environment": "生产", "amount": 80.0, "share": 100.0}]


def test_budget_notification_is_opt_in_and_daily_deduplicated(db, monkeypatch):
    data = seed(db)
    cycle = FinOpsService.current_cycle()
    db.add_all([
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle, provider_bill_id="budget-cost",
            cloud_resource_id=data.resource.id, resource_identifier=data.resource.instance_id, product_name="ECS", amount=90,
        ),
        FinOpsBudget(scope_type="business_system", scope_id=data.system.id, billing_cycle=cycle, amount=100, alert_threshold=0.8),
        MonitorNotification(name="finops", channel_type="webhook", config={}, policy={"finops_budget": True}, enabled=True),
        MonitorNotification(name="alerts-only", channel_type="webhook", config={}, policy={}, enabled=True),
    ])
    db.commit()
    delivered = []
    monkeypatch.setattr(module, "send_notification", lambda channel, payload: delivered.append((channel.name, payload)))

    first = FinOpsService.dispatch_budget_alerts(db, billing_cycle=cycle, user_id=data.admin.id)
    second = FinOpsService.dispatch_budget_alerts(db, billing_cycle=cycle, user_id=data.admin.id)

    assert first["alert_count"] == 1 and first["channel_count"] == 1
    assert [name for name, _ in delivered] == ["finops"]
    assert second["items"][0]["status"] == "deduplicated"
    assert db.scalar(select(MonitorAnnotation).where(MonitorAnnotation.event_type == "finops.budget.notification")) is not None


def test_application_and_department_budgets_use_their_own_cost_scope(db):
    data = seed(db)
    data.system.department = "财务科技部"
    cycle = FinOpsService.current_cycle()
    db.add_all([
        CloudCostLineItem(
            account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle, provider_bill_id="scoped-budget-cost",
            cloud_resource_id=data.resource.id, resource_identifier=data.resource.instance_id, product_name="ECS", amount=90,
        ),
        FinOpsBudget(scope_type="application", scope_id=data.application.id, billing_cycle=cycle, amount=100, alert_threshold=0.8),
        FinOpsBudget(scope_type="department", scope_id=data.system.id, billing_cycle=cycle, amount=100, alert_threshold=0.8),
    ])
    db.commit()

    alerts = FinOpsService.executive_summary(db, billing_cycle=cycle)["budget_alerts"]

    assert {(item["scope_type"], item["scope_name"], item["actual"]) for item in alerts} == {
        ("application", "payment-api", 90.0),
        ("department", "财务科技部", 90.0),
    }


def test_reconciliation_accepts_explicit_zero_product_and_resource_bills(db):
    data = seed(db)
    cycle = FinOpsService.current_cycle()
    db.add(CloudResourceCost(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle,
        product_name="Total", amount=0, raw_data={"source": "provider_billing"},
    ))
    db.add(CloudBillSnapshot(
        account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle,
        sync_batch_no="zero-bill", status="success", item_count=0, total_amount=0,
    ))
    db.commit()

    item = FinOpsService.billing_reconciliation(db, billing_cycle=cycle)["items"][0]

    assert item["status"] == "matched"
    assert item["explanation"] == "差异在 1% 容差内"


def test_reconciliation_batches_account_bill_queries(db):
    data = seed(db)
    cycle = FinOpsService.current_cycle()
    second = CloudAccount(name="second-billing-account", cloud_type="tencent", access_key="ak2", secret_key="sk2", status="active")
    db.add(second)
    db.flush()
    db.add_all([
        CloudResourceCost(account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle, product_name="ECS", amount=10),
        CloudResourceCost(account_id=second.id, cloud_type="tencent", billing_cycle=cycle, product_name="CVM", amount=20),
        CloudBillSnapshot(account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle, sync_batch_no="first", status="success", item_count=1, total_amount=10),
        CloudBillSnapshot(account_id=second.id, cloud_type="tencent", billing_cycle=cycle, sync_batch_no="second", status="success", item_count=1, total_amount=20),
    ])
    db.commit()

    statements = []
    engine = db.get_bind()

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        # The shared cross-dialect fixture may open a SAVEPOINT for test
        # isolation. Count only application reads, which is what this
        # regression protects against.
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        result = FinOpsService.billing_reconciliation(db, billing_cycle=cycle)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert {item["account_name"] for item in result["items"]} == {"billing-account", "second-billing-account"}
    # Accounts + grouped product totals + grouped resource totals + latest snapshots.
    assert len(statements) == 4


def test_prometheus_metrics_fallback_uses_linked_resource_target(db, monkeypatch):
    data = seed(db)
    datasource = MonitorDatasource(
        name="prometheus", datasource_type="prometheus", base_url="http://prometheus", enabled=True,
    )
    db.add(datasource)
    db.flush()
    db.add(MonitorTarget(
        datasource_id=datasource.id, external_id="node-1", target_type="host", name="node-1",
        address="10.0.0.1:9100", resource_id=data.resource.id,
    ))
    db.commit()
    payload = {"data": {"result": [{"metric": {"instance": "10.0.0.1:9100"}, "values": [[1751328000, "6.25"]]}]}}
    monkeypatch.setattr(module.MonitoringService, "prometheus_range_query", lambda *_args, **_kwargs: payload)

    samples = FinOpsService._prometheus_resource_metrics(
        db, resources=[data.resource],
        start_time=datetime(2025, 7, 1, tzinfo=timezone.utc),
        end_time=datetime(2025, 7, 2, tzinfo=timezone.utc),
    )

    assert {sample.metric_name for sample in samples} == {"cpu_utilization", "memory_utilization"}
    assert all(sample.resource_identifier == data.resource.instance_id for sample in samples)


def test_metric_sync_prefetches_existing_samples_for_all_accounts(db, monkeypatch):
    data = seed(db)
    second_account = CloudAccount(
        name="metrics-second-account", cloud_type="tencent", access_key="ak", secret_key="sk", status="active"
    )
    db.add(second_account)
    db.flush()
    second_resource = CloudResource(
        account_id=second_account.id, cloud_type="tencent", resource_type="ECS",
        instance_id="i-metrics-second", instance_name="metrics-second", region="cn-test",
        status="Running", inventory_state="active",
    )
    db.add(second_resource)
    db.commit()

    class Provider:
        @staticmethod
        def get_resource_metrics(*, resources, end_time, **_kwargs):
            return SimpleNamespace(
                supported=True,
                items=[module.ResourceMetricSample(
                    resource_identifier=resources[0]["instance_id"], metric_name="cpu_utilization",
                    value=5, collected_at=end_time,
                )],
            )

    monkeypatch.setattr(module, "provider_from_account", lambda _account: Provider())
    monkeypatch.setattr(FinOpsService, "_audit_finops", lambda *args, **kwargs: None)
    statements = []
    engine = db.get_bind()

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        result = FinOpsService.sync_resource_metrics(db, user_id=data.admin.id)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert [item["written"] for item in result["items"]] == [1, 1]
    # Existing samples are read once for the whole selected account set.
    assert sum("cloud_resource_monitor" in statement.lower() for statement in statements) == 1


def test_metric_sync_deduplicates_utc_samples_across_requests_and_accounts(db, monkeypatch):
    data = seed(db)
    account = CloudAccount(name="second-metric-source", cloud_type="tencent", access_key="ak", secret_key="sk")
    db.add(account)
    db.flush()
    # Identical provider IDs can belong to different accounts.
    db.add(CloudResource(account_id=account.id, cloud_type="tencent", resource_type="ECS",
                         instance_id=data.resource.instance_id, inventory_state="active"))
    db.commit()
    instant = datetime.now(timezone.utc) - timedelta(minutes=5)
    local_instant = instant.astimezone(timezone(timedelta(hours=8)))
    calls = []

    def provider_for(account):
        calls.append(account.cloud_type)
        point = module.ResourceMetricSample(resource_identifier="i-pay", metric_name="cpu_utilization",
                                             value=5, collected_at=local_instant)
        return SimpleNamespace(get_resource_metrics=lambda **kwargs: SimpleNamespace(
            supported=True, items=[point, point]
        ))

    monkeypatch.setattr(module, "provider_from_account", provider_for)
    first = FinOpsService.sync_resource_metrics(db, cloud_types={"aliyun"})
    assert calls == ["aliyun"]
    assert [item["written"] for item in first["items"]] == [1]
    second = FinOpsService.sync_resource_metrics(db)
    assert {item["cloud_type"]: item["written"] for item in second["items"]} == {"aliyun": 0, "tencent": 1}
    third = FinOpsService.sync_resource_metrics(db)
    assert all(item["written"] == 0 for item in third["items"])
    assert len(db.scalars(select(CloudResourceMonitor)).all()) == 2


def test_auto_execution_rejects_unprotected_recommendation(db):
    data = seed(db)
    recommendation = FinOpsRecommendation(
        recommendation_type="nonprod_night_running", title="夜间停止测试实例", status="approved", risk_level="low",
        application_id=data.application.id, cloud_resource_id=data.resource.id,
        evidence={"finding": {"dependency": {"topology_complete": False}}},
    )
    db.add(recommendation)
    db.commit()

    with pytest.raises(Exception, match="环境|拓扑"):
        FinOpsService.auto_execute_recommendation(db, recommendation_id=recommendation.id, user_id=data.admin.id)


def test_auto_execution_and_rollback_use_existing_cloud_task_audit_path(db, monkeypatch):
    data = seed(db)
    environment = Environment(application_id=data.application.id, name="测试", env_type="test")
    db.add(environment)
    db.flush()
    binding = db.scalar(select(ApplicationResourceBinding).where(
        ApplicationResourceBinding.cloud_resource_id == data.resource.id
    ))
    binding.environment_id = environment.id
    data.account.provider_config = {
        "finops_automation": {
            "enabled": True, "allowed_actions": ["stop", "start"],
            "start_hour": 0, "end_hour": 24, "timezone": "Asia/Shanghai",
        }
    }
    recommendation = FinOpsRecommendation(
        recommendation_type="nonprod_night_running", title="夜间停止测试实例", status="approved", risk_level="low",
        application_id=data.application.id, cloud_resource_id=data.resource.id,
        evidence={"finding": {"dependency": {"topology_complete": True, "standby_protected": None}}},
    )
    db.add(recommendation)
    db.commit()
    created_actions = []

    def create_task(_db, *, resource_id, action, user_id, **_kwargs):
        created_actions.append((resource_id, action, user_id))
        return SimpleNamespace(id=len(created_actions), status="queued", error_message=None)

    def run_task(_db, task, _resource, **_kwargs):
        task.status = "success"

    monkeypatch.setattr(module.CloudResourceCenterService, "create_lifecycle_task", create_task)
    monkeypatch.setattr(module.CloudResourceCenterService, "_run_task", run_task)

    executed = FinOpsService.auto_execute_recommendation(
        db, recommendation_id=recommendation.id, user_id=data.admin.id
    )
    rolled_back = FinOpsService.rollback_recommendation(
        db, recommendation_id=recommendation.id, user_id=data.admin.id
    )

    assert executed.execution_reference == "AUTO:CLOUD-TASK:1"
    assert rolled_back.status == "rolled_back"
    assert [action for _, action, _ in created_actions] == ["stop", "start"]


def test_auto_verify_requires_closed_comparable_months_and_an_explicit_zero(db, monkeypatch):
    data = seed(db)
    item = FinOpsRecommendation(recommendation_type="low_cpu_utilization", title="核验月费用",
        cloud_resource_id=data.resource.id, status="executed", currency="CNY",
        executed_at=datetime(2026, 7, 18, tzinfo=timezone.utc))
    def line(cycle, amount):
        return CloudCostLineItem(account_id=data.account.id, cloud_type="aliyun", billing_cycle=cycle,
            cloud_resource_id=data.resource.id, provider_bill_id=cycle, product_name="ECS", amount=amount)
    db.add_all([item, line("2026-06", 30)])
    db.commit()
    monkeypatch.setattr(FinOpsService, 'current_cycle', staticmethod(lambda: '2026-08'))
    with pytest.raises(module.ValidationError, match="尚未结束"):
        FinOpsService._verify_saving_from_bills(db, item)
    monkeypatch.setattr(FinOpsService, 'current_cycle', staticmethod(lambda: '2026-09'))
    with pytest.raises(module.ValidationError, match="缺少"):
        FinOpsService.transition_recommendation(db, recommendation_id=item.id, target_status='verified', user_id=data.admin.id)
    assert item.status == 'executed'
    after = line('2026-08', 0)
    after.currency = 'USD'
    db.add(after)
    db.flush()
    with pytest.raises(module.ValidationError, match="币种"):
        FinOpsService._verify_saving_from_bills(db, item)
    after.currency = 'CNY'
    db.flush()
    assert FinOpsService._verify_saving_from_bills(db, item) == Decimal('30.00')


def test_reconciliation_rejects_cross_currency_and_compares_before_rounding(db):
    data = seed(db)
    cycle = '2026-07'
    cost = CloudResourceCost(account_id=data.account.id, cloud_type='aliyun', billing_cycle=cycle,
        product_name='ECS', amount=1, currency='USD')
    db.add_all([cost, CloudCostLineItem(account_id=data.account.id, cloud_type='aliyun', billing_cycle=cycle,
        provider_bill_id='detail', product_name='ECS', amount=Decimal('1.014'), currency='CNY'),
        CloudBillSnapshot(account_id=data.account.id, cloud_type='aliyun', billing_cycle=cycle,
                          sync_batch_no='complete', status='success', item_count=1)])
    db.commit()
    mixed = FinOpsService.billing_reconciliation(db, billing_cycle=cycle)['items'][0]
    assert mixed['status'] == 'review' and mixed['difference'] is None
    cost.currency = 'CNY'
    db.flush()
    assert FinOpsService.billing_reconciliation(db, billing_cycle=cycle)['items'][0]['status'] == 'mismatch'


def test_allocation_history_pagination_preserves_legacy_list_and_cycle_filter(db):
    data = seed(db)
    db.add_all([FinOpsAllocationRun(billing_cycle='2026-11', calculation_version=version,
        currency='CNY', total_amount=version, created_by=data.admin.id) for version in range(1,26)])
    db.commit()
    first = FinOpsService.list_allocation_runs(db, page=1, page_size=10)
    last = FinOpsService.list_allocation_runs(db, page=3, page_size=10)
    assert first['total'] == last['total'] == 25
    assert [r['calculation_version'] for r in first['items']] == list(range(25,15,-1))
    assert [r['calculation_version'] for r in last['items']] == [5,4,3,2,1]
    assert FinOpsService.list_allocation_runs(db, billing_cycle='2026-12',page=1)['total'] == 0
    assert len(FinOpsService.list_allocation_runs(db)) == 25
