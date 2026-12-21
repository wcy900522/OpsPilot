"""Regression coverage for CMDB sync safety and live reconciliation."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks
from sqlalchemy import event, func, select, text
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request
from starlette.responses import Response

from app.api import accounts, cloud_resource_center, dashboard, resources, sync_tasks
from app.core.exceptions import AppException
from app.models.application import Application
from app.models.application_resource import ApplicationResource
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import (
    CloudProviderRegistry,
    CloudRegion,
    CloudResourceCost,
    CloudResourceHistory,
    CloudResourceDriftFact,
    CloudResourceDriftObservation,
    CloudResourceImage,
    CloudResourceOperation,
    CloudResourceSnapshot,
    CloudResourceTask,
)
from app.models.environment import Environment
from app.models.enums import CloudType, ResourceType, SyncStatus, SyncTrigger
from app.models.finops import ApplicationResourceBinding
from app.models.operations import OpsHostCredential, OpsSession
from app.models.monitoring import MonitorAlert
from app.models.platform_health import PlatformHealthSnapshot
from app.models.sync_task import SyncTask
from app.models.user import User
from app.schemas.dashboard import SignalTrendsOut
from app.services import cloud_resource_center_service, dashboard_service, resource_service, sync_service
from app.services.cloud_resource_center_service import CloudResourceCenterService
from app.services.providers.base import CloudProvider, ConnectionTestResult, NormalizedResource
from app.services.providers import provider_from_account
from app.services.region_directory_service import record_provider_regions


@pytest.fixture
def db(db_connection):
    """Use the shared test database while preserving this module's pair API."""
    session_factory = sessionmaker(
        bind=db_connection,
        future=True,
        join_transaction_mode="create_savepoint",
    )
    session = session_factory()
    yield session, session_factory
    session.close()


def add_account(db, name="account-1") -> CloudAccount:
    account = CloudAccount(
        name=name,
        cloud_type="aliyun",
        access_key="ak",
        secret_key="sk",
        status="active",
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def add_resource(db, account: CloudAccount, **overrides) -> CloudResource:
    values = {
        "account_id": account.id,
        "cloud_type": account.cloud_type,
        "resource_type": ResourceType.ECS.value,
        "instance_id": "i-001",
        "instance_name": "old-name",
        "region": "cn-test",
        "status": "Running",
        "tags": {"env": "prod"},
        "inventory_state": "active",
    }
    values.update(overrides)
    resource = CloudResource(**values)
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


def test_manual_resource_refresh_records_safe_committed_task_metadata(db, monkeypatch):
    session, _ = db
    account = add_account(session)
    resource = add_resource(session, account)
    admin = User(username="resource-sync-admin", password_hash="hash", role="admin", is_active=True)
    session.add(admin)
    session.commit()
    request = Request({"type": "http", "method": "POST", "path": f"/api/resources/{resource.id}/refresh", "headers": []})
    monkeypatch.setattr(
        resources.sync_service,
        "start_sync",
        lambda *_args, **_kwargs: SimpleNamespace(id=99, status="pending"),
    )

    resources.refresh_resource(
        resource.id,
        background_tasks=BackgroundTasks(),
        db=session,
        user=admin,
        request=request,
    )

    changes = request.scope["state"]["audit_changes"]
    assert changes == [{
        "entity": "cloud_resource_refresh",
        "entity_id": resource.id,
        "before": None,
        "after": {
            "resource_id": resource.id,
            "account_id": account.id,
            "sync_task_id": 99,
            "sync_status": "pending",
            "trigger": "manual",
        },
    }]


def test_manual_account_sync_records_safe_committed_task_metadata(db, monkeypatch):
    session, _ = db
    account = add_account(session, "account-sync-audit")
    admin = User(username="account-sync-audit-admin", password_hash="hash", role="admin", is_active=True)
    session.add(admin)
    session.commit()
    request = Request({"type": "http", "method": "POST", "path": f"/api/accounts/{account.id}/sync", "headers": []})
    monkeypatch.setattr(
        accounts.sync_service,
        "start_sync",
        lambda *_args, **_kwargs: SimpleNamespace(id=101, status="pending"),
    )

    accounts.sync_account(
        account.id,
        background_tasks=BackgroundTasks(),
        request=request,
        db=session,
        user=admin,
    )

    assert request.scope["state"]["audit_changes"] == [{
        "entity": "cloud_account_sync",
        "entity_id": account.id,
        "before": None,
        "after": {
            "account_id": account.id,
            "sync_task_id": 101,
            "sync_status": "pending",
            "trigger": "manual",
        },
    }]


def test_cost_sync_audit_uses_counts_not_billing_values(db, monkeypatch):
    session, _ = db
    admin = User(username="cost-sync-audit-admin", password_hash="hash", role="admin", is_active=True)
    session.add(admin)
    session.commit()
    request = Request({"type": "http", "method": "POST", "path": "/api/cloud-resource-center/costs/sync", "headers": []})
    monkeypatch.setattr(
        cloud_resource_center.CloudResourceCenterService,
        "sync_costs",
        staticmethod(lambda *_args, **_kwargs: {
            "billing_cycle": "2026-09",
            "items": [
                {"account_id": 1, "supported": True, "total": 123.45, "currency": "CNY"},
                {"account_id": 2, "supported": False, "message": "provider diagnostic"},
            ],
        }),
    )

    cloud_resource_center.sync_costs(Response(), request=request, db=session, user=admin)

    assert request.scope["state"]["audit_changes"] == [{
        "entity": "cloud_cost_sync",
        "entity_id": "2026-09",
        "before": None,
        "after": {
            "billing_cycle": "2026-09",
            "account_count": 2,
            "supported_account_count": 1,
        },
    }]


def test_region_directory_refresh_audit_excludes_provider_results(db, monkeypatch):
    session, _ = db
    admin = User(username="region-refresh-audit-admin", password_hash="hash", role="admin", is_active=True)
    session.add(admin)
    session.commit()
    request = Request({"type": "http", "method": "POST", "path": "/api/cloud-resource-center/regions/refresh", "headers": []})
    monkeypatch.setattr(
        cloud_resource_center,
        "refresh_all_regions",
        lambda *_args, **_kwargs: {"aliyun": {"regions": ["cn-test"], "errors": ["provider diagnostic"]}},
    )

    cloud_resource_center.refresh_regions(request=request, db=session, user=admin)

    assert request.scope["state"]["audit_changes"] == [{
        "entity": "cloud_region_directory_refresh",
        "entity_id": "all",
        "before": None,
        "after": {"refresh_requested": True, "provider_count": 1},
    }]


class RegionalFailureProvider(CloudProvider):
    cloud_type = CloudType.ALIYUN

    @classmethod
    def default_regions(cls):
        return ["good", "bad"]

    def discover_regions(self):
        return ["good", "bad"]

    def test_connection(self):
        return ConnectionTestResult(success=True, message="ok")

    def get_ecs(self):
        def collect(region):
            if region == "bad":
                raise RuntimeError("regional outage")
            return [NormalizedResource(ResourceType.ECS, "i-good", region=region)]

        return self._scan_regions(self.regions, collect)

    def get_rds(self): return []
    def get_redis(self): return []
    def get_lb(self): return []
    def get_eip(self): return []
    def get_oss(self): return []
    def get_vpc(self): return []
    def get_security_group(self): return []
    def get_k8s(self): return []
    def get_dns(self): return []
    def get_domain(self): return []
    def get_native_inventory(self): return []


class SkippableRegionalFailureProvider(RegionalFailureProvider):
    def _is_skippable_region_error(self, region, exc):
        return region == "bad" and "capability unavailable" in str(exc)

    def get_ecs(self):
        def collect(region):
            if region == "bad":
                raise RuntimeError("capability unavailable")
            return [NormalizedResource(ResourceType.ECS, "i-good", region=region)]

        return self._scan_regions(self.regions, collect)


def test_regional_failure_is_reported_and_partial_data_is_retained():
    result = RegionalFailureProvider("ak", "sk").sync_resources()
    assert [item.instance_id for item in result.resources] == ["i-good"]
    assert "regional outage" in result.errors[ResourceType.ECS.value]


def test_skippable_regional_failure_is_incomplete_without_becoming_an_error():
    result = SkippableRegionalFailureProvider("ak", "sk").sync_resources()

    assert [item.instance_id for item in result.resources] == ["i-good"]
    assert result.errors == {}
    assert ResourceType.ECS.value in result.incomplete_types
    assert "bad: capability unavailable" in result.notices[ResourceType.ECS.value]


def test_region_discovery_failure_never_falls_back_to_a_static_subset():
    class BrokenDiscoveryProvider(RegionalFailureProvider):
        def discover_regions(self):
            raise PermissionError("403 region list denied")

    with pytest.raises(RuntimeError, match="全部资源区获取失败"):
        _ = BrokenDiscoveryProvider("ak", "sk").regions


def test_cloud_region_catalogues_are_isolated_by_provider(db):
    session, _ = db
    record_provider_regions(session, "baidu", ["sin", "fsh"])
    record_provider_regions(session, "jdcloud", ["sin", "cn-east-1"])
    session.commit()

    rows = session.execute(select(CloudRegion)).scalars().all()
    assert {(row.provider_type, row.region_id) for row in rows} == {
        ("baidu", "sin"), ("baidu", "fsh"),
        ("jdcloud", "sin"), ("jdcloud", "cn-east-1"),
    }


def test_account_provider_inherits_only_its_vendors_global_region_policy(db):
    session, _ = db
    account = add_account(session)
    account.cloud_type = "baidu"
    account.provider_config = {"region_catalogue_url": "account-catalogue"}
    session.add_all([
        CloudProviderRegistry(
            name="baidu",
            provider_type="baidu",
            config={
                "excluded_regions": ["fsh", "sin"],
                "region_catalogue_url": "global-catalogue",
            },
            enabled=True,
        ),
        CloudProviderRegistry(
            name="tencent",
            provider_type="tencent",
            config={"excluded_regions": ["ap-singapore"]},
            enabled=True,
        ),
    ])
    session.commit()

    provider = provider_from_account(account)

    assert provider.provider_config == {
        "excluded_regions": ["fsh", "sin"],
        "region_catalogue_url": "account-catalogue",
    }


def test_provider_health_check_prefetches_registry_rows_once_per_request(db, monkeypatch):
    session, _ = db
    first = add_account(session, "health-first")
    second = add_account(session, "health-second")
    third = add_account(session, "health-third")
    second.cloud_type = "tencent"
    third.cloud_type = "tencent"
    session.commit()

    class Provider:
        regions = ["cn-test"]

        @staticmethod
        def test_connection():
            return ConnectionTestResult(success=True, message="connected", latency_ms=1)

    monkeypatch.setattr(cloud_resource_center_service, "provider_from_account", lambda _account: Provider())
    monkeypatch.setattr(cloud_resource_center_service, "record_provider_regions", lambda *args: None)
    selects = []
    engine = session.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        result = CloudResourceCenterService.provider_health_check(session, user_id=None)
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert len(result["items"]) == 3
    assert session.query(CloudProviderRegistry).count() == 2
    # One account query and one prefetch, independent of account count.
    assert len(selects) == 2


def test_incomplete_resource_type_is_not_marked_missing(db, monkeypatch):
    session, _ = db
    account = add_account(session)
    resource = add_resource(session, account)
    task, _created = sync_service._create_task(
        session, account, SyncTrigger.MANUAL, status=SyncStatus.RUNNING
    )
    provider = SkippableRegionalFailureProvider("ak", "sk")
    monkeypatch.setattr(sync_service, "provider_from_account", lambda _account: provider)

    sync_service._execute(session, account, task)

    session.refresh(resource)
    session.refresh(task)
    assert resource.inventory_state == "active"
    assert task.status == SyncStatus.SUCCESS.value
    from app.utils.sync_messages import split_sync_messages
    assert split_sync_messages(task.error_message)[0] is None


def test_sync_retries_transient_collection_before_persisting_regions(db, monkeypatch):
    session, _ = db
    account = add_account(session, name="retry-sync-account")

    class TransientProvider(RegionalFailureProvider):
        def __init__(self):
            super().__init__("ak", "sk")
            self.calls = 0

        def sync_resources(self):
            self.calls += 1
            if self.calls < 3:
                raise TimeoutError("temporary cloud timeout")
            return super().sync_resources()

    provider = TransientProvider()
    task, _created = sync_service._create_task(
        session, account, SyncTrigger.MANUAL, status=SyncStatus.RUNNING
    )
    monkeypatch.setattr(sync_service, "provider_from_account", lambda _account: provider)
    monkeypatch.setattr(sync_service.time, "sleep", lambda _delay: None)

    completed = sync_service._execute(session, account, task)

    assert provider.calls == 3
    assert completed.status == SyncStatus.PARTIAL.value
    assert session.scalar(select(func.count(CloudRegion.id)).where(CloudRegion.provider_type == "aliyun")) == 2


def test_region_removed_from_live_catalogue_is_missing_even_when_type_is_incomplete(db):
    session, _ = db
    account = add_account(session)
    resource = add_resource(session, account, region="overseas-retired")
    record_provider_regions(session, account.cloud_type, ["overseas-retired"])
    record_provider_regions(
        session, account.cloud_type, ["good", "bad"], disable_missing=True
    )
    session.commit()

    removed = sync_service._prune_disabled_regions(session, account)
    session.commit()

    assert removed == 1
    session.refresh(resource)
    assert resource.inventory_state == "missing"
    assert resource.status == "Missing"


def test_confirmed_retired_regions_are_not_recorded_and_leave_active_inventory(db, monkeypatch):
    from app.services.providers import build_provider

    session, _ = db
    account = add_account(session)
    retired = add_resource(session, account, resource_type="VPC", instance_id="retired", region="cn-fuzhou")
    live = add_resource(session, account, resource_type="VPC", instance_id="live", region="cn-hangzhou")
    session.add(CloudRegion(provider_type="aliyun", region_id="cn-nanjing", region_name="南京", enabled=True))
    session.commit()
    provider = build_provider("aliyun", "ak", "sk")
    monkeypatch.setattr(provider, "discover_regions", lambda: ["cn-nanjing", "cn-fuzhou", "cn-hangzhou"])

    def collect():
        provider._region_scan_failures.append(("cn-hangzhou", "403 AccessDenied"))
        return [NormalizedResource(resource_type=ResourceType.VPC, instance_id="late-record", region="cn-nanjing")]

    monkeypatch.setattr(provider, "collectors", lambda: {ResourceType.VPC: collect})
    monkeypatch.setattr(sync_service, "provider_from_account", lambda _: provider)
    task = sync_service.run_sync(session, account, SyncTrigger.MANUAL)

    assert provider.regions == ["cn-hangzhou"]
    assert retired.inventory_state == "missing"
    assert live.inventory_state == "active"
    assert session.scalar(select(CloudResource.id).where(CloudResource.instance_id == "late-record")) is None
    assert session.scalar(select(CloudRegion.enabled).where(CloudRegion.region_id == "cn-nanjing")) is False
    assert session.scalar(select(CloudRegion.is_deleted).where(CloudRegion.region_id == "cn-nanjing")) is True
    assert session.scalar(select(CloudRegion.id).where(CloudRegion.region_id == "cn-fuzhou")) is None
    assert "cn-nanjing" not in task.error_message and "cn-fuzhou" not in task.error_message


def test_soft_missing_preserves_cmdb_and_operations_relations(db):
    session, _ = db
    account = add_account(session)
    resource = add_resource(session, account)
    user = User(username="owner", password_hash="hash", is_active=True)
    session.add(user)
    session.flush()
    app = Application(name="app", code="APP", owner_id=user.id)
    session.add(app)
    session.flush()
    env = Environment(application_id=app.id, name="prod")
    session.add(env)
    session.flush()
    binding = ApplicationResource(environment_id=env.id, resource_id=resource.id)
    credential = OpsHostCredential(resource_id=resource.id, username="root")
    session.add_all([binding, credential])
    session.flush()
    ops_session = OpsSession(
        session_id="session-1",
        user_id=user.id,
        resource_id=resource.id,
        credential_id=credential.id,
    )
    session.add(ops_session)
    session.commit()

    removed = sync_service._prune_stale(session, account, defaultdict(set), set())
    session.commit()

    assert removed == 1
    session.refresh(resource)
    assert resource.inventory_state == "missing"
    assert resource.status == "Missing"
    assert session.get(ApplicationResource, binding.id) is not None
    assert session.get(OpsHostCredential, credential.id) is not None
    assert session.get(OpsSession, ops_session.id) is not None
    assert resource_service.list_resources(session).total == 0
    history = session.scalar(
        select(CloudResourceHistory).where(
            CloudResourceHistory.resource_id == resource.id,
            CloudResourceHistory.event_type == "sync.missing",
        )
    )
    assert history is not None


def test_reappearing_resource_is_reactivated(db):
    session, _ = db
    account = add_account(session)
    resource = add_resource(
        session,
        account,
        inventory_state="missing",
        status="Missing",
        missing_since=datetime.now(timezone.utc),
    )
    live = NormalizedResource(
        ResourceType.ECS,
        resource.instance_id,
        instance_name="new-name",
        region=resource.region,
        status="Running",
    )

    sync_service._upsert(session, account, live)
    session.commit()
    session.refresh(resource)

    assert resource.inventory_state == "active"
    assert resource.missing_since is None
    assert resource.instance_name == "new-name"
    assert session.scalar(
        select(func.count(CloudResourceHistory.id)).where(
            CloudResourceHistory.resource_id == resource.id,
            CloudResourceHistory.event_type == "sync.reactivated",
        )
    ) == 1


def test_region_operations_uses_active_inventory_and_reports_health(db):
    session, _ = db
    first = add_account(session, "first")
    second = add_account(session, "second")
    now = datetime.now(timezone.utc)

    add_resource(
        session,
        first,
        instance_id="i-region-running",
        region="cn-test-a",
        status="Running",
        sync_time=now,
    )
    add_resource(
        session,
        second,
        instance_id="i-region-unknown",
        region="cn-test-a",
        status="Unknown",
        sync_time=now - timedelta(hours=30),
    )
    add_resource(
        session,
        first,
        instance_id="i-region-stopped",
        region="cn-test-b",
        status="Stopped",
        sync_time=now,
    )
    add_resource(
        session,
        first,
        instance_id="i-region-missing",
        region="cn-test-a",
        status="Missing",
        inventory_state="missing",
        sync_time=now - timedelta(hours=30),
    )

    rows = dashboard_service.get_region_operations(session, stale_hours=24)
    by_region = {row.region: row for row in rows}

    assert set(by_region) == {"aliyun:cn-test-a", "aliyun:cn-test-b"}
    assert by_region["aliyun:cn-test-a"].resource_count == 2
    assert by_region["aliyun:cn-test-a"].account_count == 2
    assert by_region["aliyun:cn-test-a"].running_count == 1
    assert by_region["aliyun:cn-test-a"].abnormal_count == 1
    assert by_region["aliyun:cn-test-a"].stale_count == 1
    assert by_region["aliyun:cn-test-b"].resource_count == 1
    assert by_region["aliyun:cn-test-b"].abnormal_count == 0


def test_cloud_center_overview_uses_the_same_unified_inventory_as_cmdb(db):
    session, _ = db
    account = add_account(session)
    add_resource(session, account, instance_id="i-active")
    add_resource(
        session,
        account,
        instance_id="snap-1",
        resource_type=ResourceType.SNAPSHOT.value,
    )
    add_resource(
        session,
        account,
        instance_id="img-1",
        resource_type=ResourceType.IMAGE.value,
    )
    add_resource(
        session,
        account,
        instance_id="i-missing",
        inventory_state="missing",
        status="Missing",
    )
    # These tables can hold management metadata for the same cloud objects.
    # They must not alter unified inventory metrics.
    session.add_all([
        CloudResourceSnapshot(account_id=account.id, snapshot_id="snap-1"),
        CloudResourceImage(
            account_id=account.id,
            cloud_type=account.cloud_type,
            image_id="img-1",
        ),
        CloudResourceCost(
            account_id=account.id,
            cloud_type=account.cloud_type,
            billing_cycle=datetime.now(timezone.utc).strftime("%Y-%m"),
            product_name="current-month",
            amount=100.0,
        ),
        CloudResourceCost(
            account_id=account.id,
            cloud_type=account.cloud_type,
            billing_cycle="2000-01",
            product_name="historical-month",
            amount=500.0,
        ),
    ])
    session.commit()

    overview = CloudResourceCenterService.overview(session)
    cmdb_page = resource_service.list_resources(session, page=1, page_size=20)
    center_page = CloudResourceCenterService.list_resources(session, page=1, page_size=20)

    assert overview["total_resources"] == cmdb_page.total == center_page.total == 3
    assert overview["snapshots"] == 1
    assert overview["images"] == 1
    assert "monthly_cost" not in overview


def test_operations_cockpit_counts_only_active_critical_alerts(db):
    session, _ = db
    account = add_account(session)
    session.add_all([
        MonitorAlert(fingerprint="active-critical", name="API unavailable", severity="critical", status="firing"),
        MonitorAlert(fingerprint="closed-critical", name="Recovered", severity="critical", status="closed"),
        SyncTask(account_id=account.id, trigger_type="manual", status="failed", error_message="denied"),
    ])
    session.commit()

    result = dashboard_service.get_operations_summary(session)

    assert result["alerts"] == {"active": 1, "critical": 1}
    assert result["cloud_sync"]["failed"] == 1
    assert "total_resources" not in result


def test_dashboard_governance_uses_canonical_application_ownership(db):
    session, _ = db
    account = add_account(session)
    first = add_resource(session, account, instance_id="i-owned-1")
    second = add_resource(session, account, instance_id="i-owned-2")
    user = User(username="canonical-owner", password_hash="hash", is_active=True)
    session.add(user)
    session.flush()
    app = Application(name="canonical-app", code="CANONICAL", owner_id=user.id)
    session.add(app)
    session.flush()
    env = Environment(application_id=app.id, name="prod")
    session.add(env)
    session.flush()
    session.add_all([
        ApplicationResourceBinding(
            application_id=app.id,
            environment_id=env.id,
            cloud_resource_id=first.id,
            confidence="confirmed",
        ),
        ApplicationResourceBinding(
            application_id=app.id,
            environment_id=env.id,
            cloud_resource_id=second.id,
            confidence="confirmed",
        ),
    ])
    session.commit()

    result = dashboard_service.get_governance(session)
    metrics = {item.key: item.value for item in result.items}

    assert metrics["unbound_application"] == 0


def test_service_health_reads_ttl_snapshots_and_marks_expired_rows_stale(db):
    session, _ = db
    now = datetime.now(timezone.utc)
    session.add_all([
        PlatformHealthSnapshot(
            service_key="kubernetes",
            service_name="Kubernetes 接入",
            status="healthy",
            source="kubernetes_api/version",
            detail="主动探测 1/1 个目标正常",
            observed_at=now,
            expires_at=now + timedelta(minutes=2),
            latency_ms=18,
            payload={"configured": 1, "healthy": 1},
        ),
        PlatformHealthSnapshot(
            service_key="monitoring",
            service_name="监控数据源",
            status="healthy",
            source="monitoring_runtime_api",
            detail="主动探测 1/1 个目标正常",
            observed_at=now - timedelta(minutes=5),
            expires_at=now - timedelta(minutes=2),
            latency_ms=25,
            payload={"configured": 1, "healthy": 1},
        ),
    ])
    session.commit()

    result = dashboard_service.get_service_health(session)
    rows = {item["key"]: item for item in result["items"]}

    assert result["source"] == "active_ttl_snapshot"
    assert rows["kubernetes"]["status"] == "healthy"
    assert rows["kubernetes"]["freshness"] == "fresh"
    assert rows["monitoring"]["status"] == "degraded"
    assert rows["monitoring"]["freshness"] == "stale"
    assert rows["delivery"]["status"] == "unknown"
    operations = dashboard_service.get_operations_summary(session)
    assert operations["kubernetes"]["status"] == "healthy"
    assert operations["kubernetes"]["unhealthy"] == 0
    assert operations["monitoring"]["status"] == "degraded"
    assert operations["monitoring"]["healthy"] == 0


def test_dashboard_signal_trends_bucket_real_operational_events(db):
    session, _ = db
    account = add_account(session)
    now = datetime.now(timezone.utc)
    user = User(username="trend-admin", password_hash="hash", role="admin", is_active=True)
    session.add_all([
        user,
        MonitorAlert(
            fingerprint="trend-critical",
            name="Trend alert",
            severity="critical",
            status="firing",
            starts_at=now - timedelta(minutes=20),
        ),
        SyncTask(
            account_id=account.id,
            trigger_type="manual",
            status="failed",
            start_time=now - timedelta(minutes=10),
            error_message="denied",
        ),
    ])
    session.commit()

    result = dashboard_service.get_signal_trends(
        session, user=user, hours=6, bucket_minutes=60,
    )
    validated = SignalTrendsOut.model_validate(result)
    totals = {
        item.key: sum(point.value for point in item.points)
        for item in validated.series
    }

    assert validated.window_hours == 6
    assert len(validated.series[0].points) == 6
    assert totals["critical_alerts"] == 1
    assert totals["failed_syncs"] == 1


def test_dashboard_governance_summary_reuses_finops_canonical_service(db, monkeypatch):
    session, _ = db
    user = User(username="governance-admin", password_hash="hash", role="admin", is_active=True)
    session.add(user)
    session.commit()

    monkeypatch.setattr(
        dashboard_service.FinOpsService,
        "executive_summary",
        staticmethod(lambda *_args, **_kwargs: {
            "billing_cycle": "2024-02",
            "budget_warning_count": 2,
            "cost_anomalies": [{"type": "month_over_month"}],
            "recommendations": {"open": 3, "approved": 1, "verified": 4},
        }),
    )

    result = dashboard_service.get_governance_summary(session, user=user)

    assert result["available"] is True
    assert result["source"] == "finops_canonical_fact"
    assert result["billing_cycle"] == "2024-02"
    assert result["budget_warning_count"] == 2
    assert result["cost_anomaly_count"] == 1
    assert result["optimization_count"] == 4


def test_resource_filters_do_not_disclose_account_only_cloud_types(db):
    session, _ = db
    session.add(
        CloudAccount(
            name="future-provider-account",
            cloud_type="futurecloud",
            access_key="ak",
            secret_key="sk",
            status="active",
        )
    )
    admin = User(username="resource-filter-admin", password_hash="hash", role="admin", is_active=True)
    session.add(admin)
    session.commit()

    result = resources.resource_filters(db=session, user=admin)
    options = {item["value"]: item["label"] for item in result.data["cloud_types"]}

    assert options["baidu"] == "百度智能云"
    assert "futurecloud" not in options


def test_case_insensitive_resource_filters_have_expression_indexes(db, is_postgres):
    if is_postgres:
        pytest.skip("SQLite query-plan assertion; PostgreSQL index plans are validated separately")
    session, _ = db
    account = add_account(session)
    add_resource(session, account, instance_id="i-filter-index")
    indexes = {
        row[1]
        for row in session.execute(text("PRAGMA index_list('cloud_resources')")).all()
    }
    assert {"ix_resource_cloud_type_lower", "ix_resource_type_upper"} <= indexes

    plan = session.execute(
        text("EXPLAIN QUERY PLAN SELECT id FROM cloud_resources "
             "WHERE lower(cloud_type) = 'aliyun' AND upper(resource_type) = 'ECS'")
    ).all()
    assert any(
        "ix_resource_cloud_type_lower" in str(row[-1]) or "ix_resource_type_upper" in str(row[-1])
        for row in plan
    )


def test_sync_task_lock_is_per_account(db):
    session, _ = db
    first = add_account(session, "first")
    second = add_account(session, "second")

    task_1, created_1 = sync_service._create_task(
        session, first, SyncTrigger.MANUAL, status=SyncStatus.QUEUED
    )
    duplicate, created_duplicate = sync_service._create_task(
        session, first, SyncTrigger.AUTO, status=SyncStatus.RUNNING
    )
    task_2, created_2 = sync_service._create_task(
        session, second, SyncTrigger.MANUAL, status=SyncStatus.QUEUED
    )

    assert created_1 is True
    assert created_duplicate is False
    assert duplicate.id == task_1.id
    assert created_2 is True
    assert task_2.account_id == second.id


def test_interrupted_sync_task_requires_reconciliation(db, monkeypatch):
    session, session_factory = db
    account = add_account(session)
    task = SyncTask(
        account_id=account.id,
        trigger_type=SyncTrigger.MANUAL.value,
        status=SyncStatus.RUNNING.value,
        start_time=datetime.now(timezone.utc) - timedelta(hours=2),
    )
    session.add(task)
    session.commit()
    monkeypatch.setattr(sync_service, "SessionLocal", session_factory)

    assert sync_service.recover_interrupted_tasks(max_age_minutes=60) == 1
    session.expire_all()
    recovered = session.get(SyncTask, task.id)
    assert recovered.status == SyncStatus.FAILED.value
    assert recovered.end_time is not None
    assert "手动重新同步" in recovered.error_message
    assert sync_service.process_queued_tasks() == 0


def test_recovered_sync_cannot_apply_collected_inventory(db, monkeypatch):
    session, _ = db
    account = add_account(session, "stale-sync")
    task, _ = sync_service._create_task(
        session, account, SyncTrigger.MANUAL, status=SyncStatus.RUNNING
    )
    monkeypatch.setattr(
        sync_service, "provider_from_account",
        lambda _account: SimpleNamespace(region_discovery_is_authoritative=True),
    )

    def collect(_provider):
        # Recovery wins while the old worker is still querying the provider.
        session.execute(
            text("UPDATE sync_tasks SET status = 'failed' WHERE id = :id"),
            {"id": task.id},
        )
        session.commit()
        return ["cn-stale"], SimpleNamespace(
            resources=[], errors={}, incomplete_types=set(),
        )

    monkeypatch.setattr(sync_service, "_collect_provider_snapshot", collect)
    sync_service._execute(session, account, task)

    session.expire_all()
    assert session.get(SyncTask, task.id).status == SyncStatus.FAILED.value
    assert session.scalar(select(func.count(CloudRegion.id)).where(
        CloudRegion.provider_type == account.cloud_type,
    )) == 0


def test_sync_inventory_rolls_back_if_apply_fails(db, monkeypatch):
    session, _ = db
    account = add_account(session, "atomic-sync")
    task, _ = sync_service._create_task(
        session, account, SyncTrigger.MANUAL, status=SyncStatus.RUNNING
    )
    monkeypatch.setattr(
        sync_service, "provider_from_account",
        lambda _account: SimpleNamespace(region_discovery_is_authoritative=True),
    )
    monkeypatch.setattr(
        sync_service, "_collect_provider_snapshot",
        lambda _provider: (["cn-uncommitted"], SimpleNamespace(
            resources=[], errors={}, incomplete_types=set(),
        )),
    )
    monkeypatch.setattr(
        sync_service, "_bulk_upsert",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("apply failed")),
    )

    sync_service._execute(session, account, task)

    session.expire_all()
    assert session.get(SyncTask, task.id).status == SyncStatus.FAILED.value
    assert session.scalar(select(func.count(CloudRegion.id)).where(
        CloudRegion.provider_type == account.cloud_type,
    )) == 0


def test_lifecycle_task_is_persisted_then_claimed(db, monkeypatch):
    session, session_factory = db
    account = add_account(session)
    resource = add_resource(session, account)
    user = User(username="operator", password_hash="hash", role="admin", is_active=True)
    session.add(user)
    session.commit()
    monkeypatch.setattr(
        CloudResourceCenterService,
        "_execute_provider_action",
        staticmethod(lambda db, resource, action, payload: {
            "success": True,
            "supported": True,
            "request_id": "request-1",
        }),
    )
    monkeypatch.setattr(
        "app.services.cloud_resource_center_service.SessionLocal", session_factory
    )

    task = CloudResourceCenterService.create_lifecycle_task(
        session,
        resource_id=resource.id,
        action="restart",
        user_id=user.id,
    )
    assert task.status == "queued"
    assert session.scalar(select(func.count(CloudResourceOperation.id))) == 0

    assert CloudResourceCenterService.process_queued_tasks() == 1
    session.expire_all()
    assert session.get(type(task), task.id).status == "success"
    assert session.scalar(select(func.count(CloudResourceOperation.id))) == 1


def test_lifecycle_worker_rechecks_actor_before_provider_call(db, monkeypatch):
    session, session_factory = db
    account = add_account(session)
    resource = add_resource(session, account)
    actor = User(username="revoked-lifecycle-actor", password_hash="hash", role="admin", is_active=True)
    session.add(actor)
    session.commit()
    task = CloudResourceCenterService.create_lifecycle_task(
        session, resource_id=resource.id, action="restart", user_id=actor.id,
    )
    actor.is_active = False
    session.commit()
    calls = []
    monkeypatch.setattr(
        CloudResourceCenterService, "_execute_provider_action",
        staticmethod(lambda *_: calls.append(1)),
    )
    monkeypatch.setattr("app.services.cloud_resource_center_service.SessionLocal", session_factory)

    assert CloudResourceCenterService.process_queued_tasks() == 1
    session.expire_all()
    assert session.get(type(task), task.id).status == "failed"
    assert calls == []


def test_lifecycle_interruption_never_auto_replays_provider_action(db, monkeypatch):
    session, session_factory = db
    account = add_account(session)
    resource = add_resource(session, account)
    actor = User(username="interrupted-lifecycle-actor", password_hash="hash", role="admin", is_active=True)
    session.add(actor)
    session.commit()
    task = CloudResourceCenterService.create_lifecycle_task(
        session, resource_id=resource.id, action="restart", user_id=actor.id,
    )
    with pytest.raises(AppException) as queued_error:
        CloudResourceCenterService.retry_task(session, task.id, actor.id)
    assert queued_error.value.status_code == 409

    task.status = "running"
    task.started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
    session.commit()
    monkeypatch.setattr("app.services.cloud_resource_center_service.SessionLocal", session_factory)
    assert CloudResourceCenterService.recover_interrupted_tasks(max_age_minutes=60) == 1
    session.refresh(task)
    assert task.status == "failed"
    assert "人工核对" in task.error_message
    assert CloudResourceCenterService.process_queued_tasks() == 0

    retried = CloudResourceCenterService.retry_task(session, task.id, actor.id)
    assert isinstance(retried, CloudResourceTask)
    assert (retried.status, retried.retry_count) == ("queued", 1)
    with pytest.raises(AppException) as repeated_error:
        CloudResourceCenterService.retry_task(session, task.id, actor.id)
    assert repeated_error.value.status_code == 409


class LiveProvider:
    def __init__(self, live_rows):
        self.live_rows = live_rows
        self._region_scan_failures = []

    def collectors(self):
        return {ResourceType.ECS: lambda: self.live_rows}


def test_drift_check_reads_live_provider_state(db, monkeypatch):
    session, _ = db
    account = add_account(session)
    resource = add_resource(session, account, raw_data={"Name": "old-name"})
    live = NormalizedResource(
        ResourceType.ECS,
        resource.instance_id,
        instance_name="upstream-name",
        region=resource.region,
        status=resource.status,
        tags=resource.tags,
    )
    monkeypatch.setattr(
        "app.services.cloud_resource_center_service.provider_from_account",
        lambda account, regions=None: LiveProvider([live]),
    )

    result = CloudResourceCenterService.drift_check(
        session, page=1, page_size=20, resource_id=resource.id
    )

    assert result.drifted == 1
    assert result.matched == 0
    assert result.items[0].details["instance_name"]["expected"] == "upstream-name"
    fact = session.scalar(select(CloudResourceDriftFact).where(
        CloudResourceDriftFact.resource_id == resource.id
    ))
    assert fact is not None
    assert fact.status == "drifted"
    assert fact.expected_hash != fact.actual_hash
    assert session.scalar(select(func.count(CloudResourceDriftObservation.id))) == 1
    overview = CloudResourceCenterService.overview(session)
    assert overview["drifted_resources"] == 1
    assert overview["drift_fact_count"] == 1


def test_drift_check_preloads_accounts_and_existing_facts(db, monkeypatch):
    session, _ = db
    resources = []
    for index in range(3):
        account = add_account(session, name=f"drift-account-{index}")
        resources.append(add_resource(session, account, instance_id=f"i-drift-{index}"))
    monkeypatch.setattr(
        "app.services.cloud_resource_center_service.provider_from_account",
        lambda account, regions=None: LiveProvider([]),
    )
    selects = []
    engine = session.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        result = CloudResourceCenterService.drift_check(session, page=1, page_size=20)
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert result.scanned == 3
    assert result.unavailable == 0
    assert result.drifted == 3
    # Resource page, all existing facts, and all accounts: independent of the
    # number of resource/account groups scanned.
    assert len(selects) == 3


def test_reconcile_updates_resource_and_records_history(db, monkeypatch):
    session, _ = db
    account = add_account(session)
    resource = add_resource(session, account)
    operator = User(username="reconcile-operator", password_hash="hash", is_active=True)
    session.add(operator)
    session.commit()
    live = NormalizedResource(
        ResourceType.ECS,
        resource.instance_id,
        instance_name="reconciled-name",
        region=resource.region,
        status="Stopped",
        private_ip="10.0.0.8",
        tags={"env": "test"},
        raw_data={"live": True},
    )
    monkeypatch.setattr(
        "app.services.cloud_resource_center_service.provider_from_account",
        lambda account, regions=None: LiveProvider([live]),
    )

    result = CloudResourceCenterService.reconcile_resource(session, resource.id, user_id=operator.id)
    session.refresh(resource)

    assert result.status == "drifted"
    assert resource.instance_name == "reconciled-name"
    assert resource.status == "Stopped"
    assert resource.private_ip == "10.0.0.8"
    assert session.scalar(
        select(func.count(CloudResourceHistory.id)).where(
            CloudResourceHistory.resource_id == resource.id,
            CloudResourceHistory.event_type == "reconcile",
        )
    ) == 1
    fact = session.scalar(select(CloudResourceDriftFact).where(
        CloudResourceDriftFact.resource_id == resource.id
    ))
    assert fact.status == "matched"
    assert fact.source == "manual_reconcile_post_apply"
    assert session.scalar(select(func.count(CloudResourceDriftObservation.id))) == 2


def permission_guards(router):
    result = {}
    for route in router.routes:
        guards = []
        for dependency in route.dependant.dependencies:
            if getattr(dependency.call, "__name__", "") != "_guard":
                continue
            values = [cell.cell_contents for cell in (dependency.call.__closure__ or [])]
            rbac = getattr(dependency.call, "rbac", None)
            if rbac is not None:
                guards.append((rbac["resource"], rbac["action"]))
            else:
                guards.append(tuple(reversed(values)))
        result[(frozenset(route.methods or []), route.path)] = guards
    return result


def test_legacy_cmdb_routes_enforce_rbac():
    account_guards = permission_guards(accounts.router)
    resource_guards = permission_guards(resources.router)
    sync_guards = permission_guards(sync_tasks.router)
    dashboard_guards = permission_guards(dashboard.router)

    assert account_guards[(frozenset({"GET"}), "/accounts")] == [("cloud_resource", "view")]
    assert account_guards[(frozenset({"POST"}), "/accounts")] == [("cloud_provider", "manage")]
    assert account_guards[(frozenset({"POST"}), "/accounts/{account_id}/sync")] == [("resource", "sync")]
    assert resource_guards[(frozenset({"GET"}), "/resources")] == [("cloud_resource", "view")]
    assert resource_guards[(frozenset({"POST"}), "/resources/{resource_id}/refresh")] == [("resource", "sync")]
    assert sync_guards[(frozenset({"GET"}), "/sync-tasks")] == [("cloud_resource", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/summary")] == [("cloud_resource", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/operations-summary")] == [("dashboard", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/activity-feed")] == [("dashboard", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/service-health")] == [("dashboard", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/governance-summary")] == [("dashboard", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/signal-trends")] == [("dashboard", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/regions/operations")] == [("cloud_resource", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/cost")] == [("cloud_resource", "cost")]
