"""Site-wide read access, still subject to domain and object scopes."""

from app.core.exceptions import PermissionDeniedError


SITE_VIEWER = 'site_viewer'
SITE_VIEWER_NAME = '全站只读'
SITE_VIEWER_DESCRIPTION = '浏览业务、成本、审计与系统目录，保留资源范围限制，禁止业务写入及配置'
SITE_VIEWER_CODES = frozenset({
    'dashboard:view', 'resource:read', 'cloud_resource:view', 'cloud_resource:cost',
    'app:read', 'pipeline:read', 'release:read',
    'finops:overview', 'finops:cost_read', 'finops:recommendation_read',
    'k8s:read', 'k8s:logs', 'k8s:exec_audit',
    'monitor:view', 'alert:view', 'sla:view', 'log:view', 'audit:read',
    'automation:view', 'automation_job:view', 'automation_execution:view',
    'automation_schedule:view', 'automation_script:view', 'automation_template:view',
    'ops:read', 'ops:audit:read', 'knowledge:read',
    'user:read', 'role:read', 'dict:read',
})
_LEGACY_PAIRS = {
    'app:read': ('application', 'read'),
    'ops:audit:read': ('ops', 'audit_read'),
}
_POST_ROUTES = frozenset({
    '/auth/refresh', '/auth/logout', '/auth/change-password', '/users/me/change-password',
    '/monitoring/prometheus/query', '/monitoring/prometheus/query-range',
    '/knowledge/documents/{did}/visit',
})


def is_site_view_permission(permission) -> bool:
    if permission.code not in SITE_VIEWER_CODES:
        return False
    expected = _LEGACY_PAIRS.get(permission.code, tuple(permission.code.split(':', 1)))
    return (permission.resource, permission.action) == expected


def enforce_site_view_request(role: str, method: str, route_path: str, prefix: str) -> None:
    if role != SITE_VIEWER or method in {'GET', 'HEAD', 'OPTIONS'}:
        return
    if method == 'POST' and route_path.startswith(prefix + '/') and route_path[len(prefix):] in _POST_ROUTES:
        return
    raise PermissionDeniedError('全站只读账号无法修改业务数据或配置')
