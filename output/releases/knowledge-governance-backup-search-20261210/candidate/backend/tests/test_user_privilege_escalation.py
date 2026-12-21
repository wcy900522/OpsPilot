"""Regression coverage for the user/RBAC privilege-escalation findings.

Three separate escalation paths existed:

1. ``PUT /users/{id}`` accepted a ``role`` field, so anyone holding the coarse
   ``user:update`` permission could promote themselves (or a confederate) to
   ``admin``.
2. The same endpoint accepted a ``password`` field, so ``user:update`` was also
   an account-takeover primitive — including takeover of an administrator.
3. ``role:manage`` let a principal add arbitrary permissions to their *own*
   role, which is a full escalation in one request.

Role assignment and password reset now live on dedicated admin-gated routes, and
the RBAC mutation endpoints carry an ``admin`` role floor.
"""
from __future__ import annotations

import asyncio
import inspect

import pytest
from pydantic import ValidationError
from starlette.responses import Response
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import rbac as rbac_api
from app.api import users as users_api
from app.api.deps import require_permission, role_level
from app.core.exceptions import AppException, PermissionDeniedError
from app.database.base import Base
from app.models.enums import UserRole
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.schemas.user import UserCreate, UserPasswordReset, UserRoleUpdate, UserUpdate
from app.services import auth_security_service

STRONG = "Tr0ubadour-Pine"

# ``db`` comes from tests/conftest.py (SQLite by default, PostgreSQL when
# TEST_DATABASE_URL is set).


@pytest.fixture(autouse=True)
def captured_revocations(monkeypatch):
    """Record revocation calls instead of talking to Redis."""
    calls: list[int] = []
    monkeypatch.setattr(
        auth_security_service, "revoke_user_tokens", lambda user_id: calls.append(user_id) or True
    )
    return calls


def _user(db, username: str, role: str, active: bool = True) -> User:
    user = User(username=username, password_hash="x", role=role, is_active=active)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _role_with(db, code: str, *permission_codes: str) -> Role:
    role = Role(name=code, code=code)
    for code_ in permission_codes:
        resource, action = code_.split(":", 1)
        permission = Permission(name=code_, code=code_, resource=resource, action=action)
        db.add(permission)
        role.permissions.append(permission)
    db.add(role)
    db.commit()
    db.refresh(role)
    return role


def run(coro):
    return asyncio.run(coro) if inspect.isawaitable(coro) else coro


# --------------------------------------------------------------------------- #
# Role hierarchy
# --------------------------------------------------------------------------- #
def test_role_levels_are_ordered():
    assert role_level("admin") > role_level("operator") > role_level("viewer")


def test_custom_roles_do_not_inherit_a_high_level():
    """A role named to look privileged must not satisfy an ``admin`` floor."""
    for name in ("superadmin", "admin_2", "root", "ADMIN", "", None):
        assert role_level(name) <= role_level("viewer")


# --------------------------------------------------------------------------- #
# The admin floor on privilege-changing endpoints
# --------------------------------------------------------------------------- #
def test_permission_alone_no_longer_opens_role_assignment(db):
    """``user:update`` is necessary but no longer sufficient."""
    _role_with(db, "power_user", "user:update")
    operator = _user(db, "power", "power_user")
    guard = require_permission("user", "update", min_role="admin")

    with pytest.raises(PermissionDeniedError):
        guard(user=operator, db=db)


def test_admin_passes_the_floor(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    guard = require_permission("user", "update", min_role="admin")
    assert guard(user=admin, db=db) is admin


def test_floor_does_not_replace_the_permission_check(db):
    """An admin still needs the permission; the floor is additive, not a bypass."""
    _role_with(db, "no_user_perms")
    plain = _user(db, "plain", "no_user_perms")
    guard = require_permission("user", "update", min_role="admin")
    with pytest.raises(PermissionDeniedError):
        guard(user=plain, db=db)


def test_rbac_mutation_endpoints_all_carry_the_admin_floor():
    """Every ``role``/``rbac`` mutation route must be admin-gated.

    ``role:manage`` grants the power to edit permission sets, including the
    caller's own role — so the permission cannot be its own guard.
    """
    import inspect

    mutating = [
        rbac_api.create_role,
        rbac_api.update_role,
        rbac_api.delete_role,
        rbac_api.set_role_permissions,
        rbac_api.assign_permission,
        rbac_api.remove_permission,
        rbac_api.create_permission,
    ]
    for endpoint in mutating:
        dependency = inspect.signature(endpoint).parameters["current_user"].default.dependency
        assert dependency.rbac["min_role"] == "admin", f"{endpoint.__name__} is missing the admin floor"


def test_privilege_changing_user_endpoints_carry_the_admin_floor():
    import inspect

    for endpoint in (users_api.set_user_role, users_api.reset_user_password):
        dependency = inspect.signature(endpoint).parameters["current_user"].default.dependency
        assert dependency.rbac["min_role"] == "admin", f"{endpoint.__name__} is missing the admin floor"


def test_ordinary_endpoints_have_no_floor():
    """The floor is opt-in — it must not leak onto read paths."""
    import inspect

    dependency = inspect.signature(users_api.list_users).parameters["current_user"].default.dependency
    assert dependency.rbac["min_role"] is None


# --------------------------------------------------------------------------- #
# Role assignment
# --------------------------------------------------------------------------- #
def test_cannot_change_own_role(db, captured_revocations):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    _user(db, "admin2", UserRole.ADMIN.value)

    with pytest.raises(AppException) as exc:
        run(users_api.set_user_role(admin.id, UserRoleUpdate(role="viewer"), db, admin))
    assert exc.value.status_code == 400
    assert captured_revocations == []


def test_cannot_grant_a_role_above_your_own_level(db):
    """Guards the level rule itself, independent of the endpoint's admin floor."""
    _role_with(db, "team_lead", "user:update")
    lead = _user(db, "lead", "team_lead")
    target = _user(db, "target", UserRole.VIEWER.value)

    with pytest.raises(AppException) as exc:
        run(users_api.set_user_role(target.id, UserRoleUpdate(role=UserRole.ADMIN.value), db, lead))
    assert exc.value.status_code == 403


def test_role_change_revokes_the_targets_sessions(db, captured_revocations):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    target = _user(db, "target", UserRole.VIEWER.value)

    run(users_api.set_user_role(target.id, UserRoleUpdate(role=UserRole.OPERATOR.value), db, admin))

    db.refresh(target)
    assert target.role == UserRole.OPERATOR.value
    assert captured_revocations == [target.id]


def test_unchanged_role_does_not_churn_sessions(db, captured_revocations):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    target = _user(db, "target", UserRole.VIEWER.value)

    run(users_api.set_user_role(target.id, UserRoleUpdate(role=UserRole.VIEWER.value), db, admin))
    assert captured_revocations == []


def test_demoting_a_non_last_admin_is_allowed(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    other_admin = _user(db, "admin2", UserRole.ADMIN.value)

    run(users_api.set_user_role(other_admin.id, UserRoleUpdate(role="viewer"), db, admin))

    db.refresh(other_admin)
    assert other_admin.role == "viewer"
    assert users_api._active_admin_count(db) == 1


def test_last_admin_cannot_be_deleted(db):
    """The sole *active* admin is protected even when another admin row exists."""
    admin = _user(db, "admin", UserRole.ADMIN.value)
    disabled_admin = _user(db, "admin_disabled", UserRole.ADMIN.value, active=False)
    assert users_api._active_admin_count(db) == 1

    with pytest.raises(AppException) as exc:
        run(users_api.delete_user(disabled_admin.id, db, admin))
    assert exc.value.status_code == 400


def test_unknown_role_is_rejected(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    target = _user(db, "target", UserRole.VIEWER.value)

    with pytest.raises(AppException) as exc:
        run(users_api.set_user_role(target.id, UserRoleUpdate(role="does_not_exist"), db, admin))
    assert exc.value.status_code == 404


# --------------------------------------------------------------------------- #
# The generic update endpoint no longer touches credentials or roles
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("field, value", [("role", "admin"), ("password", STRONG)])
def test_update_body_rejects_privilege_fields(field, value):
    with pytest.raises(ValidationError):
        UserUpdate(**{field: value})


def test_update_cannot_touch_a_more_privileged_user(db):
    _role_with(db, "helpdesk", "user:update")
    helpdesk = _user(db, "helpdesk_user", "helpdesk")
    admin = _user(db, "admin", UserRole.ADMIN.value)

    with pytest.raises(AppException) as exc:
        run(users_api.update_user(admin.id, UserUpdate(status="inactive"), db, helpdesk))
    assert exc.value.status_code == 403


def test_deactivation_revokes_sessions(db, captured_revocations):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    target = _user(db, "target", UserRole.OPERATOR.value)

    run(users_api.update_user(target.id, UserUpdate(status="inactive"), db, admin))

    db.refresh(target)
    assert target.is_active is False
    assert captured_revocations == [target.id]


def test_reactivation_does_not_revoke(db, captured_revocations):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    target = _user(db, "target", UserRole.OPERATOR.value, active=False)

    run(users_api.update_user(target.id, UserUpdate(status="active"), db, admin))
    assert captured_revocations == []


def test_cannot_disable_own_account(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    _user(db, "admin2", UserRole.ADMIN.value)

    with pytest.raises(AppException):
        run(users_api.update_user(admin.id, UserUpdate(is_active=False), db, admin))


# --------------------------------------------------------------------------- #
# Administrative password reset
# --------------------------------------------------------------------------- #
def test_password_reset_revokes_the_targets_sessions(db, captured_revocations):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    target = _user(db, "target", UserRole.OPERATOR.value)
    old_hash = target.password_hash

    response = Response()
    result = run(users_api.reset_user_password(target.id, UserPasswordReset(), response, db, admin))

    db.refresh(target)
    assert target.password_hash != old_hash
    temporary_password = result["data"]["temporary_password"]
    from app.core.password_policy import validate_password_strength
    from app.core.security import verify_password
    validate_password_strength(temporary_password)
    assert verify_password(temporary_password, target.password_hash)
    assert target.must_change_password is True
    assert captured_revocations == [target.id]
    assert response.headers["cache-control"] == "no-store, private"
    assert response.headers["pragma"] == "no-cache"


def test_password_reset_request_does_not_accept_caller_supplied_password():
    with pytest.raises(ValidationError):
        UserPasswordReset(password="admin123")


# --------------------------------------------------------------------------- #
# User creation
# --------------------------------------------------------------------------- #
def test_create_defaults_to_the_least_privileged_role():
    assert UserCreate(username="u1", password=STRONG).role == UserRole.VIEWER.value


def test_cannot_create_a_user_above_your_own_level(db):
    _role_with(db, "team_lead", "user:create")
    lead = _user(db, "lead", "team_lead")

    with pytest.raises(AppException) as exc:
        run(users_api.create_user(
            UserCreate(username="newadmin", password=STRONG, role=UserRole.ADMIN.value), db, lead
        ))
    assert exc.value.status_code == 403


def test_admin_can_create_an_admin(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    result = run(users_api.create_user(
        UserCreate(username="admin_new", password=STRONG, role=UserRole.ADMIN.value), db, admin
    ))
    assert result["data"]["role"] == UserRole.ADMIN.value


def test_create_rejects_weak_passwords_and_bad_usernames():
    with pytest.raises(ValidationError):
        UserCreate(username="ok_user", password="123456")
    with pytest.raises(ValidationError):
        UserCreate(username="bad user!", password=STRONG)


def test_duplicate_username_is_rejected(db):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    _user(db, "taken", UserRole.VIEWER.value)

    with pytest.raises(AppException) as exc:
        run(users_api.create_user(UserCreate(username="taken", password=STRONG), db, admin))
    assert exc.value.status_code == 409


# --------------------------------------------------------------------------- #
# Deletion
# --------------------------------------------------------------------------- #
def test_cannot_delete_a_more_privileged_user(db):
    _role_with(db, "helpdesk", "user:delete")
    helpdesk = _user(db, "helpdesk_user", "helpdesk")
    admin = _user(db, "admin", UserRole.ADMIN.value)

    with pytest.raises(AppException) as exc:
        run(users_api.delete_user(admin.id, db, helpdesk))
    assert exc.value.status_code == 403


def test_delete_revokes_the_deleted_users_sessions(db, captured_revocations):
    admin = _user(db, "admin", UserRole.ADMIN.value)
    target = _user(db, "target", UserRole.VIEWER.value)
    target_id = target.id

    run(users_api.delete_user(target_id, db, admin))
    assert captured_revocations == [target_id]
