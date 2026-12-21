from unittest.mock import Mock

import pytest

from app.core.exceptions import AppException, PermissionDeniedError
from app.core.site_viewer import (
    SITE_VIEWER, SITE_VIEWER_CODES, enforce_site_view_request, is_site_view_permission,
)
from app.database.init_default_data import DEFAULT_PERMISSIONS, ROLE_PERMISSIONS
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.services.rbac_service import RBACService


def test_site_viewer_catalog():
    catalog = {code: Permission(code=code, resource=resource, action=action)
               for code, name, resource, action, scope in DEFAULT_PERMISSIONS}
    assert set(ROLE_PERMISSIONS[SITE_VIEWER]) == SITE_VIEWER_CODES
    assert set(ROLE_PERMISSIONS['viewer']) <= SITE_VIEWER_CODES
    assert all(is_site_view_permission(catalog[code]) for code in SITE_VIEWER_CODES)
    assert {catalog[code].action for code in SITE_VIEWER_CODES} <= {
        'read', 'view', 'cost', 'overview', 'cost_read', 'recommendation_read',
        'audit_read', 'logs', 'exec_audit',
    }
    assert not is_site_view_permission(Permission(code='app:read', resource='application', action='update'))
    assert not is_site_view_permission(Permission(code='future:read', resource='future', action='read'))


@pytest.mark.parametrize('method', ['PUT', 'POST', 'PATCH', 'DELETE'])
def test_site_viewer_business_write_policy(method):
    with pytest.raises(PermissionDeniedError):
        enforce_site_view_request(SITE_VIEWER, method, '/api/knowledge/spaces', '/api')
    enforce_site_view_request('operator', method, '/api/knowledge/spaces', '/api')


@pytest.mark.parametrize('path', [
    '/auth/change-password', '/auth/logout', '/auth/refresh', '/users/me/change-password',
    '/knowledge/documents/{did}/visit', '/monitoring/prometheus/query', '/monitoring/prometheus/query-range',
])
def test_site_viewer_post_exceptions(path):
    enforce_site_view_request(SITE_VIEWER, 'POST', '/api' + path, '/api')
    with pytest.raises(PermissionDeniedError):
        enforce_site_view_request(SITE_VIEWER, 'DELETE', '/api' + path, '/api')


def test_site_viewer_effective_grants():
    database = Mock()
    user = User(id=1, role=SITE_VIEWER, is_active=True)
    database.get.return_value = user
    database.scalar.return_value = Role(code=SITE_VIEWER, is_builtin=True, permissions=[
        Permission(code='app:read', resource='application', action='read'),
        Permission(code='role:manage', resource='role', action='manage'),
        Permission(code='user:read', resource='user', action='update'),
    ])
    assert RBACService.get_user_permission_codes(database, user) == ['app:read']
    assert RBACService.check_permission(database, user.id, 'app', 'read')
    assert not RBACService.check_permission(database, user.id, 'role', 'manage')
    assert not RBACService.check_permission(database, user.id, 'user', 'update')
    user.is_active = False
    assert not RBACService.get_user_permission_codes(database, user)
    assert not RBACService.check_permission(database, user.id, 'app', 'read')


def test_site_viewer_is_managed_by_platform():
    database = Mock()
    database.scalar.return_value = Role(id=1, code=SITE_VIEWER, is_builtin=True)
    with pytest.raises(PermissionDeniedError):
        RBACService.assign_permission_to_role(database, 1, 2)
    with pytest.raises(PermissionDeniedError):
        RBACService.remove_permission_from_role(database, 1, 2)
    with pytest.raises(AppException):
        RBACService.set_role_permissions(database, 1, [])
    database.commit.assert_not_called()


@pytest.mark.parametrize('permission', ['admin', 'execute', 'connect', 'upload'])
def test_site_viewer_resource_action_ceiling(permission):
    user = User(id=1, role=SITE_VIEWER, is_active=True)
    database = Mock()
    assert not RBACService.check_resource_access(database, user, 1, permission)
    assert RBACService.filter_accessible_resources(database, user, [1], permission) == set()
    assert RBACService.accessible_resource_ids(database, user, permission) == set()
    assert not database.mock_calls
