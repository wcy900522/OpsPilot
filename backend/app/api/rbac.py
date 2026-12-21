"""RBAC API endpoints."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.models.user import User
from app.services.rbac_service import RBACService
from app.core.exceptions import AppException
from app.core.audit_change import record_audit_change
from app.schemas.rbac import PermissionCreate, RoleCreate, RolePermissionSet, RoleUpdate

router = APIRouter(prefix="/roles", tags=["权限管理"])


def _audit_role_snapshot(role) -> dict:
    return {
        "id": role.id,
        "name": role.name,
        "code": role.code,
        "description_configured": bool(role.description),
        "is_builtin": role.is_builtin,
        "permission_ids": sorted(permission.id for permission in role.permissions),
    }


def _audit_permission_snapshot(permission) -> dict:
    return {
        "id": permission.id,
        "name": permission.name,
        "code": permission.code,
        "resource": permission.resource,
        "action": permission.action,
        "scope": permission.scope,
    }


@router.get("/", summary="角色列表")
def list_roles(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "read")),
):
    """Get all roles."""
    roles = RBACService.list_roles(db)
    return {
        "code": 0,
        "message": "ok",
        "data": [
            {
                "id": role.id,
                "name": role.name,
                "code": role.code,
                "description": role.description,
                "is_builtin": role.is_builtin,
                "created_at": role.created_at.isoformat() if role.created_at else None,
            }
            for role in roles
        ],
    }


@router.post("/", summary="创建角色")
def create_role(
    body: RoleCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "manage", min_role="admin")),
):
    """Create a new role."""
    role = RBACService.create_role(
        db=db,
        name=body.name,
        code=body.code,
        description=body.description,
    )
    record_audit_change(
        request, entity="role", entity_id=role.id, before=None, after=_audit_role_snapshot(role)
    )
    return {
        "code": 0,
        "message": "创建成功",
        "data": {"id": role.id, "name": role.name, "code": role.code},
    }


@router.get("/{role_id}", summary="角色详情")
def get_role(
    role_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "read")),
):
    """Get role details."""
    role = RBACService.get_role(db, role_id)
    if not role:
        raise AppException("角色不存在", status_code=404)

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "id": role.id,
            "name": role.name,
            "code": role.code,
            "description": role.description,
            "is_builtin": role.is_builtin,
            "permissions": [
                {"id": p.id, "name": p.name, "code": p.code}
                for p in role.permissions
            ],
        },
    }


@router.put("/{role_id}", summary="编辑角色")
def update_role(
    role_id: int,
    body: RoleUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "manage", min_role="admin")),
):
    """Update role."""
    existing = RBACService.get_role(db, role_id)
    if not existing:
        raise AppException("角色不存在", status_code=404)
    before = _audit_role_snapshot(existing)
    role = RBACService.update_role(
        db=db,
        role_id=role_id,
        **body.model_dump(exclude_unset=True),
    )
    record_audit_change(request, entity="role", entity_id=role.id, before=before, after=_audit_role_snapshot(role))
    return {
        "code": 0,
        "message": "更新成功",
        "data": {"id": role.id, "name": role.name, "code": role.code},
    }


@router.delete("/{role_id}", summary="删除角色")
def delete_role(
    role_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "manage", min_role="admin")),
):
    """Delete role."""
    role = RBACService.get_role(db, role_id)
    if not role:
        raise AppException("角色不存在", status_code=404)
    before = _audit_role_snapshot(role)
    RBACService.delete_role(db, role_id)
    record_audit_change(request, entity="role", entity_id=role_id, before=before, after={"deleted": True})
    return {
        "code": 0,
        "message": "删除成功",
        "data": None,
    }


@router.get("/{role_id}/permissions", summary="角色权限ID列表")
def get_role_permissions(
    role_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "read")),
):
    role = RBACService.get_role(db, role_id)
    if not role:
        raise AppException("角色不存在", status_code=404)
    return {"code": 0, "message": "ok", "data": [permission.id for permission in role.permissions]}


@router.put("/{role_id}/permissions", summary="批量设置角色权限")
def set_role_permissions(
    role_id: int,
    body: RolePermissionSet,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "manage", min_role="admin")),
):
    existing = RBACService.get_role(db, role_id)
    if not existing:
        raise AppException("角色不存在", status_code=404)
    before = _audit_role_snapshot(existing)
    role = RBACService.set_role_permissions(db, role_id, body.permission_ids)
    record_audit_change(request, entity="role", entity_id=role.id, before=before, after=_audit_role_snapshot(role))
    return {
        "code": 0,
        "message": "权限已更新",
        "data": {
            "id": role.id,
            "permission_ids": [permission.id for permission in role.permissions],
        },
    }


@router.post("/{role_id}/permissions/{permission_id}", summary="分配权限给角色")
def assign_permission(
    role_id: int,
    permission_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "manage", min_role="admin")),
):
    """Assign permission to role."""
    try:
        existing = RBACService.get_role(db, role_id)
        if not existing:
            raise AppException("角色不存在", status_code=404)
        before = _audit_role_snapshot(existing)
        role = RBACService.assign_permission_to_role(db, role_id, permission_id)
        record_audit_change(request, entity="role", entity_id=role.id, before=before, after=_audit_role_snapshot(role))
        return {
            "code": 0,
            "message": "分配成功",
            "data": {"id": role.id},
        }
    except AppException as e:
        raise e


@router.delete("/{role_id}/permissions/{permission_id}", summary="取消权限")
def remove_permission(
    role_id: int,
    permission_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "manage", min_role="admin")),
):
    """Remove permission from role."""
    try:
        existing = RBACService.get_role(db, role_id)
        if not existing:
            raise AppException("角色不存在", status_code=404)
        before = _audit_role_snapshot(existing)
        role = RBACService.remove_permission_from_role(db, role_id, permission_id)
        record_audit_change(request, entity="role", entity_id=role.id, before=before, after=_audit_role_snapshot(role))
        return {
            "code": 0,
            "message": "取消成功",
            "data": {"id": role.id},
        }
    except AppException as e:
        raise e


# Permissions router
permissions_router = APIRouter(prefix="/permissions", tags=["权限管理"])


@permissions_router.get("/", summary="权限列表")
def list_permissions(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("role", "read")),
):
    """Get all permissions."""
    perms = RBACService.list_permissions(db)
    return {
        "code": 0,
        "message": "ok",
        "data": [
            {
                "id": perm.id,
                "name": perm.name,
                "code": perm.code,
                "resource": perm.resource,
                "action": perm.action,
                "scope": perm.scope,
                "description": perm.description,
            }
            for perm in perms
        ],
    }


@permissions_router.post("/", summary="创建权限")
def create_permission(
    body: PermissionCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("rbac", "manage", min_role="admin")),
):
    """Create a new permission."""
    perm = RBACService.create_permission(
        db=db,
        name=body.name,
        code=body.code,
        resource=body.resource,
        action=body.action,
        scope=body.scope,
        description=body.description,
    )
    record_audit_change(
        request, entity="permission", entity_id=perm.id, before=None, after=_audit_permission_snapshot(perm)
    )
    return {
        "code": 0,
        "message": "创建成功",
        "data": {"id": perm.id, "name": perm.name, "code": perm.code},
    }
