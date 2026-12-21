"""Database initialization with default roles, permissions and their bindings.

Fully idempotent: safe to run on a fresh database or an already-seeded one.
Each role/permission is created only if missing, and role→permission bindings
are re-applied every run so newly added permissions (e.g. system management)
land on existing installations without a manual migration.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Role, Permission
from app.core.site_viewer import (
    SITE_VIEWER, SITE_VIEWER_CODES, SITE_VIEWER_DESCRIPTION, SITE_VIEWER_NAME,
    is_site_view_permission,
)


DEFAULT_ROLES = [
    ("超级管理员", "admin", "系统管理员，拥有所有权限"),
    ("运维管理员", "operator", "运维人员，可以管理资源和发布"),
    ("开发人员", "developer", "开发人员，可以查看资源和提交发布"),
    ("访客", "viewer", "只读用户"),
    (SITE_VIEWER_NAME, SITE_VIEWER, SITE_VIEWER_DESCRIPTION),
]

# (code, name, resource, action, scope)
DEFAULT_PERMISSIONS = [
    ("knowledge:read", "知识:读取", "knowledge", "read", "api"),
    ("knowledge:space_create", "知识:创建空间", "knowledge", "space_create", "api"),
    ("knowledge:write", "知识:编辑", "knowledge", "write", "api"),
    ("knowledge:publish", "知识:发布", "knowledge", "publish", "api"),
    ("knowledge:manage", "知识:管理", "knowledge", "manage", "api"),
    ("knowledge:purge", "知识:永久删除", "knowledge", "purge", "api"),
    ("knowledge:template_manage", "知识:模板管理", "knowledge", "template_manage", "api"),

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
    # Kubernetes center permissions
    ("k8s:read", "Kubernetes:读取实时资源", "k8s", "read", "api"),
    ("k8s:manage", "Kubernetes:管理资源", "k8s", "manage", "api"),
    ("k8s:logs", "Kubernetes:读取Pod日志", "k8s", "logs", "api"),
    ("k8s:exec", "Kubernetes:Pod终端", "k8s", "exec", "api"),
    ("k8s:secret_reveal", "Kubernetes:查看Secret内容", "k8s", "secret_reveal", "api"),
    ("k8s:sync", "Kubernetes:资源发现同步", "k8s", "sync", "api"),
    # RBAC permissions
    ("rbac:manage", "权限管理", "rbac", "manage", "api"),
    # System management permissions
    ("user:read", "用户:读取", "user", "read", "api"),
    ("user:create", "用户:创建", "user", "create", "api"),
    ("user:update", "用户:编辑", "user", "update", "api"),
    ("user:disable", "用户:启停", "user", "disable", "api"),
    ("user:assign_role", "用户:分配角色", "user", "assign_role", "api"),
    ("user:reset_password", "用户:重置密码", "user", "reset_password", "api"),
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
    # Monitoring center permissions
    ("monitor:view", "监控:查看", "monitor", "view", "api"),
    ("monitor:edit", "监控:编辑", "monitor", "edit", "api"),
    ("alert:view", "告警:查看", "alert", "view", "api"),
    ("alert:manage", "告警:管理", "alert", "manage", "api"),
    ("dashboard:view", "监控Dashboard:查看", "dashboard", "view", "api"),
    ("dashboard:manage", "监控Dashboard:管理", "dashboard", "manage", "api"),
    ("prometheus:manage", "Prometheus:管理", "prometheus", "manage", "api"),
    ("alertmanager:manage", "AlertManager:管理", "alertmanager", "manage", "api"),
    ("notification:manage", "通知渠道:管理", "notification", "manage", "api"),
    ("sla:view", "SLA:查看", "sla", "view", "api"),
    # Log center permissions
    ("log:view", "日志:查看", "log", "view", "api"),
    ("log:manage", "日志:管理", "log", "manage", "api"),
    ("log_provider:manage", "日志Provider:管理", "log_provider", "manage", "api"),
    ("log_archive:manage", "日志归档:管理", "log_archive", "manage", "api"),
    # Automation center permissions
    ("automation:view", "自动化:查看", "automation", "view", "api"),
    ("automation_script:view", "自动化脚本:查看", "automation_script", "view", "api"),
    ("automation_script:edit", "自动化脚本:编辑", "automation_script", "edit", "api"),
    ("automation_script:delete", "自动化脚本:删除", "automation_script", "delete", "api"),
    ("automation_job:view", "自动化作业:查看", "automation_job", "view", "api"),
    ("automation_job:edit", "自动化作业:编辑", "automation_job", "edit", "api"),
    ("automation_job:delete", "自动化作业:删除", "automation_job", "delete", "api"),
    ("automation_execution:view", "自动化执行:查看", "automation_execution", "view", "api"),
    ("automation_execution:execute", "自动化执行:执行", "automation_execution", "execute", "api"),
    ("automation_approval:manage", "自动化审批:管理", "automation_approval", "manage", "api"),
    ("automation_template:view", "自动化模板:查看", "automation_template", "view", "api"),
    ("automation_template:edit", "自动化模板:编辑", "automation_template", "edit", "api"),
    ("automation_schedule:view", "自动化调度:查看", "automation_schedule", "view", "api"),
    ("automation_schedule:edit", "自动化调度:编辑", "automation_schedule", "edit", "api"),
    ("automation_schedule:delete", "自动化调度:删除", "automation_schedule", "delete", "api"),
    # Cloud Resource Center permissions
    ("cloud_resource:view", "云资源:查看", "cloud_resource", "view", "api"),
    ("cloud_resource:create", "云资源:创建", "cloud_resource", "create", "api"),
    ("cloud_resource:update", "云资源:修改", "cloud_resource", "update", "api"),
    ("cloud_resource:delete", "云资源:删除", "cloud_resource", "delete", "api"),
    ("cloud_resource:lifecycle", "云资源:生命周期", "cloud_resource", "lifecycle", "api"),
    ("cloud_resource:batch", "云资源:批量操作", "cloud_resource", "batch", "api"),
    ("cloud_resource:tag", "云资源:标签管理", "cloud_resource", "tag", "api"),
    ("cloud_resource:cost", "云资源:成本查看", "cloud_resource", "cost", "api"),
    ("cloud_provider:manage", "云Provider:管理", "cloud_provider", "manage", "api"),
    ("cloud_task:manage", "云资源任务:管理", "cloud_task", "manage", "api"),
    # Cloud cost governance permissions
    ("finops:overview", "云成本治理:经营驾驶舱", "finops", "overview", "api"),
    ("finops:cost_read", "云成本治理:成本查看", "finops", "cost_read", "api"),
    ("finops:cost_export", "云成本治理:账单导出", "finops", "cost_export", "api"),
    ("finops:cost_sync", "云成本治理:账单同步", "finops", "cost_sync", "api"),
    ("finops:metrics_sync", "云成本治理:资源指标同步", "finops", "metrics_sync", "api"),
    ("finops:allocation_manage", "云成本治理:分摊管理", "finops", "allocation_manage", "api"),
    ("finops:recommendation_read", "云成本治理:优化建议查看", "finops", "recommendation_read", "api"),
    ("finops:recommendation_manage", "云成本治理:优化建议生成与验证", "finops", "recommendation_manage", "api"),
    ("finops:recommendation_approve", "云成本治理:优化建议审批", "finops", "recommendation_approve", "api"),
    ("finops:recommendation_execute", "云成本治理:优化建议执行登记", "finops", "recommendation_execute", "api"),
    ("finops:budget_manage", "云成本治理:预算管理", "finops", "budget_manage", "api"),
    ("finops:governance_manage", "云成本治理:治理配置", "finops", "governance_manage", "api"),
    ("k8s:scope_manage", "Kubernetes:访问范围管理", "k8s", "scope_manage", "api"),
    ("k8s:exec_audit", "Kubernetes:终端审计", "k8s", "exec_audit", "api"),
]

# Role → granted permission codes. ``admin`` implicitly gets everything.
ROLE_PERMISSIONS = {
    SITE_VIEWER: sorted(SITE_VIEWER_CODES),
    "operator": [
        "knowledge:read", "knowledge:space_create", "knowledge:write", "knowledge:publish", "knowledge:manage",
        "app:create", "app:read", "app:update", "app:delete",
        "pipeline:create", "pipeline:read", "pipeline:execute", "pipeline:delete",
        "release:create", "release:read", "release:execute", "release:approve", "release:reject",
        "resource:read", "resource:sync",
        "k8s:read", "k8s:manage", "k8s:logs", "k8s:exec", "k8s:sync",
        "user:read", "role:read", "dict:read", "dict:manage", "audit:read",
        "ops:read", "ops:credential:manage", "ops:terminal:connect", "ops:file:manage",
        "ops:windows:manage", "ops:session:manage", "ops:audit:read",
        "monitor:view", "monitor:edit",
        "alert:view", "alert:manage",
        "dashboard:view", "dashboard:manage",
        "prometheus:manage", "alertmanager:manage",
        "notification:manage", "sla:view",
        "log:view", "log:manage", "log_provider:manage", "log_archive:manage",
        "automation:view",
        "automation_script:view", "automation_script:edit", "automation_script:delete",
        "automation_job:view", "automation_job:edit", "automation_job:delete",
        "automation_execution:view", "automation_execution:execute",
        "automation_approval:manage",
        "automation_template:view", "automation_template:edit",
        "automation_schedule:view", "automation_schedule:edit", "automation_schedule:delete",
        "cloud_resource:view", "cloud_resource:create", "cloud_resource:update",
        "cloud_resource:delete", "cloud_resource:lifecycle", "cloud_resource:batch",
        "cloud_resource:tag", "cloud_resource:cost",
        "cloud_provider:manage", "cloud_task:manage",
        "finops:overview", "finops:cost_read", "finops:cost_sync", "finops:metrics_sync", "finops:allocation_manage",
        "finops:recommendation_read", "finops:recommendation_manage", "finops:recommendation_approve", "finops:recommendation_execute", "finops:budget_manage", "finops:governance_manage",
    ],
    "developer": [
        "knowledge:read", "knowledge:write",
        "app:read",
        "pipeline:read",
        "release:create", "release:read",
        "resource:read",
        "k8s:read", "k8s:logs",
        "finops:overview", "finops:cost_read", "finops:recommendation_read",
        "monitor:view", "alert:view", "dashboard:view", "sla:view",
        "log:view",
        "automation:view", "automation_script:view", "automation_job:view",
        "automation_execution:view", "automation_template:view",
        "automation_schedule:view",
        "cloud_resource:view", "cloud_resource:tag",
    ],
    "viewer": [
        "knowledge:read",
        "app:read",
        "pipeline:read",
        "release:read",
        "resource:read",
        "k8s:read",
        "monitor:view", "alert:view", "dashboard:view", "sla:view",
        "log:view",
        "automation:view", "automation_script:view", "automation_job:view",
        "automation_execution:view", "automation_template:view",
        "automation_schedule:view",
        "cloud_resource:view",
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
    from app.services.knowledge.seed import seed_templates
    seed_templates(db)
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
        if role_code == SITE_VIEWER:
            if not role.is_builtin or role.name != SITE_VIEWER_NAME:
                raise ValueError('全站只读角色标识已被占用，请先核对角色')
            grants = [permissions[code] for code in perm_codes]
            if not all(is_site_view_permission(grant) for grant in grants):
                raise ValueError('全站只读权限定义与目录不一致')
            role.permissions = grants
            continue
        for code in perm_codes:
            perm = permissions.get(code)
            if perm is not None and perm not in role.permissions:
                role.permissions.append(perm)

    db.commit()
