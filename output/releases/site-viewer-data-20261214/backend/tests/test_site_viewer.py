from datetime import datetime, timezone
from unittest.mock import MagicMock, Mock

import pytest

from app.core.exceptions import AppException, PermissionDeniedError
from app.core.site_viewer import (
    SITE_VIEWER, SITE_VIEWER_CODES, enforce_site_view_request, is_site_view_permission,
)
from app.database.init_default_data import DEFAULT_PERMISSIONS, ROLE_PERMISSIONS
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.api import accounts, cloud_product_catalog, cloud_resource_center, dashboard, sync_tasks
from app.api.deps import require_permission
from app.services import account_service, sync_task_service
from app.services.finops_service import FinOpsService
from app.services.kubernetes_access_service import KubernetesAccessService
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


def _route_guard(router, path):
    route = next(route for route in router.routes if route.path == path and 'GET' in route.methods)
    return next(
        dependency.call for dependency in route.dependant.dependencies
        if getattr(dependency.call, "rbac", None) is not None
    )


def test_site_viewer_can_read_account_and_sync_summaries_only(monkeypatch):
    guards = []
    for router, path in ((accounts.router, "/accounts"), (sync_tasks.router, "/sync-tasks")):
        guard = _route_guard(router, path)
        guards.append(guard)
        assert guard.rbac == {
            "resource": "cloud_resource",
            "action": "view",
            "min_role": "admin",
            "allow_site_viewer": True,
        }

    monkeypatch.setattr(RBACService, "check_permission", lambda *_args: True)
    assert guards[0](user=User(id=1, role=SITE_VIEWER, is_active=True), db=Mock())
    assert guards[1](user=User(id=1, role=SITE_VIEWER, is_active=True), db=Mock())
    with pytest.raises(PermissionDeniedError):
        guards[0](user=User(id=2, role="viewer", is_active=True), db=Mock())
    with pytest.raises(PermissionDeniedError):
        guards[1](user=User(id=2, role="viewer", is_active=True), db=Mock())


def test_account_summary_contains_safe_inventory_and_latest_sync_metadata():
    now = datetime.now(timezone.utc)
    db = Mock()
    inventory_result = Mock()
    inventory_result.all.return_value = [(4, 12)]
    account_result = Mock()
    account_result.mappings.return_value.all.return_value = [{
        "id": 4, "name": "生产账号", "cloud_type": "aliyun", "status": "active",
        "created_at": now, "updated_at": now,
    }]
    sync_result = Mock()
    sync_result.mappings.return_value = [{
        "account_id": 4, "status": "partial", "start_time": now, "resource_count": 9,
    }]
    db.execute.side_effect = [inventory_result, account_result, sync_result]

    rows = account_service.list_account_summaries(db)

    assert len(rows) == 1
    assert rows[0].resource_count == 12
    assert rows[0].last_sync_status == "partial"
    assert rows[0].last_sync_time == now
    assert rows[0].last_sync_resource_count == 9
    assert rows[0].access_key_masked == ""
    assert rows[0].provider_config is None
    selected_fields = {column.key for column in db.execute.call_args_list[1].args[0].selected_columns}
    assert not selected_fields.intersection({"access_key", "secret_key", "remark", "provider_config"})
    sync_fields = {column.key for column in db.execute.call_args_list[2].args[0].selected_columns}
    assert "error_message" not in sync_fields


def test_site_viewer_sync_summary_does_not_select_error_details():
    now = datetime.now(timezone.utc)
    db = Mock()
    total_result = Mock()
    total_result.scalar_one.return_value = 1
    rows_result = Mock()
    rows_result.mappings.return_value = [{
        "id": 3, "account_id": 4, "trigger_type": "scheduled", "status": "failed",
        "start_time": now, "end_time": now, "resource_count": 0,
        "success_count": 0, "failed_count": 1, "account_name": "生产账号",
        "cloud_type": "aliyun",
    }]
    db.execute.side_effect = [total_result, rows_result]

    page = sync_task_service.list_sync_tasks(db, summary_only=True)

    assert page.total == 1
    assert page.items[0].error_message is None
    selected_fields = {column.key for column in db.execute.call_args_list[1].args[0].selected_columns}
    assert "error_message" not in selected_fields


def test_site_viewer_global_inventory_preserves_audit_scope():
    database = Mock()
    database.scalar.return_value = None
    database.scalars.return_value = MagicMock()
    database.scalars.return_value.all.return_value = []
    user = User(id=1, role=SITE_VIEWER, is_active=True)
    assert RBACService.accessible_resource_ids(database, user, 'view') is None
    assert RBACService.filter_accessible_resources(database, user, [1, 2], 'view') == {1, 2}
    assert RBACService.check_resource_access(database, user, 2, 'view')
    assert RBACService.accessible_resource_ids(database, user, 'audit') == set()
    assert not RBACService.check_resource_access(database, user, 2, 'audit')
    assert FinOpsService.data_scope(database, user_id=user.id, role=user.role) == (None, None)
    assert KubernetesAccessService.inventory_cluster_ids(database, user) is None
    with pytest.raises(PermissionDeniedError):
        KubernetesAccessService.require_cluster(database, user, 1, namespace='default')
    user.is_active = False
    assert KubernetesAccessService.inventory_cluster_ids(database, user) == set()
    assert RBACService.accessible_resource_ids(database, user, 'view') == set()


def test_viewer_retains_owner_and_grant_filters():
    database = Mock()
    database.scalar.return_value = None
    database.scalars.return_value = MagicMock()
    database.scalars.return_value.all.return_value = []
    database.execute.return_value.scalars.return_value.all.return_value = []
    user = User(id=2, role='viewer', is_active=True)
    assert FinOpsService.data_scope(database, user_id=user.id, role=user.role) == (set(), set())
    assert KubernetesAccessService.inventory_cluster_ids(database, user) == set()
    assert RBACService.accessible_resource_ids(database, user, 'view') == set()


def test_inventory_exception_is_read_only(monkeypatch):
    with pytest.raises(ValueError):
        require_permission('cloud_provider', 'manage', min_role='admin', allow_site_viewer=True)
    monkeypatch.setattr(RBACService, 'check_permission', lambda *_args: True)
    for module in (accounts, sync_tasks, dashboard, cloud_resource_center, cloud_product_catalog):
        for route in module.router.routes:
            for dependency in route.dependant.dependencies:
                guard = dependency.call
                policy = getattr(guard, 'rbac', {})
                if policy.get('allow_site_viewer'):
                    assert route.methods == {'GET'}
                    assert guard(user=User(id=1, role=SITE_VIEWER, is_active=True), db=Mock())
                    assert guard(user=User(id=2, role='admin', is_active=True), db=Mock())
                    with pytest.raises(PermissionDeniedError):
                        guard(user=User(id=3, role='operator', is_active=True), db=Mock())
                elif policy.get('min_role') == 'admin':
                    with pytest.raises(PermissionDeniedError):
                        guard(user=User(id=1, role=SITE_VIEWER, is_active=True), db=Mock())
