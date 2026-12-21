"""Regression coverage for WebSocket broadcast-channel authorization.

The hole: ``subscribe`` took the client's channel name on trust, so any
authenticated user could attach to any channel string — another user's private
event channel, or any release/deployment log stream — with no permission check
at all. Channel access now fails closed.
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import websocket as ws
from app.database.base import Base
from app.models.enums import UserRole
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.models.application import Application
from app.models.environment import Environment
from app.models.release_process import ReleaseProcess
from app.models.k8s import K8sCluster, K8sDeployment
from app.models.kubernetes_access import KubernetesAccessGrant


def _release(db, owner, creator=None):
    application = Application(name=f"app-{owner.id}", code=f"app-{owner.id}", owner_id=owner.id)
    db.add(application)
    db.flush()
    environment = Environment(application_id=application.id, name="prod")
    db.add(environment)
    db.flush()
    release = ReleaseProcess(application_id=application.id, environment_id=environment.id, created_by=(creator or owner).id)
    db.add(release)
    db.commit()
    return release


def _deployment(db):
    cluster = K8sCluster(name="test-cluster", api_server="https://test.invalid")
    db.add(cluster)
    db.flush()
    deployment = K8sDeployment(cluster_id=cluster.id, namespace="prod", name="test-app")
    db.add(deployment)
    db.commit()
    return deployment


@pytest.fixture(autouse=True)
def _bind_ws_sessions(monkeypatch, session_factory):
    """``may_access_channel`` opens its own session — point it at the test's.

    Without this it would run on a separate connection and see none of the
    uncommitted fixture data, so every check would trivially return False and
    the tests would pass for the wrong reason.
    """
    monkeypatch.setattr(ws, "SessionLocal", session_factory)


def _user(db, username: str, role: str, active: bool = True) -> User:
    user = User(username=username, password_hash="x", role=role, is_active=active)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _role_with(db, code: str, *permission_codes: str) -> Role:
    role = Role(name=code, code=code)
    for full_code in permission_codes:
        resource, action = full_code.split(":", 1)
        role.permissions.append(
            Permission(name=full_code, code=full_code, resource=resource, action=action)
        )
    db.add(role)
    db.commit()
    return role


# --------------------------------------------------------------------------- #
# Private per-user channels
# --------------------------------------------------------------------------- #
def test_user_can_read_own_event_channel(db):
    user = _user(db, "alice", UserRole.OPERATOR.value)
    assert ws.may_access_channel(user, f"user_events_{user.id}") is True


def test_user_cannot_read_another_users_event_channel(db):
    alice = _user(db, "alice", UserRole.OPERATOR.value)
    bob = _user(db, "bob", UserRole.OPERATOR.value)
    assert ws.may_access_channel(alice, f"user_events_{bob.id}") is False


def test_admin_may_read_any_user_event_channel(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    bob = _user(db, "bob", UserRole.OPERATOR.value)
    assert ws.may_access_channel(admin, f"user_events_{bob.id}") is True


# --------------------------------------------------------------------------- #
# Permission-gated log channels
# --------------------------------------------------------------------------- #
def test_release_channel_requires_the_permission(db):
    _role_with(db, "no_release_perm")
    plain = _user(db, "plain", "no_release_perm")
    assert ws.may_access_channel(plain, "release_1") is False
    assert ws.may_access_channel(plain, "deployment_1") is False


def test_release_channel_opens_with_the_permission(db):
    _role_with(db, "releaser", "release:read")
    releaser = _user(db, "releaser_user", "releaser")
    release = _release(db, releaser)
    assert ws.may_access_channel(releaser, f"release_{release.id}") is True
    assert ws.may_access_channel(releaser, "deployment_9") is False


def test_pipeline_channel_uses_its_own_permission(db):
    _role_with(db, "releaser2", "release:read")
    releaser = _user(db, "r2", "releaser2")
    # release:read must not imply pipeline:read.
    assert ws.may_access_channel(releaser, "pipeline_1") is False


def test_admin_passes_every_channel(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    release = _release(db, admin)
    deployment = _deployment(db)
    for channel in (f"release_{release.id}", f"deployment_{deployment.id}", f"user_events_{admin.id}"):
        assert ws.may_access_channel(admin, channel) is True


# --------------------------------------------------------------------------- #
# Fail closed
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "channel",
    [
        "",
        None,
        "arbitrary_channel",
        "release_",
        "release_1x",
        "user_events_abc",
        "../release_1",
        "release_1 ",
        "RELEASE_1",
        "pipeline_1",
        "release_1\n",
        123,
        {"channel": "release_1"},
    ],
)
def test_unknown_or_malformed_channels_are_refused(db, channel):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    assert ws.may_access_channel(admin, channel) is False


def test_inactive_user_is_refused_everywhere(db):
    disabled = _user(db, "gone", UserRole.ADMIN.value, active=False)
    assert ws.may_access_channel(disabled, "release_1") is False
    assert ws.may_access_channel(disabled, f"user_events_{disabled.id}") is False


def test_missing_user_is_refused(db):
    assert ws.may_access_channel(None, "release_1") is False


def test_read_permission_alone_cannot_access_another_release(db):
    _role_with(db, "release-reader", "release:read")
    reader = _user(db, "reader", "release-reader")
    owner = _user(db, "owner", "admin")
    release = _release(db, owner)
    assert ws.may_access_channel(reader, f"release_{release.id}") is False


def test_missing_objects_are_rejected_even_for_admin(db):
    admin = _user(db, "admin", "admin")
    assert ws.may_access_channel(admin, "release_999999") is False
    assert ws.may_access_channel(admin, "deployment_999999") is False


def test_deployment_requires_matching_namespace_scope(db):
    _role_with(db, "k8s-reader", "k8s:read")
    reader = _user(db, "reader", "k8s-reader")
    deployment = _deployment(db)
    channel = f"deployment_{deployment.id}"
    assert ws.may_access_channel(reader, channel) is False
    grant = KubernetesAccessGrant(cluster_id=deployment.cluster_id, namespace="test", user_id=reader.id, enabled=True, created_by=reader.id)
    db.add(grant)
    db.commit()
    assert ws.may_access_channel(reader, channel) is False
    grant.namespace = "prod"
    db.commit()
    assert ws.may_access_channel(reader, channel) is True


def test_stale_user_object_does_not_keep_access_after_disable(db):
    user = _user(db, "reader", "operator")
    stale = User(id=user.id, is_active=True, role="operator")
    user.is_active = False
    db.commit()
    assert ws.may_access_channel(stale, f"user_events_{user.id}") is False
