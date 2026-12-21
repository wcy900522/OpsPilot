from importlib.util import module_from_spec, spec_from_file_location

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.models.cloud_account import CloudAccount
from app.models.cloud_product_catalog import CloudCatalogRelease
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.schemas.cloud_product_catalog import CatalogDataset
from app.services import cloud_product_catalog as catalog
from scripts.cloud_product_catalog import SNAPSHOTS, read_datasets

BASE = "/api/cloud-resource-center/product-catalog"


def test_incremental_migration_and_catalog_without_account_inventory_tables():
    engine = create_engine("sqlite://")
    path = SNAPSHOTS.parents[1] / "alembic" / "versions" / "0011_cloud_product_catalog.py"
    spec = spec_from_file_location("catalog_migration", path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    with engine.begin() as conn:
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            migration.upgrade()
        assert len(inspect(conn).get_table_names()) == 4
        with Session(conn) as db:
            datasets = read_datasets(SNAPSHOTS, None)
            for dataset in datasets:
                catalog.import_dataset(db, dataset)
            db.flush()
            result = catalog.list_products(db)
            assert result["total"] == sum(len(d.products) for d in datasets)
            assert len(result["versions"]) == 7
            assert result["summary"]["supported_products"] > 50
            assert all(row["resource_count"] is None for row in result["items"])
            page = catalog.list_products(db, provider="aliyun", category="compute", page=1, page_size=1)
            next_page = catalog.list_products(db, provider="aliyun", category="compute", page=2, page_size=1)
            assert page["total"] == next_page["total"] > 1
            assert page["items"][0]["product_code"] != next_page["items"][0]["product_code"]
            assert page["items"][0]["category"] == next_page["items"][0]["category"] == "compute"
            assert catalog.list_products(db, provider="ucloud", keyword="UHost")["total"] >= 1
            assert catalog.list_products(db, provider="aliyun", keyword="%")["total"] == 0
            assert catalog.product_detail(db, "aliyun", "ecs")["resource_types"]
        with Operations.context(context):
            migration.downgrade()
        assert not inspect(conn).get_table_names()


def test_duplicate_detection_version_diff_and_explicit_rollback(db):
    first = read_datasets(SNAPSHOTS, "aliyun")[0]
    original = first.model_dump()
    original["products"].append(original["products"][0])
    with pytest.raises(ValidationError, match="duplicate product code"):
        CatalogDataset.model_validate(original)

    created = catalog.import_dataset(db, first)
    db.flush()
    assert created["changed"] and len(created["added"]) == len(first.products)
    assert not catalog.import_dataset(db, first)["changed"]
    assert len(list(db.scalars(select(CloudCatalogRelease)))) == 1

    edited = first.model_dump()
    edited["products"][0]["description"] = "新版产品说明"
    with pytest.raises(ValueError, match="immutable catalog version"):
        catalog.import_dataset(db, CatalogDataset.model_validate(edited))
    edited["version"] = "revision-2"
    second = CatalogDataset.model_validate(edited)
    result = catalog.import_dataset(db, second, publish=False)
    assert result["updated"] == [edited["products"][0]["product_code"]]
    db.flush()
    assert catalog.list_versions(db)[0]["version"] == first.version
    catalog.activate_version(db, first.provider, second.version)
    db.flush()
    assert catalog.list_versions(db)[0]["version"] == second.version
    assert not catalog.import_dataset(db, first)["changed"]
    assert catalog.list_versions(db)[0]["version"] == second.version
    catalog.activate_version(db, first.provider, first.version)
    db.flush()
    assert catalog.list_versions(db)[0]["version"] == first.version


def test_metadata_permission_and_account_observations_are_independent(db, api_client, auth_header):
    role = Role(name="catalog reader", code="catalog_reader")
    role.permissions.append(Permission(name="cloud_resource:view", code="cloud_resource:view", resource="cloud_resource", action="view"))
    user = User(username="catalog_reader", password_hash="unused", role=role.code, is_active=True)
    admin = User(username="catalog_admin", password_hash="unused", role="admin", is_active=True)
    db.add_all([role, user, admin])
    catalog.import_dataset(db, read_datasets(SNAPSHOTS, "aliyun")[0])
    db.commit()
    path = BASE + "/aliyun/ecs"
    assert api_client.get(path).status_code == 401
    assert api_client.get(path, headers=auth_header(user)).json()["data"]["name"] == "云服务器 ECS"

    account = CloudAccount(name="test-catalog-account", cloud_type="aliyun", access_key="encrypted", secret_key="encrypted")
    db.add(account)
    db.flush()
    params = {"account_id": account.id}
    discovery_path = path + "/discovery"
    db.commit()
    assert api_client.get(discovery_path, params=params, headers=auth_header(user)).status_code == 403
    response = api_client.get(discovery_path, params=params, headers=auth_header(admin))
    assert response.status_code == 200, response.text
    instances = next(row for row in response.json()["data"]["items"] if row["resource_type_code"] == "ecs")
    assert instances["status"] == "waiting_sync" and instances["resource_count"] is None

    from app.services.resource_catalog_service import record_scan_catalog

    def observe(status, count):
        record_scan_catalog(db, account, [{
            "native_type": "ECS", "resource_type": "ECS", "label": "ECS", "service": "ECS",
            "source": "product_api", "status": status, "resource_count": count,
        }])
        db.commit()
        response = api_client.get(discovery_path, params=params, headers=auth_header(admin))
        assert response.status_code == 200, response.text
        return next(row for row in response.json()["data"]["items"] if row["resource_type_code"] == "ecs")

    denied = observe("access_denied", 0)
    assert denied["message"] == "需要账号授权" and denied["resource_count"] is None
    assert observe("unavailable", 0)["resource_count"] is None
    assert observe("not_observed", 0)["resource_count"] is None
    assert observe("observed", 2)["resource_count"] == 2
    assert observe("empty", 0)["resource_count"] == 0
    assert api_client.get(path, headers=auth_header(user)).status_code == 200


def test_inventory_product_filter_precedes_pagination_and_uses_authorized_live_resources(db, api_client, auth_header):
    from app.models.cloud_resource import CloudResource
    from app.services.providers.native_types import native_type_code
    catalog.import_dataset(db, read_datasets(SNAPSHOTS, 'aliyun')[0])
    account = CloudAccount(name='inventory', cloud_type='aliyun', access_key='a', secret_key='s')
    admin = User(username='inventory-admin', role='admin', password_hash='unused', is_active=True)
    db.add_all([account, admin]); db.flush()
    resources = [CloudResource(account_id=account.id, cloud_type='aliyun', resource_type=kind,
        instance_id=str(i), inventory_state=state, status="Available") for i,(kind,state) in enumerate([
            ('ecs','active'), ('ECS','active'), ('ECS','missing'), ('OSS','active'),
            (native_type_code('aliyun','ACS::RAM::Role'),'active')])]
    db.add_all(resources); db.commit()
    first = catalog.list_products(db, only_with_resources=True, page=1, page_size=1)
    second = catalog.list_products(db, only_with_resources=True, page=2, page_size=1)
    assert first['total'] == second['total'] == 3
    assert first['items'][0]['product_code'] != second['items'][0]['product_code']
    ecs = catalog.list_products(db, only_with_resources=True, keyword='ECS')['items'][0]
    assert ecs['resource_count'] == 2
    scoped = catalog.list_products(db, only_with_resources=True, resource_ids={resources[3].id})
    assert scoped['total'] == 1 and scoped['items'][0]['product_code'] == 'oss'
    assert scoped['items'][0]['resource_count'] == 1
    assert catalog.list_products(db, only_with_resources=True, resource_ids=set())['total'] == 0
    headers = auth_header(admin)
    assert api_client.get(BASE, headers=headers).json()['data']['total'] == 3
    assert api_client.get(BASE, params={'only_with_resources':False}, headers=headers).json()['data']['total'] > 3
