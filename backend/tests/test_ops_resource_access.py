"""Regression coverage for per-resource (object-level) ops authorization.

These lock in the BOLA fix: a coarse ``ops:*`` permission is not sufficient to
act on a specific host — the caller must hold an active :class:`OpsResourceGrant`
for that exact resource (directly or via their role), or be an admin.
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.enums import ResourceType, UserRole
from app.models.operations import OpsResourceGrant
from app.models.role import Role
from app.models.user import User
from app.services.rbac_service import RBACService


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'ops-access.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _user(db, role: str = UserRole.OPERATOR.value, active: bool = True) -> User:
    user = User(username=f"u-{role}-{active}", password_hash="x", role=role, is_active=active)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _resource(db, instance_id: str = "i-001") -> CloudResource:
    account = CloudAccount(name=f"acc-{instance_id}", cloud_type="aliyun", access_key="ak", secret_key="sk", status="active")
    db.add(account)
    db.commit()
    resource = CloudResource(
        account_id=account.id,
        cloud_type="aliyun",
        resource_type=ResourceType.ECS.value,
        instance_id=instance_id,
        region="cn-test",
        status="Running",
        inventory_state="active",
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


def _grant(db, *, subject_type: str, subject_id: int, resource_id: int, permission: str, status: str = "active") -> None:
    db.add(OpsResourceGrant(
        subject_type=subject_type,
        subject_id=subject_id,
        resource_id=resource_id,
        permission=permission,
        status=status,
    ))
    db.commit()


def test_admin_always_passes_without_grants(db):
    admin = _user(db, role=UserRole.ADMIN.value)
    resource = _resource(db)
    for perm in ("view", "terminal", "file", "audit", "admin"):
        assert RBACService.check_resource_access(db, admin, resource.id, perm) is True


def test_operator_without_grant_is_denied(db):
    operator = _user(db)
    resource = _resource(db)
    for perm in ("view", "terminal", "file", "audit", "admin"):
        assert RBACService.check_resource_access(db, operator, resource.id, perm) is False


def test_direct_terminal_grant_scopes_to_that_verb(db):
    operator = _user(db)
    resource = _resource(db)
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="terminal")

    assert RBACService.check_resource_access(db, operator, resource.id, "terminal") is True
    # Any active grant implies visibility.
    assert RBACService.check_resource_access(db, operator, resource.id, "view") is True
    # But not other action verbs.
    assert RBACService.check_resource_access(db, operator, resource.id, "file") is False
    assert RBACService.check_resource_access(db, operator, resource.id, "admin") is False


def test_admin_grant_implies_every_verb(db):
    operator = _user(db)
    resource = _resource(db)
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="admin")
    for perm in ("view", "terminal", "file", "audit", "admin"):
        assert RBACService.check_resource_access(db, operator, resource.id, perm) is True


def test_grant_does_not_leak_to_other_resources(db):
    """The core BOLA guarantee: a grant on host A must not authorize host B."""
    operator = _user(db)
    host_a = _resource(db, instance_id="i-a")
    host_b = _resource(db, instance_id="i-b")
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=host_a.id, permission="terminal")

    assert RBACService.check_resource_access(db, operator, host_a.id, "terminal") is True
    assert RBACService.check_resource_access(db, operator, host_b.id, "terminal") is False
    assert RBACService.check_resource_access(db, operator, host_b.id, "view") is False


def test_role_grant_applies_to_role_members(db):
    role = Role(name="Ops Team", code="ops_team")
    db.add(role)
    db.commit()
    db.refresh(role)
    operator = _user(db, role=role.code)
    resource = _resource(db)
    _grant(db, subject_type="role", subject_id=role.id, resource_id=resource.id, permission="file")

    assert RBACService.check_resource_access(db, operator, resource.id, "file") is True
    assert RBACService.check_resource_access(db, operator, resource.id, "view") is True
    assert RBACService.check_resource_access(db, operator, resource.id, "terminal") is False


def test_inactive_grant_is_ignored(db):
    operator = _user(db)
    resource = _resource(db)
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="terminal", status="revoked")
    assert RBACService.check_resource_access(db, operator, resource.id, "terminal") is False


def test_inactive_user_is_denied_even_with_grant(db):
    operator = _user(db, active=False)
    resource = _resource(db)
    _grant(db, subject_type="user", subject_id=operator.id, resource_id=resource.id, permission="admin")
    assert RBACService.check_resource_access(db, operator, resource.id, "admin") is False


def test_require_resource_access_raises_when_denied(db):
    from app.core.exceptions import PermissionDeniedError

    operator = _user(db)
    resource = _resource(db)
    with pytest.raises(PermissionDeniedError):
        RBACService.require_resource_access(db, operator, resource.id, "terminal")
