"""RBAC (Role-Based Access Control) service."""
from typing import Optional, List
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.enums import UserRole
from app.models.role import Role
from app.models.permission import Permission
from app.models.user import User
from app.core.exceptions import AppException, PermissionDeniedError


class RBACService:
    """Service for RBAC management."""

    # Role operations
    @staticmethod
    def create_role(
        db: Session,
        name: str,
        code: str,
        description: Optional[str] = None,
        is_builtin: bool = False,
    ) -> Role:
        """Create a new role."""
        name = (name or "").strip()
        code = (code or "").strip()
        if not name or not code:
            raise AppException("角色名称和编码不能为空", status_code=400)
        existing = db.scalar(select(Role).where(Role.code == code))
        if existing:
            raise AppException("角色编码已存在", status_code=409)
        if db.scalar(select(Role).where(Role.name == name)):
            raise AppException("角色名称已存在", status_code=409)

        role = Role(
            name=name,
            code=code,
            description=description,
            is_builtin=is_builtin,
        )
        db.add(role)
        db.commit()
        db.refresh(role)
        return role

    @staticmethod
    def get_role(db: Session, role_id: int) -> Optional[Role]:
        """Get role by ID."""
        return db.scalar(select(Role).where(Role.id == role_id))

    @staticmethod
    def list_roles(db: Session) -> List[Role]:
        """List all roles."""
        return db.scalars(select(Role)).all()

    @staticmethod
    def update_role(db: Session, role_id: int, **kwargs) -> Role:
        """Update role."""
        role = RBACService.get_role(db, role_id)
        if not role:
            raise AppException("角色不存在", status_code=404)

        if role.is_builtin:
            raise AppException("内置角色不能修改", status_code=400)

        allowed_fields = {"name", "description"}
        for key, value in kwargs.items():
            if key in allowed_fields and value is not None:
                if key == "name":
                    value = value.strip()
                    if not value:
                        raise AppException("角色名称不能为空", status_code=400)
                    duplicated = db.scalar(select(Role).where(Role.name == value, Role.id != role_id))
                    if duplicated:
                        raise AppException("角色名称已存在", status_code=409)
                setattr(role, key, value)

        db.commit()
        db.refresh(role)
        return role

    @staticmethod
    def delete_role(db: Session, role_id: int) -> None:
        """Delete role."""
        role = RBACService.get_role(db, role_id)
        if not role:
            raise AppException("角色不存在", status_code=404)

        if role.is_builtin:
            raise AppException("内置角色不能删除", status_code=400)
        user_count = db.scalar(select(func.count(User.id)).where(User.role == role.code)) or 0
        if user_count:
            raise AppException("角色仍被用户使用，不能删除", status_code=400)

        db.delete(role)
        db.commit()

    # Permission operations
    @staticmethod
    def create_permission(
        db: Session,
        name: str,
        code: str,
        resource: Optional[str] = None,
        action: Optional[str] = None,
        scope: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Permission:
        """Create a new permission."""
        name = (name or "").strip()
        code = (code or "").strip()
        if not name or not code:
            raise AppException("权限名称和编码不能为空", status_code=400)
        existing = db.scalar(select(Permission).where(Permission.code == code))
        if existing:
            raise AppException("权限编码已存在", status_code=409)
        if db.scalar(select(Permission).where(Permission.name == name)):
            raise AppException("权限名称已存在", status_code=409)

        perm = Permission(
            name=name,
            code=code,
            resource=resource,
            action=action,
            scope=scope,
            description=description,
        )
        db.add(perm)
        db.commit()
        db.refresh(perm)
        return perm

    @staticmethod
    def get_permission(db: Session, perm_id: int) -> Optional[Permission]:
        """Get permission by ID."""
        return db.scalar(select(Permission).where(Permission.id == perm_id))

    @staticmethod
    def list_permissions(db: Session) -> List[Permission]:
        """List all permissions."""
        return db.scalars(select(Permission)).all()

    # Role-Permission operations
    @staticmethod
    def assign_permission_to_role(
        db: Session,
        role_id: int,
        permission_id: int,
    ) -> Role:
        """Assign permission to role."""
        role = RBACService.get_role(db, role_id)
        if not role:
            raise AppException("角色不存在", status_code=404)

        perm = RBACService.get_permission(db, permission_id)
        if not perm:
            raise AppException("权限不存在", status_code=404)

        if perm not in role.permissions:
            role.permissions.append(perm)
            db.commit()
            db.refresh(role)

        return role

    @staticmethod
    def remove_permission_from_role(
        db: Session,
        role_id: int,
        permission_id: int,
    ) -> Role:
        """Remove permission from role."""
        role = RBACService.get_role(db, role_id)
        if not role:
            raise AppException("角色不存在", status_code=404)

        perm = RBACService.get_permission(db, permission_id)
        if not perm:
            raise AppException("权限不存在", status_code=404)

        if perm in role.permissions:
            role.permissions.remove(perm)
            db.commit()
            db.refresh(role)

        return role

    @staticmethod
    def set_role_permissions(db: Session, role_id: int, permission_ids: list[int]) -> Role:
        """Replace all permissions assigned to a non-builtin role."""
        role = RBACService.get_role(db, role_id)
        if not role:
            raise AppException("角色不存在", status_code=404)
        if role.is_builtin:
            raise AppException("内置角色权限不能修改", status_code=400)

        unique_ids = sorted({int(item) for item in permission_ids})
        permissions = db.scalars(select(Permission).where(Permission.id.in_(unique_ids))).all() if unique_ids else []
        found_ids = {permission.id for permission in permissions}
        missing_ids = [permission_id for permission_id in unique_ids if permission_id not in found_ids]
        if missing_ids:
            raise AppException("权限不存在", status_code=404, details={"permission_ids": missing_ids})

        role.permissions = list(permissions)
        db.commit()
        db.refresh(role)
        return role

    # User-Role operations
    @staticmethod
    def assign_role_to_user(
        db: Session,
        user_id: int,
        role_id: int,
    ) -> User:
        """Assign role to user."""
        from sqlalchemy import select as sql_select

        user = db.scalar(sql_select(User).where(User.id == user_id))
        if not user:
            raise AppException("用户不存在", status_code=404)

        role = RBACService.get_role(db, role_id)
        if not role:
            raise AppException("角色不存在", status_code=404)

        user.role = role.code
        db.commit()
        db.refresh(user)

        return user

    @staticmethod
    def set_user_role(db: Session, user_id: int, role_code: str) -> User:
        user = db.get(User, user_id)
        if not user:
            raise AppException("用户不存在", status_code=404)
        role_code = (role_code or "").strip()
        allowed = {item.value for item in UserRole}
        db_role = db.scalar(select(Role).where(Role.code == role_code))
        if role_code not in allowed and not db_role:
            raise AppException("角色不存在", status_code=404)
        user.role = role_code
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def check_permission(
        db: Session,
        user_id: int,
        resource: str,
        action: str,
    ) -> bool:
        """Check if user has permission for resource+action."""
        user = db.get(User, user_id)
        if not user or not user.is_active:
            return False
        if user.role == UserRole.ADMIN.value:
            return True

        role = db.scalar(select(Role).where(Role.code == user.role))
        if not role:
            return False
        return any(
            permission.resource == resource and permission.action == action
            for permission in role.permissions
        )

    @staticmethod
    def check_resource_access(
        db: Session,
        user: User,
        resource_id: int,
        permission: str,
    ) -> bool:
        """Object-level authorization for a single ops resource.

        Complements the coarse ``check_permission`` (resource+action) with a
        per-object grant check backed by :class:`OpsResourceGrant`. Admins
        always pass; other users must hold an active grant for this specific
        resource, either directly (subject_type=user) or via their role
        (subject_type=role). An ``admin`` grant implies every finer permission,
        and any active grant implies ``view``.
        """
        from app.models.operations import OpsResourceGrant

        if not user or not user.is_active:
            return False
        if user.role == UserRole.ADMIN.value:
            return True
        if resource_id is None:
            return False

        subject_filters = [
            and_(
                OpsResourceGrant.subject_type == "user",
                OpsResourceGrant.subject_id == user.id,
            )
        ]
        role = db.scalar(select(Role).where(Role.code == user.role))
        if role is not None:
            subject_filters.append(
                and_(
                    OpsResourceGrant.subject_type == "role",
                    OpsResourceGrant.subject_id == role.id,
                )
            )

        conditions = [
            OpsResourceGrant.resource_id == resource_id,
            OpsResourceGrant.status == "active",
            or_(*subject_filters),
        ]
        # Any active grant on the resource implies visibility ("view"); finer
        # actions require that exact permission or an "admin" grant. This lets a
        # terminal-only grantee still list a resource's credentials to connect.
        if permission != "view":
            conditions.append(
                OpsResourceGrant.permission.in_([permission, "admin"])
            )

        stmt = select(OpsResourceGrant.id).where(*conditions).limit(1)
        return db.scalar(stmt) is not None

    @staticmethod
    def require_resource_access(
        db: Session,
        user: User,
        resource_id: int,
        permission: str,
    ) -> None:
        """Raise :class:`PermissionDeniedError` unless the user may access the resource."""
        if not RBACService.check_resource_access(db, user, resource_id, permission):
            raise PermissionDeniedError("无该资源的访问授权")

    @staticmethod
    def get_user_permission_codes(db: Session, user: User) -> list[str]:
        """Return permission codes granted to a user through their role."""
        if not user or not user.is_active:
            return []
        if user.role == UserRole.ADMIN.value:
            return sorted(db.scalars(select(Permission.code)).all())

        role = db.scalar(select(Role).where(Role.code == user.role))
        if not role:
            return []
        return sorted({permission.code for permission in role.permissions})
