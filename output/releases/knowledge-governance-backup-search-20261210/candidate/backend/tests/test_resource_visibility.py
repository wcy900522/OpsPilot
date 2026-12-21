"""Unreported inventory is retained internally but never becomes management work."""
import pytest
from sqlalchemy import func, select

from app.core.exceptions import AppException
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import ResourceType
from app.services import account_service, dashboard_service, resource_service, sync_service
from app.services.application_service import ApplicationService
from app.services.cloud_resource_center_service import CloudResourceCenterService as Center
from app.services.monitoring_service import MonitoringService
from app.services.providers.base import NormalizedResource
from app.services.resource_catalog_service import list_scan_catalog, record_scan_catalog
from app.services.resource_visibility import resource_display_condition
from app.services.server_resource_filter import server_resource_condition
from tests.test_ops_resource_access import _grant, _user


@pytest.fixture
def resources(db):
    account = CloudAccount(name="visibility", cloud_type="aliyun", access_key="test", secret_key="test", status="active")
    db.add(account); db.flush()
    states = ["Running", "Available", "Stopped", "Unknown", "Normal", "Error", "Unreported", "uNrEpOrTeD", " Unreported ", None, "", "   "]
    items = []
    for i, state in enumerate(states):
        row = CloudResource(account_id=account.id, cloud_type="aliyun", resource_type="ECS", instance_id=f"visible-{i}", status=state,
                            region="shown" if i < 6 else "hidden", tags={"shown" if i < 6 else "hidden": "test"})
        db.add(row); items.append(row)
    db.commit()
    return account, items


def test_display_scope_excludes_absent_status_and_retains_diagnostic_states(db, resources):
    account, rows = resources
    visible = db.scalars(select(CloudResource.id).where(resource_display_condition())).all()
    assert set(visible) == {row.id for row in rows[:6]}
    assert db.scalar(select(func.count(CloudResource.id))) == 12
    p1 = Center.list_resources(db, page=1, page_size=3)
    p2 = Center.list_resources(db, page=2, page_size=3)
    assert p1.total == p2.total == 6
    assert {item.id for item in p1.items + p2.items} == set(visible)
    assert resource_service.list_resources(db, page_size=2).total == 6
    for status in ("Unreported", "uNrEpOrTeD", " Unreported "):
        assert Center.list_resources(db, page=1, page_size=20, status=status).total == 0
    assert Center.list_resources(db, page=1, page_size=20, operational_only=True).total == 2
    assert Center.list_resources(db, page=1, page_size=20, resource_ids={rows[-1].id}).total == 0
    assert Center.list_resources(db, page=1, page_size=20, resource_ids=set()).total == 0


def test_display_totals_tags_topology_and_host_picker_agree(db, resources):
    account, rows = resources
    assert Center.overview(db)["total_resources"] == 6
    assert dashboard_service.get_summary(db).total_resources == 6
    assert sum(x.value for x in dashboard_service.get_cloud_distribution(db)) == 6
    assert sum(x.value for x in dashboard_service.get_type_stats(db)) == 6
    assert {x.region for x in dashboard_service.get_region_stats(db)} == {"aliyun:shown"}
    assert dashboard_service.get_governance(db).total == 6
    assert account_service._resource_counts(db) == {account.id: 6}
    assert {x["key"] for x in Center.tags(db)} == {"shown"}
    assert {x["id"] for x in Center.topology(db)["nodes"]} == {f"res:{row.id}" for row in rows[:6]}
    assert set(db.scalars(select(CloudResource.id).where(server_resource_condition()))) == {row.id for row in rows[:6]}
    assert MonitoringService.host_objects(db, page=1, page_size=1).total == 6
    assert ApplicationService.list_resource_candidates(db, target_type="cloud_resource", page_size=1).total == 6


def test_existing_and_future_synced_resources_obey_rule_without_cleanup(db):
    account = CloudAccount(name="future", cloud_type="aliyun", access_key="test", secret_key="test")
    db.add(account); db.flush()
    for instance in ("existing", "future"):
        sync_service._upsert(db, account, NormalizedResource(resource_type=ResourceType.DNS, instance_id=instance, status="Unreported"))
        db.flush()
        assert Center.list_resources(db, page=1, page_size=20).total == 0
        assert Center.overview(db)["total_resources"] == 0
    assert db.scalar(select(func.count(CloudResource.id))) == 2
    sync_service._upsert(db, account, NormalizedResource(resource_type=ResourceType.DNS, instance_id="future", status="Available"))
    db.flush()
    assert Center.list_resources(db, page=1, page_size=20).total == 1
    sync_service._upsert(db, account, NormalizedResource(resource_type=ResourceType.DNS, instance_id="future", status="Unreported"))
    db.flush()
    assert Center.list_resources(db, page=1, page_size=20).total == 0


def test_hidden_types_never_create_nonzero_catalog_entries(db, resources):
    account, rows = resources
    for row in rows[6:]: row.resource_type = "DNS"
    record_scan_catalog(db, account, [dict(native_type=kind, resource_type=kind, label=kind, service="test", source="product_api", status="observed", resource_count=6) for kind in ("DNS", "ECS")])
    db.flush()
    result = list_scan_catalog(db, only_with_resources=True, page=1, page_size=1)
    assert result["total"] == 1 and result["items"][0]["resource_type"] == "ECS"
    assert result["items"][0]["inventory_count"] == 6
    assert list_scan_catalog(db, {rows[-1].id}, only_with_resources=True, page=1)["total"] == 0


def test_hidden_resource_api_filters_detail_and_permissions(db, resources, api_client, auth_header):
    _, rows = resources
    admin = _user(db, role="admin")
    headers = auth_header(admin)
    for path in ("/api/resources", "/api/cloud-resource-center/resources"):
        response = api_client.get(path, headers=headers, params={"page_size": 1})
        assert response.status_code == 200, response.text
        assert response.json()["data"]["total"] == 6
        response = api_client.get(path, headers=headers, params={"status": "Unreported"})
        assert response.json()["data"]["items"] == []
        assert api_client.get(path+f"/{rows[-1].id}", headers=headers).status_code == 404
        assert api_client.get(path).status_code == 401
    data = api_client.get("/api/resources/filters", headers=headers).json()["data"]
    assert "Unreported" not in data["statuses"]
    assert {row["value"] for row in data["regions"]} == {"shown"}
    reader = _user(db, role="operator")
    _grant(db, subject_type="user", subject_id=reader.id, resource_id=rows[-1].id, permission="view")
    from app.services.rbac_service import RBACService
    scope = RBACService.accessible_resource_ids(db, reader, "view")
    assert Center.overview(db, resource_ids=scope)["total_resources"] == 0
    with pytest.raises(AppException):
        Center.get_resource(db, rows[-1].id)


def test_hidden_dns_zone_still_supports_registered_domain_details(db):
    from app.services.domain_dns_service import domain_dns_inventory
    from tests.test_domain_dns import _domain_and_zone
    domain, zone = _domain_and_zone(db)
    zone.status = "Unreported"; db.flush()
    assert domain_dns_inventory(db, [domain], None)[domain.id]["dns_record_count"] == 0
    visible = Center.list_resources(db, page=1, page_size=20)
    assert visible.total == 1 and visible.items[0].id == domain.id


def test_application_bindings_hide_unreported_resources_without_deleting_ownership(db, resources):
    from app.models.finops import ApplicationResourceBinding
    from app.schemas.application import ResourceBindingCreate
    _, rows = resources
    owner = _user(db, role="admin")
    app = ApplicationService.create_application(db=db, name="visibility-app", code="visibility-app", owner_id=owner.id)
    environment = ApplicationService.create_environment(db=db, application_id=app.id, name="production")
    for resource in (rows[0], rows[6]):
        ApplicationService.bind_resource(db, app_id=app.id, env_id=environment.id,
            payload=ResourceBindingCreate(target_type="cloud_resource", resource_id=resource.id), operator_id=owner.id)
    assert len(ApplicationService.list_resource_bindings(db, env_id=environment.id)) == 1
    assert len(ApplicationService.list_environment_resources(db, environment.id)) == 1
    assert ApplicationService._environment_resource_counts(db, [environment.id]) == {environment.id: 1}
    assert db.scalar(select(func.count(ApplicationResourceBinding.id))) == 2


def test_product_inventory_counts_ignore_unreported_and_future_resources(db, resources):
    from app.services import cloud_product_catalog as catalog
    from scripts.cloud_product_catalog import SNAPSHOTS, read_datasets
    account, rows = resources
    catalog.import_dataset(db, read_datasets(SNAPSHOTS, "aliyun")[0])
    for row in rows[6:]: row.resource_type = "OSS"
    db.flush()
    result = catalog.list_products(db, provider="aliyun", only_with_resources=True)
    assert result["total"] == 1 and result["items"][0]["product_code"] == "ecs"
    assert result["items"][0]["resource_count"] == 6
    sync_service._upsert(db, account, NormalizedResource(resource_type=ResourceType.RDS, instance_id="new-hidden", status="Unreported"))
    db.flush()
    result = catalog.list_products(db, provider="aliyun", only_with_resources=True)
    assert result["total"] == 1
    assert catalog.list_products(db, provider="aliyun", only_with_resources=True, resource_ids={rows[-1].id})["total"] == 0
