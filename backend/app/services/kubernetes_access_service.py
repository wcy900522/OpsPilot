"""Kubernetes action permission + cluster/Namespace data-scope enforcement."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import and_, false, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, PermissionDeniedError
from app.models.enums import UserRole
from app.models.k8s import K8sCluster
from app.models.kubernetes_access import KubernetesAccessGrant
from app.models.role import Role
from app.models.user import User
from app.core.site_viewer import SITE_VIEWER


class KubernetesAccessService:
    @staticmethod
    def _is_admin(user: User) -> bool:
        return user.role == UserRole.ADMIN.value

    @staticmethod
    def grants_for_user(db: Session, user: User) -> list[KubernetesAccessGrant]:
        if KubernetesAccessService._is_admin(user):
            return []
        role_id = db.scalar(select(Role.id).where(Role.code == user.role))
        now = datetime.now(timezone.utc)
        subject_filter = KubernetesAccessGrant.user_id == user.id
        if role_id is not None:
            subject_filter = or_(subject_filter, KubernetesAccessGrant.role_id == role_id)
        return list(db.scalars(
            select(KubernetesAccessGrant).where(
                subject_filter,
                KubernetesAccessGrant.enabled.is_(True),
                or_(KubernetesAccessGrant.expires_at.is_(None), KubernetesAccessGrant.expires_at > now),
            )
        ).all())

    @classmethod
    def scope_for_cluster(cls, db: Session, user: User, cluster_id: int) -> dict:
        scopes = cls.scopes_for_user(db, user)
        if scopes is None:
            return {"allowed": True, "all_namespaces": True, "namespaces": []}
        return scopes.get(cluster_id, {"allowed": False, "all_namespaces": False, "namespaces": []})

    @classmethod
    def scopes_for_user(cls, db: Session, user: User) -> dict[int, dict] | None:
        """Return all effective cluster scopes from one grant lookup; None means admin."""
        if cls._is_admin(user):
            return None
        by_cluster: dict[int, set[str]] = {}
        for grant in cls.grants_for_user(db, user):
            by_cluster.setdefault(grant.cluster_id, set()).add(grant.namespace)
        return {
            cluster_id: {
                "allowed": True,
                "all_namespaces": "*" in namespaces,
                "namespaces": sorted(namespace for namespace in namespaces if namespace != "*"),
            }
            for cluster_id, namespaces in by_cluster.items()
        }

    @classmethod
    def require_cluster(
        cls,
        db: Session,
        user: User,
        cluster_id: int,
        *,
        namespace: str | None = None,
        cluster_scoped: bool = False,
    ) -> dict:
        scope = cls.scope_for_cluster(db, user, cluster_id)
        if not scope["allowed"]:
            raise PermissionDeniedError("未授权访问该Kubernetes集群")
        if cluster_scoped and not scope["all_namespaces"]:
            raise PermissionDeniedError("当前授权不包含集群级资源")
        if namespace and not scope["all_namespaces"] and namespace not in scope["namespaces"]:
            raise PermissionDeniedError(f"未授权访问Namespace: {namespace}")
        return scope

    @classmethod
    def accessible_cluster_ids(cls, db: Session, user: User) -> set[int] | None:
        scopes = cls.scopes_for_user(db, user)
        return None if scopes is None else set(scopes)

    @classmethod
    def inventory_cluster_ids(cls, db: Session, user: User) -> set[int] | None:
        """Cluster inventory and fleet aggregates only, never live object access."""
        if user.role == SITE_VIEWER:
            return None if user.is_active else set()
        return cls.accessible_cluster_ids(db, user)

    @classmethod
    def sql_scope_filter(cls, db: Session, user: User, cluster_column, namespace_column):
        """Build a SQL predicate for rows carrying cluster and Namespace."""
        if cls._is_admin(user):
            return None
        conditions = []
        for grant in cls.grants_for_user(db, user):
            if grant.namespace == "*":
                conditions.append(cluster_column == grant.cluster_id)
            else:
                conditions.append(and_(
                    cluster_column == grant.cluster_id,
                    namespace_column == grant.namespace,
                ))
        return or_(*conditions) if conditions else false()

    @classmethod
    def create_grant(
        cls,
        db: Session,
        *,
        cluster_id: int,
        namespace: str,
        user_id: int | None,
        role_id: int | None,
        expires_at: datetime | None,
        note: str | None,
        created_by: int,
    ) -> KubernetesAccessGrant:
        if db.get(K8sCluster, cluster_id) is None:
            raise AppException("集群不存在", status_code=404)
        if user_id is not None and db.get(User, user_id) is None:
            raise AppException("用户不存在", status_code=404)
        if role_id is not None and db.get(Role, role_id) is None:
            raise AppException("角色不存在", status_code=404)
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at and expires_at <= datetime.now(timezone.utc):
            raise AppException("授权过期时间必须晚于当前时间", status_code=422)
        existing = db.scalar(select(KubernetesAccessGrant).where(
            KubernetesAccessGrant.cluster_id == cluster_id,
            KubernetesAccessGrant.namespace == namespace,
            KubernetesAccessGrant.user_id.is_(user_id) if user_id is None else KubernetesAccessGrant.user_id == user_id,
            KubernetesAccessGrant.role_id.is_(role_id) if role_id is None else KubernetesAccessGrant.role_id == role_id,
        ))
        if existing:
            raise AppException("相同访问范围的授权已存在", status_code=409)
        grant = KubernetesAccessGrant(
            cluster_id=cluster_id,
            namespace=namespace,
            user_id=user_id,
            role_id=role_id,
            expires_at=expires_at,
            note=note,
            created_by=created_by,
        )
        db.add(grant)
        db.commit()
        db.refresh(grant)
        return grant

    @staticmethod
    def delete_grant(db: Session, grant_id: int) -> None:
        grant = db.get(KubernetesAccessGrant, grant_id)
        if grant is None:
            raise AppException("访问授权不存在", status_code=404)
        db.delete(grant)
        db.commit()
