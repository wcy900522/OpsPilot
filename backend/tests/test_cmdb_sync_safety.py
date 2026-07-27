"""Regression coverage for CMDB sync safety and live reconciliation."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.api import accounts, dashboard, resources, sync_tasks
from app.database.base import Base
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
)
from app.models.environment import Environment
from app.models.enums import CloudType, ResourceType, SyncStatus, SyncTrigger
from app.models.finops import ApplicationResourceBinding
from app.models.operations import OpsHostCredential, OpsSession
from app.models.monitoring import MonitorAlert
from app.models.platform_health import PlatformHealthSnapshot
from app.models.sync_task import SyncTask
from app.models.user import User
from app.services import dashboard_service, resource_service, sync_service
from app.services.cloud_resource_center_service import CloudResourceCenterService
from app.services.providers.base import CloudProvider, ConnectionTestResult, NormalizedResource
from app.services.providers import provider_from_account
from app.services.region_directory_service import record_provider_regions


@pytest.fixture
def db(tmp_path):
    from sqlalchemy import create_engine

    engine = create_engine(f"sqlite:///{tmp_path / 'cmdb-safety.db'}")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    session = session_factory()
    yield session, session_factory
    session.close()
    engine.dispose()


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
    assert result.incomplete_types == {ResourceType.ECS.value}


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
    assert task.error_message is None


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


def test_resource_filters_include_cmdb_discovered_cloud_types(db):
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
    session.commit()

    result = resources.resource_filters(db=session, _=None)
    options = {item["value"]: item["label"] for item in result.data["cloud_types"]}

    assert options["baidu"] == "百度智能云"
    assert options["futurecloud"] == "futurecloud"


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


def test_interrupted_sync_task_is_requeued(db, monkeypatch):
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
    assert session.get(SyncTask, task.id).status == SyncStatus.QUEUED.value


def test_lifecycle_task_is_persisted_then_claimed(db, monkeypatch):
    session, session_factory = db
    account = add_account(session)
    resource = add_resource(session, account)
    user = User(username="operator", password_hash="hash", is_active=True)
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


def test_reconcile_updates_resource_and_records_history(db, monkeypatch):
    session, _ = db
    account = add_account(session)
    resource = add_resource(session, account)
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

    result = CloudResourceCenterService.reconcile_resource(session, resource.id, user_id=1)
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
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/regions/operations")] == [("cloud_resource", "view")]
    assert dashboard_guards[(frozenset({"GET"}), "/dashboard/cost")] == [("cloud_resource", "cost")]
