"""Database initialization with default roles, permissions and their bindings.

Fully idempotent: safe to run on a fresh database or an already-seeded one.
Each role/permission is created only if missing, and role→permission bindings
are re-applied every run so newly added permissions (e.g. system management)
land on existing installations without a manual migration.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Role, Permission


DEFAULT_ROLES = [
    ("超级管理员", "admin", "系统管理员，拥有所有权限"),
    ("运维管理员", "operator", "运维人员，可以管理资源和发布"),
    ("开发人员", "developer", "开发人员，可以查看资源和提交发布"),
    ("访客", "viewer", "只读用户"),
]

# (code, name, resource, action, scope)
DEFAULT_PERMISSIONS = [
    # Application permissions
    ("app:create", "应用:创建", "application", "create", "api"),
    ("app:read", "应用:读取", "application", "read", "api"),
    ("app:update", "应用:编辑", "application", "update", "api"),
    ("app:delete", "应用:删除", "application", "delete", "api"),
    # Pipeline permissions
    ("pipeline:create", "流水线:创建", "pipeline", "create", "api"),
    ("pipeline:read", "流水线:读取", "pipeline", "read", "api"),
    ("pipeline:execute", "流水线:执行", "pipeline", "execute", "api"),
    ("pipeline:delete", "流水线:删除", "pipeline", "delete", "api"),
    # Release permissions
    ("release:create", "发布:创建", "release", "create", "api"),
    ("release:read", "发布:读取", "release", "read", "api"),
    ("release:execute", "发布:执行", "release", "execute", "api"),
    ("release:approve", "发布:批准", "release", "approve", "api"),
    ("release:reject", "发布:拒绝", "release", "reject", "api"),
    # Resource permissions
    ("resource:read", "资源:读取", "resource", "read", "api"),
    ("resource:sync", "资源:同步", "resource", "sync", "api"),
    # RBAC permissions
    ("rbac:manage", "权限管理", "rbac", "manage", "api"),
    # System management permissions
    ("user:read", "用户:读取", "user", "read", "api"),
    ("user:create", "用户:创建", "user", "create", "api"),
    ("user:update", "用户:编辑", "user", "update", "api"),
    ("user:delete", "用户:删除", "user", "delete", "api"),
    ("role:read", "角色:读取", "role", "read", "api"),
    ("role:manage", "角色:管理", "role", "manage", "api"),
    ("dict:read", "字典:读取", "dict", "read", "api"),
    ("dict:manage", "字典:管理", "dict", "manage", "api"),
    ("audit:read", "审计日志:读取", "audit", "read", "api"),
    # Operations center permissions
    ("ops:read", "运维:读取", "ops", "read", "api"),
    ("ops:credential:manage", "运维:凭据管理", "ops", "credential_manage", "api"),
    ("ops:terminal:connect", "运维:SSH终端连接", "ops", "terminal_connect", "api"),
    ("ops:file:manage", "运维:文件管理", "ops", "file_manage", "api"),
    ("ops:windows:manage", "运维:Windows管理", "ops", "windows_manage", "api"),
    ("ops:session:manage", "运维:会话管理", "ops", "session_manage", "api"),
    ("ops:audit:read", "运维:审计读取", "ops", "audit_read", "api"),
]

# Role → granted permission codes. ``admin`` implicitly gets everything.
ROLE_PERMISSIONS = {
    "operator": [
        "app:create", "app:read", "app:update", "app:delete",
        "pipeline:create", "pipeline:read", "pipeline:execute", "pipeline:delete",
        "release:create", "release:read", "release:execute", "release:approve", "release:reject",
        "resource:read", "resource:sync",
        "user:read", "role:read", "dict:read", "dict:manage", "audit:read",
        "ops:read", "ops:credential:manage", "ops:terminal:connect", "ops:file:manage",
        "ops:windows:manage", "ops:session:manage", "ops:audit:read",
    ],
    "developer": [
        "app:read",
        "pipeline:read",
        "release:create", "release:read",
        "resource:read",
    ],
    "viewer": [
        "app:read",
        "pipeline:read",
        "release:read",
        "resource:read",
    ],
}


def _get_or_create_role(db: Session, name: str, code: str, description: str) -> Role:
    role = db.scalar(select(Role).where(Role.code == code))
    if role is None:
        role = Role(name=name, code=code, description=description, is_builtin=True)
        db.add(role)
        db.flush()
    return role


def _get_or_create_permission(
    db: Session, code: str, name: str, resource: str, action: str, scope: str
) -> Permission:
    perm = db.scalar(select(Permission).where(Permission.code == code))
    if perm is None:
        perm = Permission(
            code=code, name=name, resource=resource, action=action, scope=scope
        )
        db.add(perm)
        db.flush()
    return perm


def init_default_roles_and_permissions(db: Session) -> None:
    """Create (or top up) the default RBAC roles, permissions and bindings."""
    roles = {
        code: _get_or_create_role(db, name, code, description)
        for name, code, description in DEFAULT_ROLES
    }
    permissions = {
        code: _get_or_create_permission(db, code, name, resource, action, scope)
        for code, name, resource, action, scope in DEFAULT_PERMISSIONS
    }

    # Admin gets everything.
    admin = roles["admin"]
    for perm in permissions.values():
        if perm not in admin.permissions:
            admin.permissions.append(perm)

    # Other built-in roles get their curated subset (additive, never revokes
    # permissions an operator may have granted manually).
    for role_code, perm_codes in ROLE_PERMISSIONS.items():
        role = roles.get(role_code)
        if role is None:
            continue
        for code in perm_codes:
            perm = permissions.get(code)
            if perm is not None and perm not in role.permissions:
                role.permissions.append(perm)

    db.commit()
