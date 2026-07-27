"""Focused tests for cost governance facts, scopes and workflow invariants."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 - register every relationship before create_all
from app.database.base import Base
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
    FinOpsRecommendation,
)
from app.models.cloud_resource_center import CloudResourceMonitor
from app.models.environment import Environment
from app.models.monitoring import MonitorAnnotation, MonitorDatasource, MonitorNotification, MonitorTarget
from app.models.user import User
from app.schemas.finops import BusinessMetricUpsert, CostAllocationRuleCreate
from app.services import finops_service as module
from app.services.finops_service import FinOpsService
from app.services.providers.base import CostLineItem, CostLineItemsResult
from app.models.cloud_resource_center import CloudResourceCost


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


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
    assert matrix["items"][0]["day"] == {"amount": 10.0, "available": True}
    assert matrix["items"][0]["month"]["amount"] == 30
    assert matrix["items"][0]["completeness"] == 50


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
