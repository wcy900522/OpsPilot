"""Regression coverage for monitoring and health query amplification."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import event

from app.models.application import Application
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource_center import CloudRegion, CloudResourceCost
from app.models.environment import Environment
from app.models.sync_task import SyncTask
from app.models.user import User
from app.services.cloud_resource_center_service import CloudResourceCenterService
from app.services.monitoring_service import MonitoringService
from app.services.platform_health_service import _cloud_sync_health
from app.services.providers.base import CostItem, CostResult


def test_application_object_environment_counts_are_batched(db):
    owner = User(username="monitoring-owner", password_hash="x", role="admin", is_active=True)
    db.add(owner)
    db.flush()
    applications = [
        Application(name=f"monitoring-app-{index}", code=f"monitoring-{index}", owner_id=owner.id)
        for index in range(3)
    ]
    db.add_all(applications)
    db.flush()
    db.add_all([
        Environment(application_id=applications[0].id, name="prod"),
        Environment(application_id=applications[0].id, name="staging"),
        Environment(application_id=applications[1].id, name="prod"),
    ])
    db.flush()

    statements = []
    engine = db.get_bind()

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        page = MonitoringService.application_objects(db, page=1, page_size=20)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    counts = {item["name"]: item["metadata"]["environment_count"] for item in page.items}
    assert counts == {"monitoring-app-0": 2, "monitoring-app-1": 1, "monitoring-app-2": 0}
    # COUNT applications + page + grouped environment counts, independent of
    # how many application rows appear in the page.
    assert len(statements) == 3


def test_cloud_sync_health_reads_latest_tasks_in_one_batch(db):
    accounts = [
        CloudAccount(name=f"health-account-{index}", cloud_type="aliyun", access_key="ak", secret_key="sk")
        for index in range(3)
    ]
    db.add_all(accounts)
    db.flush()
    now = datetime.now(timezone.utc)
    db.add_all([
        SyncTask(account_id=accounts[0].id, status="failed", start_time=now - timedelta(hours=2)),
        SyncTask(account_id=accounts[0].id, status="success", start_time=now - timedelta(hours=1), end_time=now - timedelta(hours=1)),
        SyncTask(account_id=accounts[1].id, status="success", start_time=now - timedelta(minutes=5), end_time=now - timedelta(minutes=5)),
    ])
    db.flush()

    statements = []
    engine = db.get_bind()

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        result = _cloud_sync_health(db, now)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    targets = {item["id"]: item for item in result["payload"]["targets"]}
    assert targets[accounts[0].id]["last_result"] == "success"
    assert targets[accounts[1].id]["status"] == "healthy"
    assert targets[accounts[2].id]["status"] == "unavailable"
    # Account list + all candidate tasks, independent of account count.
    assert len(statements) == 2


def test_cloud_cost_sync_prefetches_existing_products(db, monkeypatch):
    accounts = [
        CloudAccount(name=f"cost-account-{index}", cloud_type="aliyun", access_key="ak", secret_key="sk")
        for index in range(2)
    ]
    db.add_all(accounts)
    db.flush()
    from app.services import cloud_resource_center_service as module

    cycle = module.utcnow().strftime("%Y-%m")
    db.add(CloudResourceCost(
        account_id=accounts[0].id, cloud_type="aliyun", billing_cycle=cycle,
        product_name="existing-product", amount=1,
    ))
    db.flush()
    cost = CostResult(
        supported=True,
        total=30,
        items=[CostItem(name="existing-product", amount=10), CostItem(name="new-product", amount=18),
               CostItem(name="new-product", amount=2)],
    )
    monkeypatch.setattr(module, "provider_from_account", lambda _account: type("Provider", (), {"get_monthly_cost": lambda self: cost})())

    statements = []
    engine = db.get_bind()

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        result = CloudResourceCenterService.sync_costs(db)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert len(result["items"]) == 2
    rows = db.query(CloudResourceCost).filter(CloudResourceCost.billing_cycle == cycle).all()
    assert {(row.account_id, row.product_name, float(row.amount)) for row in rows} == {
        (accounts[0].id, "existing-product", 10.0),
        (accounts[0].id, "new-product", 20.0),
        (accounts[1].id, "existing-product", 10.0),
        (accounts[1].id, "new-product", 20.0),
    }
    # Account list + existing costs, rather than one SELECT for every product.
    # INSERT/UPDATE statement counts are dialect-dependent and not the N+1
    # regression this test guards.
    selects = [s for s in statements if s.lstrip().upper().startswith("SELECT") and "pg_advisory" not in s]
    assert len(selects) == 2

    # A failed read preserves the prior products. A complete empty result
    # retires them, and a later charge reuses the same unique product row.
    cost.supported = False
    cost.items = []
    cost.total = 0
    CloudResourceCenterService.sync_costs(db)
    assert all(not row.is_deleted for row in rows)
    cost.supported = True
    CloudResourceCenterService.sync_costs(db)
    assert all(row.is_deleted for row in rows)
    cost.items = [CostItem(name="new-product", amount=5)]
    cost.total = 5
    CloudResourceCenterService.sync_costs(db)
    active = db.query(CloudResourceCost).filter_by(is_deleted=False, billing_cycle=cycle).all()
    assert {(r.id, r.amount) for r in active} == {(r.id, 5) for r in rows if r.product_name == "new-product"}


def test_cloud_provider_list_uses_grouped_counts(db):
    accounts = [
        CloudAccount(name=f"provider-account-{index}", cloud_type="aliyun", access_key="ak", secret_key="sk")
        for index in range(3)
    ]
    db.add_all(accounts)
    db.add_all([
        CloudRegion(provider_type="aliyun", region_id=f"cn-test-{index}", enabled=True)
        for index in range(2)
    ])
    db.flush()

    statements = []
    engine = db.get_bind()

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        rows = CloudResourceCenterService.list_providers(db)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    aliyun = next(row for row in rows if row["provider_type"] == "aliyun")
    assert (aliyun["account_count"], aliyun["region_count"]) == (3, 2)
    # Registry + grouped account/resource/region counts; adding supported
    # providers cannot create more SELECTs.
    assert sum(statement.lstrip().upper().startswith("SELECT") for statement in statements) == 4
