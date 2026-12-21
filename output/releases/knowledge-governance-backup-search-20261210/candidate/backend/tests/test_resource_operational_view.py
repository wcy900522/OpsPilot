"""Resource display scope must agree across SQL pagination, summaries and RBAC."""
from datetime import datetime, timezone

import pytest

from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudResourceDriftFact
from app.models.permission import Permission
from app.models.role import Role
from app.services.cloud_resource_center_service import CloudResourceCenterService as Service
from tests.test_ops_resource_access import _grant, _user


@pytest.fixture
def inventory(db):
    visible_account = CloudAccount(name="visible", cloud_type="aliyun", access_key="test", secret_key="test", status="active")
    hidden_account = CloudAccount(name="hidden", cloud_type="tencent", access_key="test", secret_key="test", status="active")
    db.add_all([visible_account, hidden_account]); db.flush()
    rows = []
    for index, status in enumerate(["Running", "Available", "running", "available", "Stopped", "Unreported", "Unknown", None, "", "Normal", "Error"]):
        visible = index < 4
        account = visible_account if visible else hidden_account
        row = CloudResource(account_id=account.id, cloud_type=account.cloud_type,
                            resource_type="ECS" if visible else "DNS", instance_id=f"scope-{index}",
                            region="visible-region" if visible else "hidden-region", status=status,
                            inventory_state="active", tags={}, first_seen_at=datetime.now(timezone.utc))
        db.add(row); rows.append(row)
    missing = CloudResource(account_id=hidden_account.id, cloud_type="tencent", resource_type="ECS", instance_id="missing-running", region="hidden-region", status="Running", inventory_state="missing")
    db.add(missing); db.flush()
    for row in (rows[0], rows[5]):
        db.add(CloudResourceDriftFact(resource_id=row.id, account_id=row.account_id, cloud_type=row.cloud_type,
                                     resource_type=row.resource_type, status="drifted", drift_count=1,
                                     observed_at=datetime.now(timezone.utc), source="test", scan_id="scope"))
    db.commit()
    return rows


def test_operational_view_filters_before_pagination_and_count(db, inventory):
    page1 = Service.list_resources(db, page=1, page_size=2, operational_only=True, sort_by="id", order="asc")
    page2 = Service.list_resources(db, page=2, page_size=2, operational_only=True, sort_by="id", order="asc")
    assert page1.total == page2.total == 4
    assert {item.id for item in page1.items + page2.items} == {row.id for row in inventory[:4]}
    assert len(page1.items) == len(page2.items) == 2
    assert Service.list_resources(db, page=3, page_size=2, operational_only=True).items == []
    assert Service.list_resources(db, page=1, page_size=20).total == 8


def test_operational_view_summary_and_distributions_share_scope(db, inventory):
    result = Service.overview(db, operational_only=True)
    assert result["total_resources"] == result["new_resources_24h"] == result["untagged_resources"] == 4
    assert result["running_resources"] == 2
    assert result["active_accounts"] == result["drifted_resources"] == result["drift_fact_count"] == 1
    assert result["stopped_resources"] == result["abnormal_resources"] == result["missing_resources"] == 0
    for dimension in ("by_cloud", "by_type", "by_region", "by_status"):
        assert sum(row["value"] for row in result[dimension]) == 4
    assert result["by_cloud"] == [{"name": "aliyun", "value": 4}]
    assert result["by_type"] == [{"name": "ECS", "value": 4}]
    assert result["by_region"] == [{"name": "visible-region", "value": 4}]
    assert {item["name"]: item["value"] for item in result["by_status"]} == {"Running": 2, "Available": 2}
    assert Service.overview(db)["total_resources"] == 8


def test_operational_view_intersects_filters_and_access_scope(db, inventory):
    scope = {inventory[0].id, inventory[1].id, inventory[5].id}
    result = Service.list_resources(db, page=1, page_size=1, operational_only=True, resource_ids=scope, status="AVAILABLE")
    assert result.total == 1 and result.items[0].id == inventory[1].id
    summary = Service.overview(db, resource_ids=scope, operational_only=True)
    assert summary["total_resources"] == 2
    assert Service.list_resources(db, page=1, page_size=20, operational_only=True, status="Unreported").total == 0
    assert Service.list_resources(db, page=1, page_size=20, operational_only=True, inventory_state="missing").total == 0
    assert Service.list_resources(db, page=1, page_size=20, operational_only=True, cloud_type="tencent").total == 0
    assert Service.overview(db, operational_only=True, resource_ids=set())["total_resources"] == 0


def test_operational_view_api_passes_scope_and_preserves_rbac(db, inventory, api_client, auth_header):
    user = _user(db)
    permission = Permission(name="View cloud resources", code="cloud_resource:view", resource="cloud_resource", action="view")
    db.add(Role(name="Resource viewer", code=user.role, permissions=[permission]))
    db.commit()
    for row in (inventory[0], inventory[1], inventory[5]):
        _grant(db, subject_type="user", subject_id=user.id, resource_id=row.id, permission="view")
    headers = auth_header(user)
    for endpoint in ("resources", "overview"):
        response = api_client.get(f"/api/cloud-resource-center/{endpoint}?operational_only=true&page_size=1", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        assert data["total" if endpoint == "resources" else "total_resources"] == 2
    response = api_client.get("/api/cloud-resource-center/resources?operational_only=true&status=Available", headers=headers)
    assert response.status_code == 200
    assert [row["id"] for row in response.json()["data"]["items"]] == [inventory[1].id]
    response = api_client.get("/api/resources", headers=headers)
    assert response.status_code == 200 and response.json()["data"]["total"] == 2
    assert api_client.get("/api/cloud-resource-center/resources?operational_only=true").status_code == 401
