"""Action-level Kubernetes RBAC enforcement tests."""
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from sqlalchemy import event
from sqlalchemy import inspect
from starlette.requests import Request
from fastapi.responses import Response

from app.models.permission import Permission
from app.models.role import Role
from app.models.k8s import K8sCluster
from app.models.kubernetes_access import KubernetesAccessGrant
from app.models.user import User
from app.api import kubernetes_center
from app.core.exceptions import PermissionDeniedError
from app.services.rbac_service import RBACService

def test_read_only_role_cannot_manage_exec_reveal_or_sync(db):
    permission = Permission(
        name="Kubernetes read",
        code="k8s:read",
        resource="k8s",
        action="read",
    )
    role = Role(name="Kubernetes observer", code="k8s_observer", permissions=[permission])
    user = User(username="observer", password_hash="x", role=role.code, is_active=True)
    db.add_all([permission, role, user])
    db.commit()

    assert RBACService.check_permission(db, user.id, "k8s", "read") is True
    for action in ("manage", "exec", "secret_reveal", "sync", "scope_manage", "exec_audit"):
        assert RBACService.check_permission(db, user.id, "k8s", action) is False


def test_disabled_user_is_denied_even_when_role_has_permission(db):
    permission = Permission(
        name="Kubernetes manage",
        code="k8s:manage",
        resource="k8s",
        action="manage",
    )
    role = Role(name="Kubernetes operator", code="k8s_operator", permissions=[permission])
    user = User(username="disabled-operator", password_hash="x", role=role.code, is_active=False)
    db.add_all([permission, role, user])
    db.commit()

    assert RBACService.check_permission(db, user.id, "k8s", "manage") is False


def test_fleet_overview_aggregates_live_clusters_without_database_inventory(db, monkeypatch):
    user = User(username="fleet-operator", password_hash="x", role="viewer", is_active=True)
    cluster = K8sCluster(name="fleet-a", cluster_type="self", api_server="https://k8s.test", token="x", status="active")
    db.add_all([user, cluster])
    db.commit()
    # The overview must be scoped to the caller's grants; do not rely on a
    # globally empty test database when PostgreSQL tests share an engine.
    db.add(KubernetesAccessGrant(cluster_id=cluster.id, namespace="*", user_id=user.id))
    db.commit()

    counts = {"nodes": 2, "namespaces": 4, "pods": 18, "deployments": 3, "statefulsets": 1, "daemonsets": 1, "services": 5, "ingresses": 2, "persistentvolumeclaims": 3}

    class FakeGateway:
        def __init__(self, item): self.cluster = item
        async def __aenter__(self): return self
        async def __aexit__(self, *_): return None
        async def version(self): return "v1.33.0"
        async def list_resources(self, key, limit=1):
            return {"items": [{}], "continue_token": None, "remaining_item_count": counts[key] - 1, "observed_at": "2026-07-22T00:00:00+00:00"}

    monkeypatch.setattr(kubernetes_center, "KubernetesGateway", FakeGateway)
    targets = kubernetes_center._fleet_overview_targets(db=db, user=user)
    response = asyncio.run(kubernetes_center.fleet_overview(targets=targets))

    assert response["data"]["health"] == {"total": 1, "healthy": 1, "unavailable": 0, "disabled": 0}
    assert response["data"]["totals"]["pods"] == 18
    assert response["data"]["items"][0]["counts"]["deployments"] == 3


def test_fleet_overview_reads_grants_once_for_multiple_clusters(db):
    user = User(username="fleet-scope-operator", password_hash="x", role="viewer", is_active=True)
    clusters = [
        K8sCluster(name=f"fleet-scope-{index}", api_server=f"https://k8s-{index}.test", token="x")
        for index in range(3)
    ]
    db.add_all([user, *clusters])
    db.commit()
    db.add_all([
        KubernetesAccessGrant(cluster_id=clusters[0].id, namespace="team-a", user_id=user.id),
        KubernetesAccessGrant(cluster_id=clusters[1].id, namespace="*", user_id=user.id),
    ])
    db.commit()

    grant_queries = []
    engine = db.get_bind()

    def count_grant_queries(_, __, statement, ___, ____, _____):
        if "FROM kubernetes_access_grants" in statement:
            grant_queries.append(statement)

    event.listen(engine, "before_cursor_execute", count_grant_queries)
    try:
        targets = kubernetes_center._fleet_overview_targets(db=db, user=user)
    finally:
        event.remove(engine, "before_cursor_execute", count_grant_queries)

    assert len(grant_queries) == 1
    assert [cluster.name for cluster, _ in targets] == ["fleet-scope-0", "fleet-scope-1"]
    assert [scope["all_namespaces"] for _, scope in targets] == [False, True]
    assert all(inspect(cluster).detached for cluster, _ in targets)


def test_overview_http_routes_keep_auth_dependency(api_client, auth_header, db, monkeypatch):
    admin = User(username="overview-http-admin", password_hash="x", role="admin", is_active=True)
    cluster = K8sCluster(name="overview-http-a", api_server="https://k8s.test", token="x", status="active")
    db.add_all([admin, cluster])
    db.commit()

    class FakeGateway:
        def __init__(self, item): self.cluster = item
        async def __aenter__(self): return self
        async def __aexit__(self, *_): return None
        async def version(self): return "v1.33.0"
        async def list_resources(self, key, *, namespace=None, limit=1):
            return {"items": [{}], "continue_token": None, "remaining_item_count": 0,
                    "observed_at": "2026-11-02T00:00:00+00:00"}

    monkeypatch.setattr(kubernetes_center, "KubernetesGateway", FakeGateway)
    for path in (f"/api/kubernetes/clusters/{cluster.id}/overview", "/api/kubernetes/overview"):
        assert api_client.get(path).status_code == 401
        response = api_client.get(path, headers=auth_header(admin))
        assert response.status_code == 200, response.text
        assert response.json()["data"]["source"] == "live"


def test_cluster_overview_resolves_scope_before_live_probe(db, monkeypatch):
    user = User(username="overview-operator", password_hash="x", role="viewer", is_active=True)
    cluster = K8sCluster(name="overview-a", cluster_type="self", api_server="https://k8s.test", token="x", status="active")
    db.add_all([user, cluster])
    db.commit()

    with pytest.raises(PermissionDeniedError):
        kubernetes_center._cluster_overview_target(cluster.id, db=db, user=user)

    db.add(KubernetesAccessGrant(cluster_id=cluster.id, namespace="team-a", user_id=user.id))
    db.commit()
    target = kubernetes_center._cluster_overview_target(cluster.id, db=db, user=user)
    assert inspect(target[0]).detached

    class FakeGateway:
        def __init__(self, item): self.cluster = item
        async def __aenter__(self): return self
        async def __aexit__(self, *_): return None
        async def version(self): return "v1.33.0"
        async def list_resources(self, key, *, namespace=None, limit=1):
            assert (key, namespace) == ("pods", "team-a")
            return {"items": [{}], "continue_token": None, "remaining_item_count": 2}

    monkeypatch.setattr(kubernetes_center, "KubernetesGateway", FakeGateway)
    response = asyncio.run(kubernetes_center.cluster_overview(target=target))
    assert response["data"]["counts"] == {"nodes": None, "namespaces": 1, "pods": 3}
    assert response["data"]["access_scope"]["namespaces"] == ["team-a"]


def test_secret_reveal_audit_never_copies_secret_identity_or_data(db, monkeypatch):
    user = User(username="secret-admin", password_hash="x", role="admin", is_active=True)
    cluster = K8sCluster(
        name="secrets-cluster", cluster_type="self", api_server="https://k8s.test",
        token="encrypted-token", status="active",
    )
    db.add_all([user, cluster])
    db.commit()

    class FakeGateway:
        def __init__(self, item): self.cluster = item
        async def __aenter__(self): return self
        async def __aexit__(self, *_): return None
        async def get_resource(self, resource_key, name, *, namespace, reveal_secret):
            assert (resource_key, name, namespace, reveal_secret) == (
                "secrets", "production-db-password", "payments", True,
            )
            return {"data": {"password": "top-secret-value"}}

    monkeypatch.setattr(kubernetes_center, "KubernetesGateway", FakeGateway)
    request = Request({
        "type": "http", "method": "POST",
        "path": f"/api/kubernetes/clusters/{cluster.id}/secrets/payments/production-db-password/reveal",
        "headers": [],
    })
    response = Response()
    result = asyncio.run(kubernetes_center.reveal_secret(
        cluster_id=cluster.id,
        namespace="payments",
        name="production-db-password",
        response=response,
        request=request,
        db=db,
        user=user,
    ))

    assert result["data"]["data"]["password"] == "top-secret-value"
    change = request.scope["state"]["audit_changes"]
    assert change == [{
        "entity": "kubernetes_secret_reveal",
        "entity_id": cluster.id,
        "before": None,
        "after": {"cluster_id": cluster.id, "resource_key": "secrets", "revealed": True},
    }]
    assert "payments" not in str(change)
    assert "production-db-password" not in str(change)
    assert "top-secret-value" not in str(change)


def test_discovery_and_event_collection_audits_keep_only_safe_aggregates(db, monkeypatch):
    user = User(username="collection-admin", password_hash="x", role="admin", is_active=True)
    cluster = K8sCluster(
        name="collection-cluster", cluster_type="self", api_server="https://k8s.test",
        token="encrypted-token", status="active",
    )
    db.add_all([user, cluster])
    db.commit()
    run = SimpleNamespace(
        id=91,
        cluster_id=cluster.id,
        trigger="manual",
        status="partial",
        started_at=datetime.now(timezone.utc),
        finished_at=datetime.now(timezone.utc),
        duration_ms=42,
        resource_counts={"pods": 4, "secrets": 1},
        errors={"secrets": {"message": "private endpoint detail"}},
    )

    async def fake_run(_db, _cluster, **_kwargs):
        return run

    async def fake_collect(_db, _cluster):
        return {
            "observed": 5, "inserted": 2, "updated": 1, "skipped": 2,
            "pruned": 3, "pages": 1, "observed_at": "2026-09-24T00:00:00Z",
            "detail": "private event message",
        }

    monkeypatch.setattr(kubernetes_center.KubernetesDiscoveryService, "run", fake_run)
    monkeypatch.setattr(kubernetes_center.KubernetesDiscoveryService, "resource_results", lambda *_: {91: []})
    monkeypatch.setattr(kubernetes_center.KubernetesEventService, "collect", fake_collect)
    discovery_request = Request({"type": "http", "method": "POST", "path": "/discovery", "headers": []})
    event_request = Request({"type": "http", "method": "POST", "path": "/events/collect", "headers": []})

    asyncio.run(kubernetes_center.run_discovery(
        cluster_id=cluster.id, request=discovery_request, db=db, user=user,
    ))
    asyncio.run(kubernetes_center.collect_event_history(
        cluster_id=cluster.id, request=event_request, db=db, user=user,
    ))

    discovery_change = discovery_request.scope["state"]["audit_changes"][0]
    event_change = event_request.scope["state"]["audit_changes"][0]
    assert discovery_change["after"] == {
        "id": 91, "cluster_id": cluster.id, "trigger": "manual", "status": "partial",
        "duration_ms": 42, "resource_type_count": 2, "resource_total": 5, "error_type_count": 1,
    }
    assert event_change["after"] == {
        "cluster_id": cluster.id, "action": "event_history_collect", "observed": 5,
        "inserted": 2, "updated": 1, "skipped": 2, "pruned": 3, "pages": 1,
    }
    serialized = str([discovery_change, event_change])
    assert "private endpoint detail" not in serialized
    assert "private event message" not in serialized


def test_access_grant_list_uses_batched_subject_and_cluster_lookups(db):
    clusters = [
        K8sCluster(name=f"cluster-{index}", cluster_type="self", api_server=f"https://{index}.test", token="x")
        for index in range(2)
    ]
    users = [User(username=f"operator-{index}", password_hash="x", is_active=True) for index in range(2)]
    role = Role(name="Kubernetes Operator", code="k8s_operator")
    db.add_all([*clusters, *users, role])
    db.commit()
    db.add_all([
        KubernetesAccessGrant(cluster_id=clusters[0].id, namespace="default", user_id=users[0].id),
        KubernetesAccessGrant(cluster_id=clusters[1].id, namespace="apps", user_id=users[1].id),
        KubernetesAccessGrant(cluster_id=clusters[0].id, namespace="*", role_id=role.id),
    ])
    db.commit()
    db.expire_all()

    selects = []
    engine = db.get_bind()

    def count_selects(_, __, statement, ___, ____, _____):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_selects)
    try:
        response = kubernetes_center.list_access_grants(cluster_id=None, db=db, _=None)
    finally:
        event.remove(engine, "before_cursor_execute", count_selects)

    assert len(response["data"]["items"]) == 3
    assert {item["subject_name"] for item in response["data"]["items"]} == {
        "operator-0", "operator-1", "Kubernetes Operator",
    }
    assert len(selects) == 4
