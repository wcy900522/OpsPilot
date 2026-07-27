"""Action-level Kubernetes RBAC enforcement tests."""
import asyncio
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database.base import Base
from app.models.permission import Permission
from app.models.role import Role
from app.models.k8s import K8sCluster
from app.models.user import User
from app.api import kubernetes_center
from app.services.rbac_service import RBACService


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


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
    user = User(username="fleet-admin", password_hash="x", role="admin", is_active=True)
    cluster = K8sCluster(name="fleet-a", cluster_type="self", api_server="https://k8s.test", token="x", status="active")
    db.add_all([user, cluster])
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
    response = asyncio.run(kubernetes_center.fleet_overview(db=db, user=user))

    assert response["data"]["health"] == {"total": 1, "healthy": 1, "unavailable": 0, "disabled": 0}
    assert response["data"]["totals"]["pods"] == 18
    assert response["data"]["items"][0]["counts"]["deployments"] == 3
