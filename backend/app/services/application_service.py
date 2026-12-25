"""Application Center domain service."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import Any, Optional

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.application import Application
from app.models.application_audit import ApplicationAuditLog
from app.models.application_monitoring import ApplicationMonitoringIntegration
from app.models.application_resource import ApplicationRuntimeBinding
from app.models.ci_platform import CIPlatform, Pipeline
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
from app.models.environment import Environment
from app.models.finops import ApplicationResourceBinding, BusinessSystem
from app.models.k8s import K8sCluster, K8sDeployment, K8sIngressResource, K8sNamespace, K8sServiceResource
from app.models.pipeline_build import PipelineBuild
from app.models.release_process import ReleaseProcess
from app.models.user import User
from app.schemas.application import (
    ApplicationCreate,
    ApplicationItem,
    ApplicationReleaseCreate,
    ApplicationTopologyData,
    ApplicationUpdate,
    EnvironmentCreate,
    EnvironmentItem,
    EnvironmentUpdate,
    ApplicationReleaseRollbackCreate,
    ApplicationReleaseUpdate,
    ResourceBindingCreate,
    ResourceBindingItem,
    ResourceCandidate,
    ApplicationPipelineItem,
    ApplicationReleaseItem,
    ApplicationMonitoringData,
    ApplicationMonitoringIntegrationCreate,
    ApplicationMonitoringIntegrationItem,
    ApplicationMonitoringMetricItem,
    ApplicationMonitoringMetricsData,
    ApplicationMonitoringIntegrationUpdate,
    ApplicationResourceHealthItem,
    TopologyEdge,
    TopologyNode,
)
from app.schemas.common import Page
from app.services.notification_sender import (
    external_http_client,
    guard_external_url,
    resilient_external_request,
)
from app.services.kubernetes_access_service import KubernetesAccessService
from app.services.release_service import ReleaseService
from app.utils.name_matching import normalize_application_tags


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ApplicationService:
    """Service methods for application, environment and runtime asset bindings."""

    @staticmethod
    def _audit_value(field: str, value: Any) -> Any:
        """Return a safe value for the application-local audit table.

        This table is separately queryable from the generic operation log, so
        middleware redaction cannot protect it. URLs, tokens, arbitrary config
        and free-form descriptions are evidence of a change only; their actual
        values do not belong in an audit record.
        """
        if field in {
            "api_token", "base_url", "config", "last_error", "description",
            "tags", "git_repo", "access_url", "cost_center_code", "release_notes",
        }:
            return {"configured": bool(value)}
        if isinstance(value, datetime):
            return value.isoformat()
        return value

    # ---- application ----------------------------------------------------- #
    @staticmethod
    def _ensure_user(db: Session, user_id: int) -> User:
        user = db.get(User, user_id)
        if not user:
            raise AppException("负责人不存在", status_code=404)
        if not user.is_active:
            raise AppException("负责人账号已禁用", status_code=400)
        return user

    @staticmethod
    def _ensure_business_system(db: Session, system_id: int | None) -> None:
        if system_id is not None and not db.get(BusinessSystem, system_id):
            raise AppException("所属业务系统不存在", status_code=422)

    @staticmethod
    def _application_query(
        *,
        application_ids: set[int] | None = None,
        keyword: Optional[str] = None,
        name: Optional[str] = None,
        code: Optional[str] = None,
        owner_id: Optional[int] = None,
        business_system_id: Optional[int] = None,
        department: Optional[str] = None,
        business_line: Optional[str] = None,
        status: Optional[str] = None,
        created_start: Optional[datetime] = None,
        created_end: Optional[datetime] = None,
    ) -> Select:
        stmt = select(Application)
        if application_ids is not None:
            stmt = stmt.where(Application.id.in_(application_ids))
        if keyword:
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(
                or_(
                    Application.name.ilike(like),
                    Application.code.ilike(like),
                    Application.department.ilike(like),
                    Application.business_line.ilike(like),
                )
            )
        if name:
            stmt = stmt.where(Application.name.ilike(f"%{name.strip()}%"))
        if code:
            stmt = stmt.where(Application.code.ilike(f"%{code.strip()}%"))
        if owner_id:
            stmt = stmt.where(Application.owner_id == owner_id)
        if business_system_id is not None:
            stmt = stmt.where(Application.business_system_id == business_system_id)
        if department:
            stmt = stmt.where(Application.department.ilike(f"%{department.strip()}%"))
        if business_line:
            stmt = stmt.where(Application.business_line.ilike(f"%{business_line.strip()}%"))
        if status:
            stmt = stmt.where(Application.status == status)
        if created_start:
            stmt = stmt.where(Application.created_at >= created_start)
        if created_end:
            stmt = stmt.where(Application.created_at <= created_end)
        return stmt

    @staticmethod
    def _application_counts(db: Session, app_ids: list[int]) -> tuple[dict[int, int], dict[int, int]]:
        if not app_ids:
            return {}, {}
        env_rows = db.execute(
            select(Environment.application_id, func.count(Environment.id))
            .where(Environment.application_id.in_(app_ids))
            .group_by(Environment.application_id)
        ).all()
        cloud_rows = db.execute(
            select(ApplicationResourceBinding.application_id, func.count(ApplicationResourceBinding.id))
            .where(
                ApplicationResourceBinding.application_id.in_(app_ids),
                ApplicationResourceBinding.valid_to.is_(None),
            )
            .group_by(ApplicationResourceBinding.application_id)
        ).all()
        runtime_rows = db.execute(
            select(ApplicationRuntimeBinding.application_id, func.count(ApplicationRuntimeBinding.id))
            .where(ApplicationRuntimeBinding.application_id.in_(app_ids))
            .group_by(ApplicationRuntimeBinding.application_id)
        ).all()
        resource_counts: dict[int, int] = {}
        for app_id, count in [*cloud_rows, *runtime_rows]:
            resource_counts[app_id] = resource_counts.get(app_id, 0) + int(count)
        return ({app_id: count for app_id, count in env_rows}, resource_counts)

    @staticmethod
    def _to_application_item(
        app: Application,
        *,
        owner_name: Optional[str] = None,
        environment_count: int = 0,
        resource_count: int = 0,
    ) -> ApplicationItem:
        item = ApplicationItem.model_validate(app)
        item.owner_name = owner_name
        item.environment_count = environment_count
        item.resource_count = resource_count
        return item

    @staticmethod
    def _assert_unique_application(
        db: Session,
        *,
        name: Optional[str] = None,
        code: Optional[str] = None,
        exclude_id: Optional[int] = None,
    ) -> None:
        if name:
            stmt = select(Application).where(Application.name == name)
            if exclude_id:
                stmt = stmt.where(Application.id != exclude_id)
            if db.scalar(stmt):
                raise AppException("应用名称已存在", status_code=409)
        if code:
            stmt = select(Application).where(Application.code == code)
            if exclude_id:
                stmt = stmt.where(Application.id != exclude_id)
            if db.scalar(stmt):
                raise AppException("应用编码已存在", status_code=409)

    @staticmethod
    def list_applications(
        db: Session,
        *,
        application_ids: set[int] | None = None,
        page: int = 1,
        page_size: int = 20,
        skip: Optional[int] = None,
        limit: Optional[int] = None,
        keyword: Optional[str] = None,
        name: Optional[str] = None,
        code: Optional[str] = None,
        owner_id: Optional[int] = None,
        business_system_id: Optional[int] = None,
        department: Optional[str] = None,
        business_line: Optional[str] = None,
        status: Optional[str] = None,
        created_start: Optional[datetime] = None,
        created_end: Optional[datetime] = None,
    ) -> Page[ApplicationItem] | tuple[list[Application], int]:
        """List applications with database-level filtering and pagination.

        ``skip``/``limit`` are kept for older callers and return ORM rows.
        New callers should use ``page``/``page_size`` and receive a Page schema.
        """
        legacy_mode = skip is not None or limit is not None
        if limit is not None:
            page_size = limit
        if skip is not None:
            page = (skip // page_size) + 1

        base = ApplicationService._application_query(
            application_ids=application_ids,
            keyword=keyword,
            name=name,
            code=code,
            owner_id=owner_id,
            business_system_id=business_system_id,
            department=department,
            business_line=business_line,
            status=status,
            created_start=created_start,
            created_end=created_end,
        )
        total = db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
        stmt = base.order_by(Application.updated_at.desc(), Application.id.desc()).offset((page - 1) * page_size).limit(page_size)

        if legacy_mode:
            apps = db.scalars(stmt).all()
            return apps, total

        rows = db.execute(
            stmt.add_columns(User.username).outerjoin(User, User.id == Application.owner_id)
        ).all()
        apps = [row[0] for row in rows]
        env_counts, resource_counts = ApplicationService._application_counts(db, [app.id for app in apps])
        items = [
            ApplicationService._to_application_item(
                app,
                owner_name=owner_name,
                environment_count=env_counts.get(app.id, 0),
                resource_count=resource_counts.get(app.id, 0),
            )
            for app, owner_name in rows
        ]
        return Page.create(items, total=total, page=page, page_size=page_size)

    @staticmethod
    def get_application(db: Session, app_id: int) -> Optional[Application]:
        return db.get(Application, app_id)

    @staticmethod
    def get_application_item(db: Session, app_id: int) -> ApplicationItem:
        row = db.execute(
            select(Application, User.username)
            .outerjoin(User, User.id == Application.owner_id)
            .where(Application.id == app_id)
        ).first()
        if row is None:
            raise AppException("应用不存在", status_code=404)
        app, owner_name = row
        env_counts, resource_counts = ApplicationService._application_counts(db, [app.id])
        return ApplicationService._to_application_item(
            app,
            owner_name=owner_name,
            environment_count=env_counts.get(app.id, 0),
            resource_count=resource_counts.get(app.id, 0),
        )

    @staticmethod
    def create_application(
        db: Session,
        payload: Optional[ApplicationCreate] = None,
        *,
        name: Optional[str] = None,
        code: Optional[str] = None,
        owner_id: Optional[int] = None,
        operator_id: Optional[int] = None,
        department: Optional[str] = None,
        business_line: Optional[str] = None,
        git_repo: Optional[str] = None,
        access_url: Optional[str] = None,
        service_type: Optional[str] = None,
        level: Optional[str] = None,
        tags: Optional[dict[str, Any]] = None,
        description: Optional[str] = None,
    ) -> Application:
        if payload is None:
            payload = ApplicationCreate(
                name=name or "",
                code=code or "",
                owner_id=owner_id,
                department=department,
                business_line=business_line,
                git_repo=git_repo,
                access_url=access_url,
                service_type=service_type,
                level=level,
                tags=tags,
                description=description,
            )
        actual_owner_id = payload.owner_id or owner_id or operator_id
        if not actual_owner_id:
            raise AppException("负责人不能为空", status_code=422)
        ApplicationService._ensure_user(db, actual_owner_id)
        ApplicationService._ensure_business_system(db, payload.business_system_id)
        ApplicationService._assert_unique_application(db, name=payload.name, code=payload.code)
        # Copy defaults once at creation; later master-data edits never overwrite overrides.
        system = db.get(BusinessSystem, payload.business_system_id) if payload.business_system_id else None
        inherited = {field: getattr(payload, field) or (getattr(system, field) if system else None)
                     for field in ("department", "business_line", "cost_center_code")}
        app = Application(
            name=payload.name,
            code=payload.code,
            owner_id=actual_owner_id,
            business_system_id=payload.business_system_id,
            business_line=inherited["business_line"],
            department=inherited["department"],
            cost_center_code=inherited["cost_center_code"],
            git_repo=payload.git_repo,
            access_url=str(payload.access_url) if payload.access_url else None,
            service_type=payload.service_type,
            level=payload.level,
            criticality=payload.criticality,
            lifecycle_status=payload.lifecycle_status,
            tags=payload.tags,
            description=payload.description,
            status=payload.status,
        )
        db.add(app)
        db.flush()
        ApplicationService.create_audit_log(
            db,
            application_id=app.id,
            operator_id=operator_id,
            action="application.create",
            target_type="application",
            target_id=str(app.id),
            summary=f"创建应用 {app.name}",
            detail={"code": app.code},
        )
        db.commit()
        db.refresh(app)
        return app

    @staticmethod
    def update_application(
        db: Session,
        app_id: int,
        payload: Optional[ApplicationUpdate] = None,
        *,
        operator_id: Optional[int] = None,
        **kwargs: Any,
    ) -> Application:
        app = ApplicationService.get_application(db, app_id)
        if not app:
            raise AppException("应用不存在", status_code=404)
        data = payload.model_dump(exclude_unset=True) if payload is not None else {k: v for k, v in kwargs.items() if v is not None}
        if not data:
            return app
        if "tags" in data:
            data["tags"] = normalize_application_tags(data["tags"])
        if "owner_id" in data and data["owner_id"] is not None:
            ApplicationService._ensure_user(db, data["owner_id"])
        if "business_system_id" in data:
            ApplicationService._ensure_business_system(db, data["business_system_id"])
        ApplicationService._assert_unique_application(
            db,
            name=data.get("name"),
            code=data.get("code"),
            exclude_id=app_id,
        )
        changes: dict[str, Any] = {}
        for field, value in data.items():
            if field == "access_url" and value is not None:
                value = str(value)
            if hasattr(app, field) and getattr(app, field) != value:
                changes[field] = {
                    "old": ApplicationService._audit_value(field, getattr(app, field)),
                    "new": ApplicationService._audit_value(field, value),
                }
                setattr(app, field, value)
        if changes:
            ApplicationService.create_audit_log(
                db,
                application_id=app.id,
                operator_id=operator_id,
                action="application.update",
                target_type="application",
                target_id=str(app.id),
                summary=f"更新应用 {app.name}",
                detail={"changes": changes},
            )
        db.commit()
        db.refresh(app)
        return app

    @staticmethod
    def delete_application(db: Session, app_id: int, *, operator_id: Optional[int] = None) -> None:
        app = ApplicationService.get_application(db, app_id)
        if not app:
            raise AppException("应用不存在", status_code=404)
        ApplicationService.create_audit_log(
            db,
            application_id=app.id,
            operator_id=operator_id,
            action="application.delete",
            target_type="application",
            target_id=str(app.id),
            summary=f"删除应用 {app.name}",
            detail={"code": app.code},
        )
        db.delete(app)
        db.commit()

    # ---- environment ----------------------------------------------------- #
    @staticmethod
    def _environment_query(
        *,
        app_id: Optional[int] = None,
        application_ids: set[int] | None = None,
        keyword: Optional[str] = None,
        name: Optional[str] = None,
        env_type: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Select:
        stmt = select(Environment)
        if application_ids is not None:
            stmt = stmt.where(Environment.application_id.in_(application_ids))
        if app_id:
            stmt = stmt.where(Environment.application_id == app_id)
        if keyword:
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(or_(Environment.name.ilike(like), Environment.description.ilike(like)))
        if name:
            stmt = stmt.where(Environment.name.ilike(f"%{name.strip()}%"))
        if env_type:
            stmt = stmt.where(Environment.env_type == env_type)
        if status:
            stmt = stmt.where(Environment.status == status)
        return stmt

    @staticmethod
    def _environment_resource_counts(db: Session, env_ids: list[int]) -> dict[int, int]:
        if not env_ids:
            return {}
        cloud_rows = db.execute(
            select(ApplicationResourceBinding.environment_id, func.count(ApplicationResourceBinding.id))
            .where(
                ApplicationResourceBinding.environment_id.in_(env_ids),
                ApplicationResourceBinding.valid_to.is_(None),
                ApplicationResourceBinding.cloud_resource_id.not_in(
                    select(CloudResource.id).where(~resource_display_condition())
                ),
            )
            .group_by(ApplicationResourceBinding.environment_id)
        ).all()
        runtime_rows = db.execute(
            select(ApplicationRuntimeBinding.environment_id, func.count(ApplicationRuntimeBinding.id))
            .where(ApplicationRuntimeBinding.environment_id.in_(env_ids))
            .group_by(ApplicationRuntimeBinding.environment_id)
        ).all()
        counts: dict[int, int] = {}
        for env_id, count in [*cloud_rows, *runtime_rows]:
            counts[env_id] = counts.get(env_id, 0) + int(count)
        return counts

    @staticmethod
    def _to_environment_item(
        env: Environment,
        *,
        application_name: Optional[str] = None,
        resource_count: int = 0,
    ) -> EnvironmentItem:
        item = EnvironmentItem.model_validate(env)
        item.application_name = application_name
        item.resource_count = resource_count
        return item

    @staticmethod
    def list_environments(
        db: Session,
        application_id: Optional[int] = None,
        *,
        application_ids: set[int] | None = None,
        page: int = 1,
        page_size: int = 100,
        keyword: Optional[str] = None,
        name: Optional[str] = None,
        env_type: Optional[str] = None,
        status: Optional[str] = None,
        legacy: bool = False,
    ) -> Page[EnvironmentItem] | list[Environment]:
        if application_id and not ApplicationService.get_application(db, application_id):
            raise AppException("应用不存在", status_code=404)
        base = ApplicationService._environment_query(
            app_id=application_id,
            application_ids=application_ids,
            keyword=keyword,
            name=name,
            env_type=env_type,
            status=status,
        )
        total = db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
        stmt = base.order_by(Environment.sort_order.asc(), Environment.id.desc()).offset((page - 1) * page_size).limit(page_size)
        if legacy:
            return db.scalars(stmt).all()
        rows = db.execute(
            stmt.add_columns(Application.name).join(Application, Application.id == Environment.application_id)
        ).all()
        envs = [row[0] for row in rows]
        counts = ApplicationService._environment_resource_counts(db, [env.id for env in envs])
        items = [
            ApplicationService._to_environment_item(
                env,
                application_name=app_name,
                resource_count=counts.get(env.id, 0),
            )
            for env, app_name in rows
        ]
        return Page.create(items, total=total, page=page, page_size=page_size)

    @staticmethod
    def get_environment(db: Session, env_id: int) -> Optional[Environment]:
        return db.get(Environment, env_id)

    @staticmethod
    def _ensure_environment(db: Session, app_id: int, env_id: int) -> Environment:
        env = ApplicationService.get_environment(db, env_id)
        if not env or env.application_id != app_id:
            raise AppException("环境不存在", status_code=404)
        return env

    @staticmethod
    def _assert_unique_environment(
        db: Session,
        *,
        application_id: int,
        name: str,
        exclude_id: Optional[int] = None,
    ) -> None:
        stmt = select(Environment).where(
            Environment.application_id == application_id,
            Environment.name == name,
        )
        if exclude_id:
            stmt = stmt.where(Environment.id != exclude_id)
        if db.scalar(stmt):
            raise AppException("环境名称已存在", status_code=409)

    @staticmethod
    def create_environment(
        db: Session,
        application_id: int,
        payload: Optional[EnvironmentCreate] = None,
        *,
        name: Optional[str] = None,
        env_type: Optional[str] = None,
        description: Optional[str] = None,
        operator_id: Optional[int] = None,
    ) -> Environment:
        app = ApplicationService.get_application(db, application_id)
        if not app:
            raise AppException("应用不存在", status_code=404)
        if payload is None:
            payload = EnvironmentCreate(
                name=name or "",
                env_type=env_type or "dev",
                description=description,
            )
        ApplicationService._assert_unique_environment(db, application_id=application_id, name=payload.name)
        env = Environment(
            application_id=application_id,
            name=payload.name,
            env_type=payload.env_type,
            status=payload.status,
            sort_order=payload.sort_order,
            description=payload.description,
        )
        db.add(env)
        db.flush()
        ApplicationService.create_audit_log(
            db,
            application_id=application_id,
            environment_id=env.id,
            operator_id=operator_id,
            action="environment.create",
            target_type="environment",
            target_id=str(env.id),
            summary=f"创建环境 {env.name}",
            detail={"env_type": env.env_type},
        )
        db.commit()
        db.refresh(env)
        return env

    @staticmethod
    def update_environment(
        db: Session,
        env_id: int,
        payload: Optional[EnvironmentUpdate] = None,
        *,
        operator_id: Optional[int] = None,
        **kwargs: Any,
    ) -> Environment:
        env = ApplicationService.get_environment(db, env_id)
        if not env:
            raise AppException("环境不存在", status_code=404)
        data = payload.model_dump(exclude_unset=True) if payload is not None else {k: v for k, v in kwargs.items() if v is not None}
        if "name" in data and data["name"] is not None:
            ApplicationService._assert_unique_environment(
                db,
                application_id=env.application_id,
                name=data["name"],
                exclude_id=env.id,
            )
        changes: dict[str, Any] = {}
        for field, value in data.items():
            if hasattr(env, field) and getattr(env, field) != value:
                changes[field] = {
                    "old": ApplicationService._audit_value(field, getattr(env, field)),
                    "new": ApplicationService._audit_value(field, value),
                }
                setattr(env, field, value)
        if changes:
            ApplicationService.create_audit_log(
                db,
                application_id=env.application_id,
                environment_id=env.id,
                operator_id=operator_id,
                action="environment.update",
                target_type="environment",
                target_id=str(env.id),
                summary=f"更新环境 {env.name}",
                detail={"changes": changes},
            )
        db.commit()
        db.refresh(env)
        return env

    @staticmethod
    def delete_environment(db: Session, env_id: int, *, operator_id: Optional[int] = None) -> None:
        env = ApplicationService.get_environment(db, env_id)
        if not env:
            raise AppException("环境不存在", status_code=404)
        ApplicationService.create_audit_log(
            db,
            application_id=env.application_id,
            environment_id=env.id,
            operator_id=operator_id,
            action="environment.delete",
            target_type="environment",
            target_id=str(env.id),
            summary=f"删除环境 {env.name}",
            detail={"env_type": env.env_type},
        )
        db.delete(env)
        db.commit()

    # ---- resource binding ------------------------------------------------ #
    @staticmethod
    def _binding_audit_detail(
        binding: ApplicationResourceBinding | ApplicationRuntimeBinding,
    ) -> dict[str, Any]:
        """Keep relationship evidence without retaining target inventory data.

        Binding audits are queryable through the application audit feed after a
        CMDB/Kubernetes grant may have been withdrawn. Names, IPs, account
        metadata and namespace text therefore must not be copied there.
        """
        if isinstance(binding, ApplicationResourceBinding):
            return {
                "binding_source": "cloud",
                "target_type": "cloud_resource",
                "resource_id": binding.cloud_resource_id,
                "relation_type": binding.relation_role,
            }
        return {
            "binding_source": "runtime",
            "target_type": binding.target_type,
            "k8s_cluster_id": binding.k8s_cluster_id,
            "k8s_deployment_id": binding.k8s_deployment_id,
            "k8s_service_id": binding.k8s_service_id,
            "k8s_ingress_id": binding.k8s_ingress_id,
            "namespace_configured": bool(binding.namespace),
            "relation_type": binding.relation_type,
        }

    @staticmethod
    def _binding_identity(payload: ResourceBindingCreate) -> tuple[str, Any]:
        if payload.target_type == "cloud_resource":
            if not payload.resource_id:
                raise AppException("resource_id 不能为空", status_code=422)
            return "resource_id", payload.resource_id
        if payload.target_type == "k8s_cluster":
            if not payload.k8s_cluster_id:
                raise AppException("k8s_cluster_id 不能为空", status_code=422)
            return "k8s_cluster_id", payload.k8s_cluster_id
        if payload.target_type == "k8s_namespace":
            if not payload.k8s_cluster_id or not payload.namespace:
                raise AppException("k8s_cluster_id 和 namespace 不能为空", status_code=422)
            return "namespace", (payload.k8s_cluster_id, payload.namespace)
        if payload.target_type == "k8s_deployment":
            if not payload.k8s_deployment_id:
                raise AppException("k8s_deployment_id 不能为空", status_code=422)
            return "k8s_deployment_id", payload.k8s_deployment_id
        if payload.target_type == "k8s_service":
            if not payload.k8s_service_id:
                raise AppException("k8s_service_id 不能为空", status_code=422)
            return "k8s_service_id", payload.k8s_service_id
        if payload.target_type == "k8s_ingress":
            if not payload.k8s_ingress_id:
                raise AppException("k8s_ingress_id 不能为空", status_code=422)
            return "k8s_ingress_id", payload.k8s_ingress_id
        raise AppException("不支持的资源类型", status_code=422)

    @staticmethod
    def _validate_binding_target(db: Session, payload: ResourceBindingCreate) -> dict[str, Any]:
        if payload.target_type == "cloud_resource":
            resource = db.get(CloudResource, payload.resource_id)
            if not resource:
                raise AppException("CMDB资源不存在", status_code=404)
            return {"name": resource.instance_name or resource.instance_id, "display_type": resource.resource_type}
        if payload.target_type == "k8s_cluster":
            cluster = db.get(K8sCluster, payload.k8s_cluster_id)
            if not cluster:
                raise AppException("K8S集群不存在", status_code=404)
            return {"name": cluster.name, "display_type": "K8S集群"}
        if payload.target_type == "k8s_namespace":
            cluster = db.get(K8sCluster, payload.k8s_cluster_id)
            if not cluster:
                raise AppException("K8S集群不存在", status_code=404)
            exists = db.scalar(
                select(K8sNamespace.id).where(
                    K8sNamespace.cluster_id == payload.k8s_cluster_id,
                    K8sNamespace.name == payload.namespace,
                )
            )
            if not exists:
                raise AppException("Namespace 不存在或尚未同步", status_code=404)
            return {"name": f"{cluster.name}/{payload.namespace}", "display_type": "Namespace"}
        if payload.target_type == "k8s_deployment":
            deployment = db.get(K8sDeployment, payload.k8s_deployment_id)
            if not deployment:
                raise AppException("K8S Deployment不存在", status_code=404)
            payload.k8s_cluster_id = deployment.cluster_id
            payload.namespace = deployment.namespace
            return {"name": f"{deployment.namespace}/{deployment.name}", "display_type": "Deployment"}
        if payload.target_type == "k8s_service":
            service = db.get(K8sServiceResource, payload.k8s_service_id)
            if not service:
                raise AppException("K8S Service不存在", status_code=404)
            payload.k8s_cluster_id = service.cluster_id
            payload.namespace = service.namespace
            return {"name": f"{service.namespace}/{service.name}", "display_type": "Service"}
        if payload.target_type == "k8s_ingress":
            ingress = db.get(K8sIngressResource, payload.k8s_ingress_id)
            if not ingress:
                raise AppException("K8S Ingress不存在", status_code=404)
            payload.k8s_cluster_id = ingress.cluster_id
            payload.namespace = ingress.namespace
            return {"name": f"{ingress.namespace}/{ingress.name}", "display_type": "Ingress"}
        raise AppException("不支持的资源类型", status_code=422)

    @staticmethod
    def _assert_unique_binding(db: Session, env_id: int, payload: ResourceBindingCreate) -> None:
        if payload.target_type == "cloud_resource":
            existing = db.scalar(select(ApplicationResourceBinding).where(
                ApplicationResourceBinding.cloud_resource_id == payload.resource_id,
                ApplicationResourceBinding.valid_to.is_(None),
            ))
            if existing:
                if existing.environment_id == env_id:
                    raise AppException("资源已绑定到该环境", status_code=409)
                raise AppException("云资源已有有效归属；共享归属请在应用架构中显式配置分摊比例", status_code=409)
            return
        stmt = select(ApplicationRuntimeBinding).where(
            ApplicationRuntimeBinding.environment_id == env_id,
            ApplicationRuntimeBinding.target_type == payload.target_type,
        )
        if payload.target_type == "k8s_cluster":
            stmt = stmt.where(ApplicationRuntimeBinding.k8s_cluster_id == payload.k8s_cluster_id)
        elif payload.target_type == "k8s_namespace":
            stmt = stmt.where(
                ApplicationRuntimeBinding.k8s_cluster_id == payload.k8s_cluster_id,
                ApplicationRuntimeBinding.namespace == payload.namespace,
            )
        elif payload.target_type == "k8s_deployment":
            stmt = stmt.where(ApplicationRuntimeBinding.k8s_deployment_id == payload.k8s_deployment_id)
        elif payload.target_type == "k8s_service":
            stmt = stmt.where(ApplicationRuntimeBinding.k8s_service_id == payload.k8s_service_id)
        elif payload.target_type == "k8s_ingress":
            stmt = stmt.where(ApplicationRuntimeBinding.k8s_ingress_id == payload.k8s_ingress_id)
        if db.scalar(stmt):
            raise AppException("资源已绑定到该环境", status_code=409)

    @staticmethod
    def bind_resource(
        db: Session,
        *,
        app_id: int,
        env_id: int,
        payload: ResourceBindingCreate,
        operator_id: Optional[int] = None,
    ) -> ApplicationResourceBinding | ApplicationRuntimeBinding:
        env = ApplicationService._ensure_environment(db, app_id, env_id)
        ApplicationService._validate_binding_target(db, payload)
        ApplicationService._assert_unique_binding(db, env_id, payload)
        if payload.target_type == "cloud_resource":
            binding = ApplicationResourceBinding(
                application_id=app_id,
                environment_id=env.id,
                cloud_resource_id=payload.resource_id,
                relation_role=payload.relation_type,
                ownership_type="dedicated",
                mapping_source="manual",
                confidence="confirmed",
                allocation_ratio=Decimal("1"),
                valid_from=datetime.now(timezone.utc).strftime("%Y-%m"),
                confirmed_by=operator_id,
                confirmed_at=datetime.now(timezone.utc),
            )
        else:
            binding = ApplicationRuntimeBinding(
                application_id=app_id,
                environment_id=env.id,
                target_type=payload.target_type,
                k8s_cluster_id=payload.k8s_cluster_id,
                k8s_deployment_id=payload.k8s_deployment_id,
                k8s_service_id=payload.k8s_service_id,
                k8s_ingress_id=payload.k8s_ingress_id,
                namespace=payload.namespace,
                relation_type=payload.relation_type,
                mapping_source="manual",
            )
        db.add(binding)
        db.flush()
        ApplicationService.create_audit_log(
            db,
            application_id=app_id,
            environment_id=env_id,
            operator_id=operator_id,
            action="resource.bind",
            target_type=payload.target_type,
            target_id=str(binding.id),
            summary=f"绑定资源关联到环境 {env.name}",
            detail=ApplicationService._binding_audit_detail(binding),
        )
        db.commit()
        db.refresh(binding)
        return binding

    @staticmethod
    def unbind_resource(
        db: Session,
        *,
        app_id: int,
        env_id: int,
        binding_id: int,
        binding_source: str | None = None,
        operator_id: Optional[int] = None,
    ) -> None:
        env = ApplicationService._ensure_environment(db, app_id, env_id)
        binding = ApplicationService.get_resource_binding(
            db,
            app_id=app_id,
            env_id=env_id,
            binding_id=binding_id,
            binding_source=binding_source,
        )
        ApplicationService.create_audit_log(
            db,
            application_id=app_id,
            environment_id=env_id,
            operator_id=operator_id,
            action="resource.unbind",
            target_type="cloud_resource" if isinstance(binding, ApplicationResourceBinding) else binding.target_type,
            target_id=str(binding.id),
            summary=f"解绑资源关联从环境 {env.name}",
            detail=ApplicationService._binding_audit_detail(binding),
        )
        if isinstance(binding, ApplicationResourceBinding):
            binding.valid_to = datetime.now(timezone.utc).strftime("%Y-%m")
            binding.note = "应用中心人工解绑"
        else:
            db.delete(binding)
        db.commit()

    @staticmethod
    def get_resource_binding(
        db: Session,
        *,
        app_id: int,
        env_id: int,
        binding_id: int,
        binding_source: str | None = None,
    ) -> ApplicationResourceBinding | ApplicationRuntimeBinding:
        """Resolve one live binding inside its application/environment boundary."""
        cloud_binding = db.get(ApplicationResourceBinding, binding_id) if binding_source in {None, "cloud"} else None
        runtime_binding = db.get(ApplicationRuntimeBinding, binding_id) if binding_source in {None, "runtime"} else None
        if cloud_binding and (cloud_binding.environment_id != env_id or cloud_binding.application_id != app_id or cloud_binding.valid_to is not None):
            cloud_binding = None
        if runtime_binding and (runtime_binding.environment_id != env_id or runtime_binding.application_id != app_id):
            runtime_binding = None
        if cloud_binding and runtime_binding and binding_source is None:
            raise AppException("绑定 ID 存在跨类型冲突，请指定 binding_source", status_code=409)
        binding = cloud_binding or runtime_binding
        if not binding:
            raise AppException("资源绑定关系不存在", status_code=404)
        return binding

    @staticmethod
    def _to_resource_binding_item(
        db: Session,
        binding: ApplicationResourceBinding | ApplicationRuntimeBinding,
    ) -> ResourceBindingItem:
        if isinstance(binding, ApplicationResourceBinding):
            row = db.execute(
                select(CloudResource, CloudAccount.name)
                .join(CloudAccount, CloudAccount.id == CloudResource.account_id)
                .where(CloudResource.id == binding.cloud_resource_id)
            ).first()
            if row:
                resource, account_name = row
                return ResourceBindingItem(
                    id=binding.id,
                    binding_source="cloud",
                    environment_id=binding.environment_id,
                    target_type="cloud_resource",
                    relation_type=binding.relation_role,
                    resource_id=resource.id,
                    name=resource.instance_name or resource.instance_id,
                    display_type=resource.resource_type,
                    status=resource.status,
                    cloud_type=resource.cloud_type,
                    resource_type=resource.resource_type,
                    region=resource.region,
                    private_ip=resource.private_ip,
                    public_ip=resource.public_ip,
                    account_name=account_name,
                    created_at=binding.created_at,
                )
            return ResourceBindingItem(
                id=binding.id,
                binding_source="cloud",
                environment_id=binding.environment_id,
                target_type="cloud_resource",
                relation_type=binding.relation_role,
                resource_id=binding.cloud_resource_id,
                name="已删除资源",
                display_type="unknown",
                created_at=binding.created_at,
            )
        if binding.target_type == "cloud_resource" and binding.resource_id:
            row = db.execute(
                select(CloudResource, CloudAccount.name)
                .join(CloudAccount, CloudAccount.id == CloudResource.account_id)
                .where(CloudResource.id == binding.resource_id)
            ).first()
            if row:
                resource, account_name = row
                return ResourceBindingItem(
                    id=binding.id,
                    environment_id=binding.environment_id,
                    target_type=binding.target_type,
                    relation_type=binding.relation_type,
                    resource_id=resource.id,
                    name=resource.instance_name or resource.instance_id,
                    display_type=resource.resource_type,
                    status=resource.status,
                    cloud_type=resource.cloud_type,
                    resource_type=resource.resource_type,
                    region=resource.region,
                    private_ip=resource.private_ip,
                    public_ip=resource.public_ip,
                    account_name=account_name,
                    created_at=binding.created_at,
                )
        if binding.target_type == "k8s_cluster" and binding.k8s_cluster_id:
            cluster = db.get(K8sCluster, binding.k8s_cluster_id)
            if cluster:
                return ResourceBindingItem(
                    id=binding.id,
                    environment_id=binding.environment_id,
                    target_type=binding.target_type,
                    relation_type=binding.relation_type,
                    k8s_cluster_id=cluster.id,
                    name=cluster.name,
                    display_type="K8S集群",
                    status=cluster.status,
                    cluster_name=cluster.name,
                    created_at=binding.created_at,
                )
        if binding.target_type == "k8s_namespace" and binding.k8s_cluster_id:
            cluster = db.get(K8sCluster, binding.k8s_cluster_id)
            cluster_name = cluster.name if cluster else f"cluster-{binding.k8s_cluster_id}"
            return ResourceBindingItem(
                id=binding.id,
                environment_id=binding.environment_id,
                target_type=binding.target_type,
                relation_type=binding.relation_type,
                k8s_cluster_id=binding.k8s_cluster_id,
                namespace=binding.namespace,
                name=f"{cluster_name}/{binding.namespace}",
                display_type="Namespace",
                status=cluster.status if cluster else None,
                cluster_name=cluster_name,
                created_at=binding.created_at,
            )
        if binding.target_type == "k8s_deployment" and binding.k8s_deployment_id:
            deployment = db.get(K8sDeployment, binding.k8s_deployment_id)
            cluster = db.get(K8sCluster, deployment.cluster_id) if deployment else None
            if deployment:
                return ResourceBindingItem(
                    id=binding.id,
                    environment_id=binding.environment_id,
                    target_type=binding.target_type,
                    relation_type=binding.relation_type,
                    k8s_cluster_id=deployment.cluster_id,
                    k8s_deployment_id=deployment.id,
                    namespace=deployment.namespace,
                    name=f"{deployment.namespace}/{deployment.name}",
                    display_type="Deployment",
                    status=deployment.status,
                    cluster_name=cluster.name if cluster else None,
                    created_at=binding.created_at,
                )
        if binding.target_type == "k8s_service" and binding.k8s_service_id:
            service = db.get(K8sServiceResource, binding.k8s_service_id)
            cluster = db.get(K8sCluster, service.cluster_id) if service else None
            if service:
                return ResourceBindingItem(
                    id=binding.id,
                    environment_id=binding.environment_id,
                    target_type=binding.target_type,
                    relation_type=binding.relation_type,
                    k8s_cluster_id=service.cluster_id,
                    k8s_service_id=service.id,
                    namespace=service.namespace,
                    name=f"{service.namespace}/{service.name}",
                    display_type="Service",
                    status=service.status,
                    cluster_name=cluster.name if cluster else None,
                    created_at=binding.created_at,
                )
        if binding.target_type == "k8s_ingress" and binding.k8s_ingress_id:
            ingress = db.get(K8sIngressResource, binding.k8s_ingress_id)
            cluster = db.get(K8sCluster, ingress.cluster_id) if ingress else None
            if ingress:
                return ResourceBindingItem(
                    id=binding.id,
                    environment_id=binding.environment_id,
                    target_type=binding.target_type,
                    relation_type=binding.relation_type,
                    k8s_cluster_id=ingress.cluster_id,
                    k8s_ingress_id=ingress.id,
                    namespace=ingress.namespace,
                    name=f"{ingress.namespace}/{ingress.name}",
                    display_type="Ingress",
                    status=ingress.status,
                    cluster_name=cluster.name if cluster else None,
                    created_at=binding.created_at,
                )
        return ResourceBindingItem(
            id=binding.id,
            binding_source="runtime",
            environment_id=binding.environment_id,
            target_type=binding.target_type,
            relation_type=binding.relation_type,
            k8s_cluster_id=binding.k8s_cluster_id,
            k8s_deployment_id=binding.k8s_deployment_id,
            k8s_service_id=binding.k8s_service_id,
            k8s_ingress_id=binding.k8s_ingress_id,
            namespace=binding.namespace,
            name="已删除资源",
            display_type="unknown",
            created_at=binding.created_at,
        )

    @staticmethod
    def list_environment_resources(
        db: Session,
        environment_id: int,
    ) -> list[ApplicationResourceBinding | ApplicationRuntimeBinding]:
        cloud = db.scalars(
            select(ApplicationResourceBinding).where(
                ApplicationResourceBinding.environment_id == environment_id,
                ApplicationResourceBinding.valid_to.is_(None),
                ApplicationResourceBinding.cloud_resource_id.not_in(
                    select(CloudResource.id).where(~resource_display_condition())
                ),
            )
        ).all()
        runtime = db.scalars(
            select(ApplicationRuntimeBinding).where(
                ApplicationRuntimeBinding.environment_id == environment_id
            )
        ).all()
        return [*cloud, *runtime]

    @staticmethod
    def list_resource_bindings(
        db: Session,
        *,
        app_id: Optional[int] = None,
        env_id: Optional[int] = None,
        cloud_resource_ids: set[int] | None = None,
        kubernetes_user: User | None = None,
    ) -> list[ResourceBindingItem]:
        hidden_resources = select(CloudResource.id).where(~resource_display_condition())
        cloud_stmt = select(ApplicationResourceBinding).where(
            ApplicationResourceBinding.valid_to.is_(None),
            ApplicationResourceBinding.cloud_resource_id.not_in(hidden_resources),
        )
        runtime_stmt = select(ApplicationRuntimeBinding)
        if env_id:
            cloud_stmt = cloud_stmt.where(ApplicationResourceBinding.environment_id == env_id)
            runtime_stmt = runtime_stmt.where(ApplicationRuntimeBinding.environment_id == env_id)
        if app_id:
            cloud_stmt = cloud_stmt.where(ApplicationResourceBinding.application_id == app_id)
            runtime_stmt = runtime_stmt.where(ApplicationRuntimeBinding.application_id == app_id)
        if cloud_resource_ids is not None:
            cloud_stmt = cloud_stmt.where(ApplicationResourceBinding.cloud_resource_id.in_(cloud_resource_ids))
        if kubernetes_user is not None:
            namespaced_scope = KubernetesAccessService.sql_scope_filter(
                db,
                kubernetes_user,
                ApplicationRuntimeBinding.k8s_cluster_id,
                ApplicationRuntimeBinding.namespace,
            )
            if namespaced_scope is not None:
                cluster_scope_ids = {
                    grant.cluster_id
                    for grant in KubernetesAccessService.grants_for_user(db, kubernetes_user)
                    if grant.namespace == "*"
                }
                runtime_stmt = runtime_stmt.where(or_(
                    and_(
                        ApplicationRuntimeBinding.target_type == "k8s_cluster",
                        ApplicationRuntimeBinding.k8s_cluster_id.in_(cluster_scope_ids),
                    ),
                    and_(ApplicationRuntimeBinding.target_type != "k8s_cluster", namespaced_scope),
                ))
        cloud_bindings = db.scalars(cloud_stmt).all()
        runtime_bindings = db.scalars(runtime_stmt).all()
        items = [
            ApplicationService._to_resource_binding_item(db, binding)
            for binding in [*cloud_bindings, *runtime_bindings]
        ]
        return sorted(
            items,
            key=lambda item: item.created_at.timestamp() if item.created_at else 0,
            reverse=True,
        )

    @staticmethod
    def list_resource_candidates(
        db: Session,
        *,
        cloud_resource_ids: set[int] | None = None,
        kubernetes_user: User | None = None,
        target_type: str,
        page: int = 1,
        page_size: int = 20,
        keyword: Optional[str] = None,
        resource_type: Optional[str] = None,
        cluster_id: Optional[int] = None,
        namespace: Optional[str] = None,
    ) -> Page[ResourceCandidate]:
        offset = (page - 1) * page_size
        if target_type == "cloud_resource":
            stmt = select(CloudResource, CloudAccount.name).join(CloudAccount, CloudAccount.id == CloudResource.account_id).where(resource_display_condition())
            if cloud_resource_ids is not None:
                stmt = stmt.where(CloudResource.id.in_(cloud_resource_ids))
            if keyword:
                like = f"%{keyword.strip()}%"
                stmt = stmt.where(
                    or_(
                        CloudResource.instance_name.ilike(like),
                        CloudResource.instance_id.ilike(like),
                        CloudResource.private_ip.ilike(like),
                        CloudResource.public_ip.ilike(like),
                    )
                )
            if resource_type:
                stmt = stmt.where(func.upper(CloudResource.resource_type) == resource_type.strip().upper())
            total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
            rows = db.execute(stmt.order_by(CloudResource.sync_time.desc()).offset(offset).limit(page_size)).all()
            items = [
                ResourceCandidate(
                    id=f"cloud_resource:{resource.id}",
                    numeric_id=resource.id,
                    target_type="cloud_resource",
                    name=resource.instance_name or resource.instance_id,
                    display_type=resource.resource_type,
                    status=resource.status,
                    subtitle=f"{account_name} / {resource.region or '-'} / {resource.private_ip or resource.public_ip or '-'}",
                    meta={
                        "resource_id": resource.id,
                        "cloud_type": resource.cloud_type,
                        "resource_type": resource.resource_type,
                        "instance_id": resource.instance_id,
                        "account_name": account_name,
                    },
                )
                for resource, account_name in rows
            ]
            return Page.create(items, total=total, page=page, page_size=page_size)
        if target_type == "k8s_cluster":
            stmt = select(K8sCluster)
            if kubernetes_user is not None:
                cluster_ids = KubernetesAccessService.inventory_cluster_ids(db, kubernetes_user)
                if cluster_ids is not None:
                    stmt = stmt.where(K8sCluster.id.in_(cluster_ids))
            if keyword:
                stmt = stmt.where(K8sCluster.name.ilike(f"%{keyword.strip()}%"))
            total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
            clusters = db.scalars(stmt.order_by(K8sCluster.updated_at.desc()).offset(offset).limit(page_size)).all()
            items = [
                ResourceCandidate(
                    id=f"k8s_cluster:{cluster.id}",
                    numeric_id=cluster.id,
                    target_type="k8s_cluster",
                    name=cluster.name,
                    display_type="K8S集群",
                    status=cluster.status,
                    subtitle=cluster.cluster_type,
                    meta={"k8s_cluster_id": cluster.id, "cluster_type": cluster.cluster_type},
                )
                for cluster in clusters
            ]
            return Page.create(items, total=total, page=page, page_size=page_size)
        if target_type == "k8s_namespace":
            stmt = select(K8sNamespace, K8sCluster.name).join(K8sCluster, K8sCluster.id == K8sNamespace.cluster_id)
            if kubernetes_user is not None:
                scope_filter = KubernetesAccessService.sql_scope_filter(
                    db, kubernetes_user, K8sNamespace.cluster_id, K8sNamespace.name,
                )
                if scope_filter is not None:
                    stmt = stmt.where(scope_filter)
            if cluster_id:
                stmt = stmt.where(K8sNamespace.cluster_id == cluster_id)
            if namespace:
                stmt = stmt.where(K8sNamespace.name == namespace)
            if keyword:
                like = f"%{keyword.strip()}%"
                stmt = stmt.where(or_(K8sNamespace.name.ilike(like), K8sCluster.name.ilike(like)))
            total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
            rows = db.execute(stmt.order_by(K8sCluster.name.asc(), K8sNamespace.name.asc()).offset(offset).limit(page_size)).all()
            items = [
                ResourceCandidate(
                    id=f"k8s_namespace:{ns.cluster_id}:{ns.name}",
                    numeric_id=ns.id,
                    target_type="k8s_namespace",
                    name=f"{cluster_name}/{ns.name}",
                    display_type="Namespace",
                    status=ns.status,
                    subtitle=cluster_name,
                    meta={"k8s_cluster_id": ns.cluster_id, "namespace": ns.name, "cluster_name": cluster_name},
                )
                for ns, cluster_name in rows
            ]
            return Page.create(items, total=total, page=page, page_size=page_size)
        if target_type == "k8s_deployment":
            stmt = select(K8sDeployment, K8sCluster.name).join(K8sCluster, K8sCluster.id == K8sDeployment.cluster_id)
            if kubernetes_user is not None:
                scope_filter = KubernetesAccessService.sql_scope_filter(
                    db, kubernetes_user, K8sDeployment.cluster_id, K8sDeployment.namespace,
                )
                if scope_filter is not None:
                    stmt = stmt.where(scope_filter)
            if cluster_id:
                stmt = stmt.where(K8sDeployment.cluster_id == cluster_id)
            if namespace:
                stmt = stmt.where(K8sDeployment.namespace == namespace)
            if keyword:
                like = f"%{keyword.strip()}%"
                stmt = stmt.where(or_(K8sDeployment.name.ilike(like), K8sDeployment.namespace.ilike(like), K8sCluster.name.ilike(like)))
            total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
            rows = db.execute(stmt.order_by(K8sDeployment.updated_at.desc()).offset(offset).limit(page_size)).all()
            items = [
                ResourceCandidate(
                    id=f"k8s_deployment:{deployment.id}",
                    numeric_id=deployment.id,
                    target_type="k8s_deployment",
                    name=f"{deployment.namespace}/{deployment.name}",
                    display_type="Deployment",
                    status=deployment.status,
                    subtitle=f"{cluster_name} / ready {deployment.ready_replicas or 0}/{deployment.replicas or 0}",
                    meta={
                        "k8s_deployment_id": deployment.id,
                        "k8s_cluster_id": deployment.cluster_id,
                        "namespace": deployment.namespace,
                        "cluster_name": cluster_name,
                    },
                )
                for deployment, cluster_name in rows
            ]
            return Page.create(items, total=total, page=page, page_size=page_size)
        if target_type == "k8s_service":
            stmt = select(K8sServiceResource, K8sCluster.name).join(K8sCluster, K8sCluster.id == K8sServiceResource.cluster_id)
            if kubernetes_user is not None:
                scope_filter = KubernetesAccessService.sql_scope_filter(
                    db, kubernetes_user, K8sServiceResource.cluster_id, K8sServiceResource.namespace,
                )
                if scope_filter is not None:
                    stmt = stmt.where(scope_filter)
            if cluster_id:
                stmt = stmt.where(K8sServiceResource.cluster_id == cluster_id)
            if namespace:
                stmt = stmt.where(K8sServiceResource.namespace == namespace)
            if keyword:
                like = f"%{keyword.strip()}%"
                stmt = stmt.where(or_(K8sServiceResource.name.ilike(like), K8sServiceResource.namespace.ilike(like), K8sCluster.name.ilike(like)))
            total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
            rows = db.execute(stmt.order_by(K8sServiceResource.updated_at.desc()).offset(offset).limit(page_size)).all()
            items = [
                ResourceCandidate(
                    id=f"k8s_service:{service.id}",
                    numeric_id=service.id,
                    target_type="k8s_service",
                    name=f"{service.namespace}/{service.name}",
                    display_type="Service",
                    status=service.status,
                    subtitle=f"{cluster_name} / {service.service_type or '-'} / {service.cluster_ip or '-'}",
                    meta={
                        "k8s_service_id": service.id,
                        "k8s_cluster_id": service.cluster_id,
                        "namespace": service.namespace,
                        "cluster_name": cluster_name,
                    },
                )
                for service, cluster_name in rows
            ]
            return Page.create(items, total=total, page=page, page_size=page_size)
        if target_type == "k8s_ingress":
            stmt = select(K8sIngressResource, K8sCluster.name).join(K8sCluster, K8sCluster.id == K8sIngressResource.cluster_id)
            if kubernetes_user is not None:
                scope_filter = KubernetesAccessService.sql_scope_filter(
                    db, kubernetes_user, K8sIngressResource.cluster_id, K8sIngressResource.namespace,
                )
                if scope_filter is not None:
                    stmt = stmt.where(scope_filter)
            if cluster_id:
                stmt = stmt.where(K8sIngressResource.cluster_id == cluster_id)
            if namespace:
                stmt = stmt.where(K8sIngressResource.namespace == namespace)
            if keyword:
                like = f"%{keyword.strip()}%"
                stmt = stmt.where(or_(K8sIngressResource.name.ilike(like), K8sIngressResource.namespace.ilike(like), K8sCluster.name.ilike(like)))
            total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
            rows = db.execute(stmt.order_by(K8sIngressResource.updated_at.desc()).offset(offset).limit(page_size)).all()
            items = [
                ResourceCandidate(
                    id=f"k8s_ingress:{ingress.id}",
                    numeric_id=ingress.id,
                    target_type="k8s_ingress",
                    name=f"{ingress.namespace}/{ingress.name}",
                    display_type="Ingress",
                    status=ingress.status,
                    subtitle=f"{cluster_name} / {', '.join(ingress.hosts or []) or ingress.address or '-'}",
                    meta={
                        "k8s_ingress_id": ingress.id,
                        "k8s_cluster_id": ingress.cluster_id,
                        "namespace": ingress.namespace,
                        "cluster_name": cluster_name,
                    },
                )
                for ingress, cluster_name in rows
            ]
            return Page.create(items, total=total, page=page, page_size=page_size)
        raise AppException("不支持的资源候选类型", status_code=422)

    # ---- topology -------------------------------------------------------- #
    @staticmethod
    def build_topology(
        db: Session,
        app_id: int,
        *,
        cloud_resource_ids: set[int] | None = None,
        kubernetes_user: User | None = None,
    ) -> ApplicationTopologyData:
        app_item = ApplicationService.get_application_item(db, app_id)
        envs: list[EnvironmentItem] = []
        page = 1
        page_size = 200
        while True:
            env_page = ApplicationService.list_environments(db, application_id=app_id, page=page, page_size=page_size)
            envs.extend(env_page.items)
            if len(envs) >= env_page.total or not env_page.items:
                break
            page += 1
        resources = ApplicationService.list_resource_bindings(
            db,
            app_id=app_id,
            cloud_resource_ids=cloud_resource_ids,
            kubernetes_user=kubernetes_user,
        )
        nodes: list[TopologyNode] = [
            TopologyNode(
                id=f"app:{app_item.id}",
                label=app_item.name,
                node_type="application",
                status=app_item.status,
                level=0,
                data=app_item.model_dump(mode="json"),
            )
        ]
        edges: list[TopologyEdge] = []
        env_by_id = {env.id: env for env in envs}
        for env in envs:
            env_node_id = f"env:{env.id}"
            nodes.append(
                TopologyNode(
                    id=env_node_id,
                    label=env.name,
                    node_type="environment",
                    status=env.status,
                    level=1,
                    data=env.model_dump(mode="json"),
                )
            )
            edges.append(
                TopologyEdge(
                    id=f"edge:app:{app_item.id}:env:{env.id}",
                    source=f"app:{app_item.id}",
                    target=env_node_id,
                    label="包含环境",
                    edge_type="contains",
                )
            )
        for resource in resources:
            resource_node_id = f"binding:{resource.id}"
            nodes.append(
                TopologyNode(
                    id=resource_node_id,
                    label=resource.name,
                    node_type=resource.target_type,
                    status=resource.status,
                    level=2,
                    data=resource.model_dump(mode="json"),
                )
            )
            env = env_by_id.get(resource.environment_id)
            if env:
                edges.append(
                    TopologyEdge(
                        id=f"edge:env:{env.id}:binding:{resource.id}",
                        source=f"env:{env.id}",
                        target=resource_node_id,
                        label=resource.relation_type or "绑定资源",
                        edge_type="binds",
                    )
                )
        stats = {
            "applications": 1,
            "environments": len(envs),
            "resources": len(resources),
            "cloud_resources": len([r for r in resources if r.target_type == "cloud_resource"]),
            "k8s_resources": len([r for r in resources if r.target_type.startswith("k8s_")]),
            "nodes": len(nodes),
            "edges": len(edges),
        }
        return ApplicationTopologyData(
            application=app_item,
            environments=envs,
            resources=resources,
            nodes=nodes,
            edges=edges,
            stats=stats,
        )

    # ---- delivery chain -------------------------------------------------- #
    @staticmethod
    def list_application_pipelines(
        db: Session,
        *,
        app_id: int,
        page: int = 1,
        page_size: int = 20,
        environment_id: Optional[int] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> Page[ApplicationPipelineItem]:
        if not ApplicationService.get_application(db, app_id):
            raise AppException("应用不存在", status_code=404)
        stmt = (
            select(Pipeline, CIPlatform.name, CIPlatform.platform_type, Environment.name)
            .join(CIPlatform, CIPlatform.id == Pipeline.ci_platform_id)
            .outerjoin(Environment, Environment.id == Pipeline.environment_id)
            .where(Pipeline.application_id == app_id)
        )
        if environment_id:
            stmt = stmt.where(Pipeline.environment_id == environment_id)
        if status:
            stmt = stmt.where(Pipeline.status == status)
        if keyword:
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(or_(Pipeline.name.ilike(like), Pipeline.pipeline_key.ilike(like)))
        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        rows = db.execute(
            stmt.order_by(Pipeline.updated_at.desc(), Pipeline.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        pipeline_ids = [pipeline.id for pipeline, *_ in rows]
        build_counts = {}
        if pipeline_ids:
            build_counts = {
                pid: count
                for pid, count in db.execute(
                    select(PipelineBuild.pipeline_id, func.count(PipelineBuild.id))
                    .where(PipelineBuild.pipeline_id.in_(pipeline_ids))
                    .group_by(PipelineBuild.pipeline_id)
                ).all()
            }
        items = [
            ApplicationPipelineItem(
                id=pipeline.id,
                application_id=pipeline.application_id,
                environment_id=pipeline.environment_id,
                environment_name=env_name,
                ci_platform_id=pipeline.ci_platform_id,
                platform_name=platform_name,
                platform_type=platform_type,
                name=pipeline.name,
                pipeline_key=pipeline.pipeline_key,
                default_branch=pipeline.default_branch,
                status=pipeline.status,
                last_build_number=pipeline.last_build_number,
                last_build_status=pipeline.last_build_status,
                last_build_time=pipeline.last_build_time,
                build_count=build_counts.get(pipeline.id, 0),
                created_at=pipeline.created_at,
                updated_at=pipeline.updated_at,
            )
            for pipeline, platform_name, platform_type, env_name in rows
        ]
        return Page.create(items, total=total, page=page, page_size=page_size)

    @staticmethod
    def attach_pipeline(
        db: Session,
        *,
        app_id: int,
        pipeline_id: int,
        environment_id: Optional[int] = None,
        operator_id: Optional[int] = None,
    ) -> Pipeline:
        app = ApplicationService.get_application(db, app_id)
        if not app:
            raise AppException("应用不存在", status_code=404)
        pipeline = db.get(Pipeline, pipeline_id)
        if not pipeline:
            raise AppException("流水线不存在", status_code=404)
        if environment_id:
            ApplicationService._ensure_environment(db, app_id, environment_id)
        pipeline.application_id = app_id
        pipeline.environment_id = environment_id
        ApplicationService.create_audit_log(
            db,
            application_id=app_id,
            environment_id=environment_id,
            operator_id=operator_id,
            action="pipeline.attach",
            target_type="pipeline",
            target_id=str(pipeline.id),
            summary=f"关联流水线 {pipeline.name}",
            detail={"pipeline_key": pipeline.pipeline_key},
        )
        db.commit()
        db.refresh(pipeline)
        return pipeline

    @staticmethod
    def detach_pipeline(
        db: Session,
        *,
        app_id: int,
        pipeline_id: int,
        operator_id: Optional[int] = None,
    ) -> None:
        pipeline = db.get(Pipeline, pipeline_id)
        if not pipeline or pipeline.application_id != app_id:
            raise AppException("流水线关联不存在", status_code=404)
        env_id = pipeline.environment_id
        ApplicationService.create_audit_log(
            db,
            application_id=app_id,
            environment_id=env_id,
            operator_id=operator_id,
            action="pipeline.detach",
            target_type="pipeline",
            target_id=str(pipeline.id),
            summary=f"解除流水线 {pipeline.name} 关联",
            detail={"pipeline_key": pipeline.pipeline_key},
        )
        pipeline.application_id = None
        pipeline.environment_id = None
        db.commit()

    @staticmethod
    def _ensure_application_pipeline(
        db: Session,
        *,
        app_id: int,
        pipeline_id: int,
        environment_id: Optional[int] = None,
    ) -> Pipeline:
        pipeline = db.get(Pipeline, pipeline_id)
        if not pipeline:
            raise AppException("流水线不存在", status_code=404)
        if pipeline.application_id != app_id:
            raise AppException("流水线未关联该应用", status_code=400)
        if environment_id and pipeline.environment_id and pipeline.environment_id != environment_id:
            raise AppException("流水线关联环境与发布环境不一致", status_code=400)
        return pipeline

    @staticmethod
    def _to_release_item(
        release: ReleaseProcess,
        *,
        env_name: Optional[str] = None,
        pipeline_name: Optional[str] = None,
        creator_name: Optional[str] = None,
    ) -> ApplicationReleaseItem:
        return ApplicationReleaseItem(
            id=release.id,
            application_id=release.application_id,
            environment_id=release.environment_id,
            environment_name=env_name,
            pipeline_id=release.pipeline_id,
            pipeline_name=pipeline_name,
            release_type=release.release_type,
            status=release.status,
            approval_status=release.approval_status,
            rollback_status=getattr(release, "rollback_status", "none"),
            created_by=release.created_by,
            creator_name=creator_name,
            approved_by=release.approved_by,
            version=release.version,
            branch=release.branch,
            build_number=release.build_number,
            release_notes=release.release_notes,
            started_at=release.started_at,
            completed_at=release.completed_at,
            duration_seconds=release.duration_seconds,
            created_at=release.created_at,
            updated_at=release.updated_at,
        )

    @staticmethod
    def get_application_release_item(db: Session, *, app_id: int, release_id: int) -> ApplicationReleaseItem:
        row = db.execute(
            select(ReleaseProcess, Environment.name, Pipeline.name, User.username)
            .join(Environment, Environment.id == ReleaseProcess.environment_id)
            .outerjoin(Pipeline, Pipeline.id == ReleaseProcess.pipeline_id)
            .outerjoin(User, User.id == ReleaseProcess.created_by)
            .where(ReleaseProcess.application_id == app_id, ReleaseProcess.id == release_id)
        ).first()
        if row is None:
            raise AppException("发布记录不存在", status_code=404)
        release, env_name, pipeline_name, creator_name = row
        return ApplicationService._to_release_item(
            release,
            env_name=env_name,
            pipeline_name=pipeline_name,
            creator_name=creator_name,
        )

    @staticmethod
    def list_application_releases(
        db: Session,
        *,
        app_id: int,
        page: int = 1,
        page_size: int = 20,
        environment_id: Optional[int] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> Page[ApplicationReleaseItem]:
        if not ApplicationService.get_application(db, app_id):
            raise AppException("应用不存在", status_code=404)
        stmt = (
            select(ReleaseProcess, Environment.name, Pipeline.name, User.username)
            .join(Environment, Environment.id == ReleaseProcess.environment_id)
            .outerjoin(Pipeline, Pipeline.id == ReleaseProcess.pipeline_id)
            .outerjoin(User, User.id == ReleaseProcess.created_by)
            .where(ReleaseProcess.application_id == app_id)
        )
        if environment_id:
            stmt = stmt.where(ReleaseProcess.environment_id == environment_id)
        if status:
            stmt = stmt.where(ReleaseProcess.status == status)
        if keyword:
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(or_(ReleaseProcess.version.ilike(like), ReleaseProcess.branch.ilike(like), ReleaseProcess.release_notes.ilike(like)))
        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        rows = db.execute(
            stmt.order_by(ReleaseProcess.created_at.desc(), ReleaseProcess.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [
            ApplicationService._to_release_item(
                release,
                env_name=env_name,
                pipeline_name=pipeline_name,
                creator_name=creator_name,
            )
            for release, env_name, pipeline_name, creator_name in rows
        ]
        return Page.create(items, total=total, page=page, page_size=page_size)

    @staticmethod
    def create_release_record(
        db: Session,
        *,
        app_id: int,
        payload: ApplicationReleaseCreate,
        operator_id: int,
    ) -> ApplicationReleaseItem:
        ApplicationService._ensure_environment(db, app_id, payload.environment_id)
        if payload.pipeline_id:
            ApplicationService._ensure_application_pipeline(
                db,
                app_id=app_id,
                pipeline_id=payload.pipeline_id,
                environment_id=payload.environment_id,
            )
        started_at = payload.started_at
        completed_at = payload.completed_at
        duration_seconds = payload.duration_seconds
        if duration_seconds is None and started_at and completed_at:
            duration_seconds = max(0, int((completed_at - started_at).total_seconds()))
        release = ReleaseService.create_release(
            db=db,
            application_id=app_id,
            environment_id=payload.environment_id,
            created_by=operator_id,
            release_type=payload.release_type,
            strategy_id=payload.strategy_id,
            pipeline_id=payload.pipeline_id,
            release_notes=payload.release_notes,
            version=payload.version,
            branch=payload.branch,
            build_number=payload.build_number,
            status=payload.status,
            approval_status=payload.approval_status,
            started_at=started_at,
            completed_at=completed_at,
            duration_seconds=duration_seconds,
            config=payload.config,
        )
        ApplicationService.create_audit_log(
            db,
            application_id=app_id,
            environment_id=payload.environment_id,
            operator_id=operator_id,
            action="release.create",
            target_type="release",
            target_id=str(release.id),
            summary=f"创建发布记录 {payload.version or payload.build_number or release.id}",
            detail={"status": release.status, "pipeline_id": release.pipeline_id},
        )
        db.commit()
        return ApplicationService.get_application_release_item(db, app_id=app_id, release_id=release.id)

    @staticmethod
    def update_release_record(
        db: Session,
        *,
        app_id: int,
        release_id: int,
        payload: ApplicationReleaseUpdate,
        operator_id: int,
    ) -> ApplicationReleaseItem:
        release = db.get(ReleaseProcess, release_id)
        if not release or release.application_id != app_id:
            raise AppException("发布记录不存在", status_code=404)
        data = payload.model_dump(exclude_unset=True)
        if not data:
            return ApplicationService.get_application_release_item(db, app_id=app_id, release_id=release_id)
        if "environment_id" in data:
            ApplicationService._ensure_environment(db, app_id, data["environment_id"])
        target_env_id = data.get("environment_id", release.environment_id)
        if "pipeline_id" in data and data["pipeline_id"]:
            ApplicationService._ensure_application_pipeline(
                db,
                app_id=app_id,
                pipeline_id=data["pipeline_id"],
                environment_id=target_env_id,
            )
        if data.get("duration_seconds") is None and data.get("started_at") and data.get("completed_at"):
            data["duration_seconds"] = max(0, int((data["completed_at"] - data["started_at"]).total_seconds()))
        changes: dict[str, Any] = {}
        for field, value in data.items():
            if hasattr(release, field) and getattr(release, field) != value:
                changes[field] = {
                    "old": ApplicationService._audit_value(field, getattr(release, field)),
                    "new": ApplicationService._audit_value(field, value),
                }
                setattr(release, field, value)
        if changes:
            ReleaseService.add_history(
                db=db,
                release_id=release.id,
                action="update",
                actor_id=operator_id,
                status=release.status,
                message="发布记录已更新",
                details={"changes": changes},
            )
            ApplicationService.create_audit_log(
                db,
                application_id=app_id,
                environment_id=release.environment_id,
                operator_id=operator_id,
                action="release.update",
                target_type="release",
                target_id=str(release.id),
                summary=f"更新发布记录 {release.version or release.build_number or release.id}",
                detail={"changes": changes},
            )
            db.commit()
            db.refresh(release)
        return ApplicationService.get_application_release_item(db, app_id=app_id, release_id=release_id)

    @staticmethod
    def request_release_rollback(
        db: Session,
        *,
        app_id: int,
        release_id: int,
        payload: ApplicationReleaseRollbackCreate,
        operator_id: int,
    ) -> ApplicationReleaseItem:
        release = db.get(ReleaseProcess, release_id)
        if not release or release.application_id != app_id:
            raise AppException("发布记录不存在", status_code=404)
        pipeline_id = payload.pipeline_id or release.pipeline_id
        if pipeline_id:
            ApplicationService._ensure_application_pipeline(
                db,
                app_id=app_id,
                pipeline_id=pipeline_id,
                environment_id=release.environment_id,
            )
        release.rollback_status = "requested"
        db.commit()
        rollback = ReleaseService.create_release(
            db=db,
            application_id=app_id,
            environment_id=release.environment_id,
            created_by=operator_id,
            release_type="rollback",
            pipeline_id=pipeline_id,
            release_notes=payload.release_notes or payload.reason or "回滚请求",
            version=payload.to_version,
            status="pending",
            approval_status="pending",
            config={
                "rollback_from_release_id": release.id,
                "from_version": release.version,
                "to_version": payload.to_version,
                "reason": payload.reason,
            },
        )
        ReleaseService.add_history(
            db=db,
            release_id=release.id,
            action="rollback.request",
            actor_id=operator_id,
            status="requested",
            message=payload.reason or "已提交回滚请求",
            details={"rollback_release_id": rollback.id, "to_version": payload.to_version},
        )
        ApplicationService.create_audit_log(
            db,
            application_id=app_id,
            environment_id=release.environment_id,
            operator_id=operator_id,
            action="release.rollback.request",
            target_type="release",
            target_id=str(release.id),
            summary=f"提交回滚请求 {release.version or release.id} -> {payload.to_version}",
            detail={"rollback_release_id": rollback.id, "reason": payload.reason},
        )
        db.commit()
        return ApplicationService.get_application_release_item(db, app_id=app_id, release_id=rollback.id)

    # ---- monitoring ------------------------------------------------------ #
    @staticmethod
    def _shared_monitoring_source(db: Session, datasource_id: int, provider_type: str):
        from app.models.monitoring import MonitorDatasource
        source = db.get(MonitorDatasource, datasource_id)
        if not source or source.is_deleted or not source.enabled:
            raise AppException("共享监控数据源已停用或不存在", status_code=400)
        if source.datasource_type != provider_type:
            raise AppException("共享数据源类型与应用集成不一致", status_code=400)
        # Copy transport fields before any worker thread; never mutate the integration
        # or persist decrypted shared credentials on an application record.
        from types import SimpleNamespace
        return SimpleNamespace(**{key: getattr(source, key) for key in
            ("base_url", "auth_type", "token_encrypted", "username", "password_encrypted")})

    @staticmethod
    def _check_monitoring_reference(db: Session, datasource_id: int, provider_type: str, operator_id: int | None):
        from app.services.rbac_service import RBACService
        if not operator_id or not RBACService.check_permission(db, operator_id, "monitor", "view"):
            raise AppException("引用共享数据源需要监控查看权限", status_code=403)
        return ApplicationService._shared_monitoring_source(db, datasource_id, provider_type)

    @staticmethod
    def _to_monitoring_integration_item(
        integration: ApplicationMonitoringIntegration,
    ) -> ApplicationMonitoringIntegrationItem:
        return ApplicationMonitoringIntegrationItem(
            id=integration.id,
            application_id=integration.application_id,
            provider_type=integration.provider_type,
            name=integration.name,
            datasource_id=(integration.config or {}).get("datasource_id"),
            base_url_configured=bool(integration.base_url),
            api_token_configured=bool(integration.api_token),
            config_configured=bool(integration.config),
            status=integration.status,
            connection_failed=integration.status == "error",
            created_at=integration.created_at,
            updated_at=integration.updated_at,
        )

    @staticmethod
    def _assert_unique_monitoring_integration(
        db: Session,
        *,
        application_id: int,
        provider_type: str,
        name: str,
        exclude_id: Optional[int] = None,
    ) -> None:
        stmt = select(ApplicationMonitoringIntegration).where(
            ApplicationMonitoringIntegration.application_id == application_id,
            ApplicationMonitoringIntegration.provider_type == provider_type,
            ApplicationMonitoringIntegration.name == name,
        )
        if exclude_id:
            stmt = stmt.where(ApplicationMonitoringIntegration.id != exclude_id)
        if db.scalar(stmt):
            raise AppException("同一应用下监控集成名称已存在", status_code=409)

    @staticmethod
    def list_monitoring_integrations(
        db: Session,
        *,
        app_id: int,
    ) -> list[ApplicationMonitoringIntegrationItem]:
        if not ApplicationService.get_application(db, app_id):
            raise AppException("应用不存在", status_code=404)
        integrations = db.scalars(
            select(ApplicationMonitoringIntegration)
            .where(ApplicationMonitoringIntegration.application_id == app_id)
            .order_by(ApplicationMonitoringIntegration.provider_type.asc(), ApplicationMonitoringIntegration.id.desc())
        ).all()
        return [ApplicationService._to_monitoring_integration_item(item) for item in integrations]

    @staticmethod
    def create_monitoring_integration(
        db: Session,
        *,
        app_id: int,
        payload: ApplicationMonitoringIntegrationCreate,
        operator_id: Optional[int] = None,
    ) -> ApplicationMonitoringIntegrationItem:
        if not ApplicationService.get_application(db, app_id):
            raise AppException("应用不存在", status_code=404)
        ApplicationService._assert_unique_monitoring_integration(
            db,
            application_id=app_id,
            provider_type=payload.provider_type,
            name=payload.name,
        )
        config = dict(payload.config or {})
        if "datasource_id" in config:
            raise AppException("请使用共享数据源选择字段", status_code=400)
        if payload.datasource_id:
            ApplicationService._check_monitoring_reference(db, payload.datasource_id, payload.provider_type, operator_id)
            config["datasource_id"] = payload.datasource_id
        integration = ApplicationMonitoringIntegration(
            application_id=app_id,
            provider_type=payload.provider_type,
            name=payload.name,
            base_url=str(payload.base_url) if payload.base_url else "",
            api_token=payload.api_token,
            status=payload.status,
            config=config,
        )
        db.add(integration)
        db.flush()
        ApplicationService.create_audit_log(
            db,
            application_id=app_id,
            operator_id=operator_id,
            action="monitoring.integration.create",
            target_type="monitoring_integration",
            target_id=str(integration.id),
            summary=f"创建监控集成 {integration.name}",
            detail={
                "provider_type": integration.provider_type,
                "base_url_configured": bool(integration.base_url),
                "api_token_configured": bool(integration.api_token),
                "config_configured": bool(integration.config),
            },
        )
        db.commit()
        db.refresh(integration)
        return ApplicationService._to_monitoring_integration_item(integration)

    @staticmethod
    def update_monitoring_integration(
        db: Session,
        *,
        app_id: int,
        integration_id: int,
        payload: ApplicationMonitoringIntegrationUpdate,
        operator_id: Optional[int] = None,
    ) -> ApplicationMonitoringIntegrationItem:
        integration = db.get(ApplicationMonitoringIntegration, integration_id)
        if not integration or integration.application_id != app_id:
            raise AppException("监控集成不存在", status_code=404)
        data = payload.model_dump(exclude_unset=True)
        if not data:
            return ApplicationService._to_monitoring_integration_item(integration)
        provider_type = data.get("provider_type", integration.provider_type)
        name = data.get("name", integration.name)
        ApplicationService._assert_unique_monitoring_integration(
            db,
            application_id=app_id,
            provider_type=provider_type,
            name=name,
            exclude_id=integration.id,
        )
        old_reference = (integration.config or {}).get("datasource_id")
        reference = data.pop("datasource_id", old_reference)
        config = dict(data.get("config") or integration.config or {})
        if "config" in data and "datasource_id" in (data["config"] or {}):
            raise AppException("请使用共享数据源选择字段", status_code=400)
        config.pop("datasource_id", None)
        if reference:
            if data.get("base_url") or data.get("api_token"):
                raise AppException("共享数据源不接受独立连接凭据", status_code=400)
            if reference != old_reference or provider_type != integration.provider_type:
                ApplicationService._check_monitoring_reference(db, reference, provider_type, operator_id)
            else:
                ApplicationService._shared_monitoring_source(db, reference, provider_type)
            config["datasource_id"] = reference
            data.update(base_url="", api_token="")
        elif old_reference and not data.get("base_url"):
            raise AppException("切换为独立连接需要填写地址", status_code=400)
        data["config"] = config
        changes: dict[str, Any] = {}
        for field, value in data.items():
            if field == "base_url" and value is not None:
                value = str(value)
            if hasattr(integration, field) and value is not None and getattr(integration, field) != value:
                changes[field] = {
                    "old": ApplicationService._audit_value(field, getattr(integration, field)),
                    "new": ApplicationService._audit_value(field, value),
                }
                setattr(integration, field, value)
        if changes:
            integration.last_error = None
            ApplicationService.create_audit_log(
                db,
                application_id=app_id,
                operator_id=operator_id,
                action="monitoring.integration.update",
                target_type="monitoring_integration",
                target_id=str(integration.id),
                summary=f"更新监控集成 {integration.name}",
                detail={"changes": changes},
            )
            db.commit()
            db.refresh(integration)
        return ApplicationService._to_monitoring_integration_item(integration)

    @staticmethod
    def delete_monitoring_integration(
        db: Session,
        *,
        app_id: int,
        integration_id: int,
        operator_id: Optional[int] = None,
    ) -> None:
        integration = db.get(ApplicationMonitoringIntegration, integration_id)
        if not integration or integration.application_id != app_id:
            raise AppException("监控集成不存在", status_code=404)
        ApplicationService.create_audit_log(
            db,
            application_id=app_id,
            operator_id=operator_id,
            action="monitoring.integration.delete",
            target_type="monitoring_integration",
            target_id=str(integration.id),
            summary=f"删除监控集成 {integration.name}",
            detail={
                "provider_type": integration.provider_type,
                "base_url_configured": bool(integration.base_url),
                "api_token_configured": bool(integration.api_token),
                "config_configured": bool(integration.config),
            },
        )
        db.delete(integration)
        db.commit()

    @staticmethod
    async def test_monitoring_integration(
        db: Session,
        *,
        app_id: int,
        integration_id: int,
    ) -> ApplicationMonitoringIntegrationItem:
        integration = db.get(ApplicationMonitoringIntegration, integration_id)
        if not integration or integration.application_id != app_id:
            raise AppException("监控集成不存在", status_code=404)
        from app.services.monitoring_service import MonitoringService
        probe_path = {
            "prometheus": "/-/ready",
            "grafana": "/api/health",
            "alertmanager": "/-/ready",
        }.get(integration.provider_type, "/")
        headers = {}
        if integration.api_token:
            headers["Authorization"] = f"Bearer {integration.api_token}"
        try:
            # This endpoint is an external-request primitive. Validate the
            # configured target and pin the checked address for the connection
            # so an application editor cannot use it for private, metadata or
            # DNS-rebinding requests.
            source = None
            if (integration.config or {}).get("datasource_id"):
                source = ApplicationService._shared_monitoring_source(db, integration.config["datasource_id"], integration.provider_type)
            else:
                guard_external_url(integration.base_url)

            def probe() -> None:
                with (MonitoringService._http_client(source, timeout=10) if source else external_http_client(integration.base_url, timeout=10)) as client:
                    response = resilient_external_request(client, "GET", probe_path, headers=headers)
                    response.raise_for_status()

            await asyncio.to_thread(probe)
            integration.status = "active"
            integration.last_error = None
        except Exception:  # noqa: BLE001 - never retain or return transport detail
            integration.status = "error"
            integration.last_error = "connection_failed"
            db.commit()
            raise AppException("监控集成连接失败", status_code=502)
        db.commit()
        db.refresh(integration)
        return ApplicationService._to_monitoring_integration_item(integration)

    @staticmethod
    def _prometheus_headers(integration: ApplicationMonitoringIntegration) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if integration.api_token:
            headers["Authorization"] = f"Bearer {integration.api_token}"
        return headers

    @staticmethod
    def _metric_float(result: dict[str, Any]) -> Optional[float]:
        values = result.get("value") or []
        if len(values) < 2:
            return None
        try:
            return float(values[1])
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _namespace_regex(resources: list[ResourceBindingItem]) -> str:
        namespaces = sorted({item.namespace for item in resources if item.namespace})
        if not namespaces:
            return ".*"
        return "|".join(re.escape(namespace) for namespace in namespaces)

    @staticmethod
    def _render_monitoring_template(template: str, replacements: dict[str, str]) -> str:
        rendered = template
        for placeholder, value in replacements.items():
            rendered = rendered.replace(f"{{{{{{{placeholder}}}}}}}", f"{{{value}}}")
            rendered = rendered.replace(f"{{{{{placeholder}}}}}", str(value))
            rendered = rendered.replace(f"{{{placeholder}}}", str(value))
        return rendered

    @staticmethod
    def _build_prometheus_queries(
        *,
        app: Application,
        resources: list[ResourceBindingItem],
        integration: ApplicationMonitoringIntegration,
    ) -> tuple[str, list[dict[str, str]]]:
        config = integration.config or {}
        namespace_regex = ApplicationService._namespace_regex(resources)
        replacements = {
            "application_name": app.name,
            "application_code": app.code,
            "namespace_regex": namespace_regex,
        }
        raw_label_selector = config.get("label_selector") or f'namespace=~"{namespace_regex}"'
        label_selector = ApplicationService._render_monitoring_template(str(raw_label_selector), replacements)
        replacements["label_selector"] = label_selector
        configured_queries = config.get("queries")
        if isinstance(configured_queries, dict) and configured_queries:
            queries: list[dict[str, str]] = []
            for key, raw_query in configured_queries.items():
                if not isinstance(raw_query, str) or not raw_query.strip():
                    continue
                query = ApplicationService._render_monitoring_template(raw_query, replacements)
                queries.append(
                    {
                        "key": str(key),
                        "name": str(config.get("labels", {}).get(key, key)) if isinstance(config.get("labels"), dict) else str(key),
                        "unit": str(config.get("units", {}).get(key, "value")) if isinstance(config.get("units"), dict) else "value",
                        "query": query,
                    }
                )
            return "custom", queries

        selector = label_selector
        return "namespace" if namespace_regex != ".*" else "global", [
            {
                "key": "cpu_usage_cores",
                "name": "CPU",
                "unit": "cores",
                "query": f'sum(rate(container_cpu_usage_seconds_total{{{selector},container!="",image!=""}}[5m]))',
            },
            {
                "key": "memory_working_set_bytes",
                "name": "内存",
                "unit": "bytes",
                "query": f'sum(container_memory_working_set_bytes{{{selector},container!="",image!=""}})',
            },
            {
                "key": "disk_usage_bytes",
                "name": "磁盘",
                "unit": "bytes",
                "query": f'sum(container_fs_usage_bytes{{{selector},container!="",image!=""}})',
            },
            {
                "key": "network_receive_bytes_per_second",
                "name": "网络流入",
                "unit": "bytes/s",
                "query": f'sum(rate(container_network_receive_bytes_total{{{selector}}}[5m]))',
            },
            {
                "key": "network_transmit_bytes_per_second",
                "name": "网络流出",
                "unit": "bytes/s",
                "query": f'sum(rate(container_network_transmit_bytes_total{{{selector}}}[5m]))',
            },
            {
                "key": "pod_running",
                "name": "运行Pod",
                "unit": "pods",
                "query": f'sum(kube_pod_status_phase{{{selector},phase="Running"}})',
            },
        ]

    @staticmethod
    async def _query_prometheus(
        integration: ApplicationMonitoringIntegration,
        query: str,
        source=None,
    ) -> Optional[float]:
        from app.services.monitoring_service import MonitoringService
        if not source:
            guard_external_url(integration.base_url)

        def query_once() -> dict[str, Any]:
            with (MonitoringService._http_client(source, timeout=15) if source else external_http_client(integration.base_url, timeout=15)) as client:
                response = resilient_external_request(
                    client,
                    "GET",
                    "/api/v1/query",
                    headers={"Accept":"application/json"} if source else ApplicationService._prometheus_headers(integration),
                    params={"query": query},
                )
                response.raise_for_status()
                return response.json()

        payload = await asyncio.to_thread(query_once)
        if payload.get("status") != "success":
            raise AppException(payload.get("error") or "Prometheus 查询失败", status_code=502)
        results = ((payload.get("data") or {}).get("result") or [])
        if not results:
            return None
        return ApplicationService._metric_float(results[0])

    @staticmethod
    async def get_monitoring_metrics(
        db: Session,
        *,
        app_id: int,
        provider_id: Optional[int] = None,
        environment_id: Optional[int] = None,
        cloud_resource_ids: set[int] | None = None,
        kubernetes_user: User | None = None,
    ) -> ApplicationMonitoringMetricsData:
        app = ApplicationService.get_application(db, app_id)
        if not app:
            raise AppException("应用不存在", status_code=404)
        resources = ApplicationService.list_resource_bindings(
            db,
            app_id=app_id,
            cloud_resource_ids=cloud_resource_ids,
            kubernetes_user=kubernetes_user,
        )
        if environment_id:
            ApplicationService._ensure_environment(db, app_id, environment_id)
            resources = [resource for resource in resources if resource.environment_id == environment_id]
        stmt = select(ApplicationMonitoringIntegration).where(
            ApplicationMonitoringIntegration.application_id == app_id,
            ApplicationMonitoringIntegration.provider_type == "prometheus",
        )
        if provider_id:
            stmt = stmt.where(ApplicationMonitoringIntegration.id == provider_id)
        else:
            stmt = stmt.where(ApplicationMonitoringIntegration.status != "inactive")
        integration = db.scalars(stmt.order_by(ApplicationMonitoringIntegration.id.desc())).first()
        if not integration:
            return ApplicationMonitoringMetricsData(
                application_id=app_id,
                status="unconfigured",
                scope="none",
                queried_at=utcnow(),
                message="未配置 Prometheus 监控集成",
            )

        scope, query_defs = ApplicationService._build_prometheus_queries(
            app=app,
            resources=resources,
            integration=integration,
        )
        metrics: list[ApplicationMonitoringMetricItem] = []
        any_success = False
        for query_def in query_defs:
            try:
                if (integration.config or {}).get("datasource_id"):
                    source = ApplicationService._shared_monitoring_source(db, integration.config["datasource_id"], integration.provider_type)
                    value = await ApplicationService._query_prometheus(integration, query_def["query"], source=source)
                else:
                    value = await ApplicationService._query_prometheus(integration, query_def["query"])
                metrics.append(
                    ApplicationMonitoringMetricItem(
                        key=query_def["key"],
                        name=query_def["name"],
                        unit=query_def["unit"],
                        value=value,
                        status="ok" if value is not None else "no_data",
                        query=query_def["query"],
                    )
                )
                any_success = True
            except Exception as exc:  # noqa: BLE001
                metrics.append(
                    ApplicationMonitoringMetricItem(
                        key=query_def["key"],
                        name=query_def["name"],
                        unit=query_def["unit"],
                        status="error",
                        query=query_def["query"],
                        error="监控查询失败",
                    )
                )
        integration.status = "active" if any_success else "error"
        integration.last_error = None if any_success else "所有 Prometheus 查询均失败"
        db.commit()
        return ApplicationMonitoringMetricsData(
            application_id=app_id,
            provider_id=integration.id,
            provider_name=integration.name,
            status="ok" if any_success else "error",
            scope=scope,
            queried_at=utcnow(),
            message=None if any_success else integration.last_error,
            metrics=metrics,
        )

    @staticmethod
    def _classify_health(status: Optional[str]) -> tuple[str, str]:
        value = (status or "").strip().lower()
        if value in {"running", "available", "active", "healthy", "success", "deployed", "synced"}:
            return "healthy", "资源状态正常"
        if value in {"stopped", "failed", "error", "unhealthy", "degraded", "crashloopbackoff"}:
            return "unhealthy", "资源处于异常或停止状态"
        if value in {"pending", "progressing", "building", "executing"}:
            return "warning", "资源处于变更中"
        return "unknown", "资源状态未知或未同步"

    @staticmethod
    def get_monitoring_summary(
        db: Session,
        *,
        app_id: int,
        cloud_resource_ids: set[int] | None = None,
        kubernetes_user: User | None = None,
    ) -> ApplicationMonitoringData:
        if not ApplicationService.get_application(db, app_id):
            raise AppException("应用不存在", status_code=404)
        resources = ApplicationService.list_resource_bindings(
            db,
            app_id=app_id,
            cloud_resource_ids=cloud_resource_ids,
            kubernetes_user=kubernetes_user,
        )
        integrations = ApplicationService.list_monitoring_integrations(db, app_id=app_id)
        health_items: list[ApplicationResourceHealthItem] = []
        counters = {"healthy": 0, "warning": 0, "unhealthy": 0, "unknown": 0}
        for resource in resources:
            health, reason = ApplicationService._classify_health(resource.status)
            counters[health] += 1
            health_items.append(
                ApplicationResourceHealthItem(
                    binding_id=resource.id,
                    environment_id=resource.environment_id,
                    target_type=resource.target_type,
                    name=resource.name,
                    display_type=resource.display_type,
                    status=resource.status,
                    health=health,
                    reason=reason,
                )
            )
        if counters["unhealthy"]:
            overall = "unhealthy"
        elif counters["warning"]:
            overall = "warning"
        elif counters["unknown"] and not counters["healthy"]:
            overall = "unknown"
        else:
            overall = "healthy"
        return ApplicationMonitoringData(
            application_id=app_id,
            health=overall,
            resource_total=len(resources),
            healthy=counters["healthy"],
            warning=counters["warning"],
            unhealthy=counters["unhealthy"],
            unknown=counters["unknown"],
            resources=health_items,
            integrations=integrations,
        )

    # ---- audit ----------------------------------------------------------- #
    @staticmethod
    def create_audit_log(
        db: Session,
        *,
        application_id: Optional[int],
        operator_id: Optional[int],
        action: str,
        summary: str,
        environment_id: Optional[int] = None,
        target_type: Optional[str] = None,
        target_id: Optional[str] = None,
        detail: Optional[dict[str, Any]] = None,
        request_id: Optional[str] = None,
        client_ip: Optional[str] = None,
    ) -> ApplicationAuditLog:
        log = ApplicationAuditLog(
            application_id=application_id,
            environment_id=environment_id,
            operator_id=operator_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            summary=summary,
            detail=detail,
            request_id=request_id,
            client_ip=client_ip,
        )
        db.add(log)
        return log

    @staticmethod
    def list_audit_logs(
        db: Session,
        *,
        page: int = 1,
        page_size: int = 20,
        application_id: Optional[int] = None,
        environment_id: Optional[int] = None,
        operator_id: Optional[int] = None,
        action: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> Page[dict[str, Any]]:
        stmt = select(ApplicationAuditLog, User.username).outerjoin(User, User.id == ApplicationAuditLog.operator_id)
        if application_id:
            stmt = stmt.where(ApplicationAuditLog.application_id == application_id)
        if environment_id:
            stmt = stmt.where(ApplicationAuditLog.environment_id == environment_id)
        if operator_id:
            stmt = stmt.where(ApplicationAuditLog.operator_id == operator_id)
        if action:
            stmt = stmt.where(ApplicationAuditLog.action == action)
        if keyword:
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(or_(ApplicationAuditLog.summary.ilike(like), ApplicationAuditLog.action.ilike(like)))
        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        rows = db.execute(
            stmt.order_by(ApplicationAuditLog.created_at.desc(), ApplicationAuditLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = []
        for log, operator_name in rows:
            items.append(
                {
                    "id": log.id,
                    "application_id": log.application_id,
                    "environment_id": log.environment_id,
                    "operator_id": log.operator_id,
                    "operator_name": operator_name,
                    "action": log.action,
                    "target_type": log.target_type,
                    "target_id": log.target_id,
                    "summary": log.summary,
                    "detail": log.detail,
                    "created_at": log.created_at,
                }
            )
        return Page.create(items, total=total, page=page, page_size=page_size)
