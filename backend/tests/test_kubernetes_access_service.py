"""Tests for Kubernetes cluster and Namespace data-scope enforcement."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.exceptions import PermissionDeniedError
from app.database.base import Base
from app.models.k8s import K8sCluster
from app.models.kubernetes_access import KubernetesAccessGrant
from app.models.kubernetes_exec import KubernetesExecSession
from app.models.role import Role
from app.models.user import User
from app.services.kubernetes_access_service import KubernetesAccessService
from app.schemas.kubernetes_access import KubernetesAccessGrantCreate


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture
def seeded(db):
    role = Role(name="K8s开发", code="k8s-developer")
    admin = User(username="scope-admin", password_hash="x", role="admin")
    developer = User(username="scope-dev", password_hash="x", role=role.code)
    other = User(username="scope-other", password_hash="x", role="viewer")
    cluster = K8sCluster(name="scope-cluster", api_server="https://k8s.test", token="x", status="active")
    db.add_all([role, admin, developer, other, cluster])
    db.commit()
    return admin, developer, other, role, cluster


def test_admin_bypasses_scope_and_ungranted_user_is_denied(db, seeded):
    admin, _, other, _, cluster = seeded
    assert KubernetesAccessService.scope_for_cluster(db, admin, cluster.id)["all_namespaces"] is True
    with pytest.raises(PermissionDeniedError):
        KubernetesAccessService.require_cluster(db, other, cluster.id)


def test_user_namespace_grant_does_not_allow_cluster_scoped_resources(db, seeded):
    _, developer, _, _, cluster = seeded
    db.add(KubernetesAccessGrant(cluster_id=cluster.id, namespace="team-a", user_id=developer.id))
    db.commit()

    scope = KubernetesAccessService.require_cluster(db, developer, cluster.id, namespace="team-a")
    assert scope == {"allowed": True, "all_namespaces": False, "namespaces": ["team-a"]}
    with pytest.raises(PermissionDeniedError):
        KubernetesAccessService.require_cluster(db, developer, cluster.id, namespace="team-b")
    with pytest.raises(PermissionDeniedError):
        KubernetesAccessService.require_cluster(db, developer, cluster.id, cluster_scoped=True)


def test_role_cluster_grant_and_expired_user_grant_are_resolved(db, seeded):
    _, developer, _, role, cluster = seeded
    db.add_all([
        KubernetesAccessGrant(cluster_id=cluster.id, namespace="*", role_id=role.id),
        KubernetesAccessGrant(
            cluster_id=cluster.id,
            namespace="expired",
            user_id=developer.id,
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        ),
    ])
    db.commit()

    scope = KubernetesAccessService.scope_for_cluster(db, developer, cluster.id)
    assert scope["all_namespaces"] is True
    assert "expired" not in scope["namespaces"]


def test_exec_audit_sql_filter_matches_only_authorized_namespace(db, seeded):
    _, developer, _, _, cluster = seeded
    db.add(KubernetesAccessGrant(cluster_id=cluster.id, namespace="team-a", user_id=developer.id))
    db.add_all([
        KubernetesExecSession(
            session_id="allowed", cluster_id=cluster.id, namespace="team-a", pod="a", shell="sh",
            username=developer.username, status="closed",
        ),
        KubernetesExecSession(
            session_id="denied", cluster_id=cluster.id, namespace="team-b", pod="b", shell="sh",
            username=developer.username, status="closed",
        ),
    ])
    db.commit()

    predicate = KubernetesAccessService.sql_scope_filter(
        db, developer, KubernetesExecSession.cluster_id, KubernetesExecSession.namespace
    )
    sessions = db.scalars(select(KubernetesExecSession).where(predicate)).all()
    assert [item.session_id for item in sessions] == ["allowed"]


def test_grant_schema_accepts_wildcard_and_rejects_invalid_namespace():
    assert KubernetesAccessGrantCreate(cluster_id=1, namespace="*", user_id=1).namespace == "*"
    with pytest.raises(ValueError):
        KubernetesAccessGrantCreate(cluster_id=1, namespace="Team_A", user_id=1)
