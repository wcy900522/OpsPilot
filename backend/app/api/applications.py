"""Application Center API endpoints."""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.audit_change import record_audit_change
from app.core.exceptions import AppException
from app.database.session import get_db
from app.models.application import Application
from app.models.application_monitoring import ApplicationMonitoringIntegration
from app.models.ci_platform import Pipeline
from app.models.environment import Environment
from app.models.user import User
from app.models.application_resource import ApplicationRuntimeBinding
from app.models.finops import ApplicationResourceBinding
from app.schemas.application import (
    ApplicationCreate,
    ApplicationItem,
    ApplicationMonitoringData,
    ApplicationMonitoringIntegrationCreate,
    ApplicationMonitoringIntegrationItem,
    ApplicationMonitoringMetricsData,
    ApplicationMonitoringIntegrationUpdate,
    ApplicationPipelineAttach,
    ApplicationPipelineItem,
    ApplicationReleaseCreate,
    ApplicationReleaseItem,
    ApplicationReleaseRollbackCreate,
    ApplicationReleaseUpdate,
    ApplicationTopologyData,
    ApplicationUpdate,
    EnvironmentCreate,
    EnvironmentItem,
    EnvironmentUpdate,
    ResourceBindingCreate,
    ResourceBindingItem,
    ResourceCandidate,
)
from app.schemas.common import ApiResponse, Page, ok
from app.services.application_service import ApplicationService
from app.services.finops_service import FinOpsService
from app.services.kubernetes_access_service import KubernetesAccessService
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/applications", tags=["应用中心 Application Center"])


def _audit_application_snapshot(app: Application) -> dict[str, Any]:
    """Keep lifecycle facts without copying application configuration."""
    return {
        "id": app.id,
        "name": app.name,
        "code": app.code,
        "owner_id": app.owner_id,
        "business_system_id": app.business_system_id,
        "service_type": app.service_type,
        "level": app.level,
        "criticality": app.criticality,
        "lifecycle_status": app.lifecycle_status,
        "status": app.status,
    }


def _audit_environment_snapshot(environment: Environment) -> dict[str, Any]:
    """Descriptions can contain deployment details, so retain lifecycle only."""
    return {
        "id": environment.id,
        "application_id": environment.application_id,
        "name": environment.name,
        "env_type": environment.env_type,
        "status": environment.status,
        "sort_order": environment.sort_order,
    }


def _audit_pipeline_attachment_snapshot(pipeline: Pipeline) -> dict[str, Any]:
    """A pipeline relationship audit must not expose remote selectors or branches."""
    return {
        "id": pipeline.id,
        "application_id": pipeline.application_id,
        "environment_id": pipeline.environment_id,
        "ci_platform_id": pipeline.ci_platform_id,
        "name": pipeline.name,
        "status": pipeline.status,
    }


def _audit_monitoring_integration_snapshot(
    integration: ApplicationMonitoringIntegration,
) -> dict[str, Any]:
    """Capture connection state without retaining an endpoint or credentials."""
    return {
        "id": integration.id,
        "application_id": integration.application_id,
        "provider_type": integration.provider_type,
        "name": integration.name,
        "base_url_configured": bool(integration.base_url),
        "api_token_configured": bool(integration.api_token),
        "config_configured": bool(integration.config),
        "status": integration.status,
        "connection_failed": integration.last_error == "connection_failed",
    }


def _audit_binding_snapshot(
    binding: ApplicationResourceBinding | ApplicationRuntimeBinding,
) -> dict[str, Any]:
    """Retain only relationship IDs so audit history cannot bypass live scope."""
    if isinstance(binding, ApplicationResourceBinding):
        return {
            "id": binding.id,
            "binding_source": "cloud",
            "application_id": binding.application_id,
            "environment_id": binding.environment_id,
            "target_type": "cloud_resource",
            "relation_type": binding.relation_role,
            "resource_id": binding.cloud_resource_id,
        }
    return {
        "id": binding.id,
        "binding_source": "runtime",
        "application_id": binding.application_id,
        "environment_id": binding.environment_id,
        "target_type": binding.target_type,
        "relation_type": binding.relation_type,
        "k8s_cluster_id": binding.k8s_cluster_id,
        "k8s_deployment_id": binding.k8s_deployment_id,
        "k8s_service_id": binding.k8s_service_id,
        "k8s_ingress_id": binding.k8s_ingress_id,
        "namespace_configured": bool(binding.namespace),
    }


def _audit_release_snapshot(item: ApplicationReleaseItem) -> dict[str, Any]:
    """Allowlisted lifecycle state without deployment selectors or notes."""
    return {
        "id": item.id,
        "application_id": item.application_id,
        "environment_id": item.environment_id,
        "pipeline_id": item.pipeline_id,
        "release_type": item.release_type,
        "status": item.status,
        "approval_status": item.approval_status,
        "rollback_status": item.rollback_status,
        "started_at": item.started_at.isoformat() if item.started_at else None,
        "completed_at": item.completed_at.isoformat() if item.completed_at else None,
        "duration_seconds": item.duration_seconds,
        "created_by": item.created_by,
        "approved_by": item.approved_by,
    }


def _ensure_finops_application_scope(db: Session, user: User, app_id: int) -> None:
    _, application_ids = FinOpsService.data_scope(db, user_id=user.id, role=user.role)
    FinOpsService.ensure_application_scope(app_id, application_ids)


def _ensure_binding_target_scope(db: Session, user: User, body: ResourceBindingCreate) -> None:
    """Require target-system scope before creating an application relationship.

    Application ownership alone must not turn the binding workflow into a way
    to discover or claim another team's CMDB or Kubernetes assets. Target
    normalization is deliberately shared with the write service, so an object
    ID cannot be paired with a forged cluster or Namespace.
    """
    ApplicationService._validate_binding_target(db, body)
    if body.target_type == "cloud_resource":
        RBACService.require_resource_access(db, user, body.resource_id, "view")
    elif body.target_type == "k8s_cluster":
        KubernetesAccessService.require_cluster(db, user, body.k8s_cluster_id, cluster_scoped=True)
    else:
        KubernetesAccessService.require_cluster(
            db, user, body.k8s_cluster_id, namespace=body.namespace,
        )


def _ensure_existing_binding_target_scope(
    db: Session,
    user: User,
    binding: ApplicationResourceBinding | ApplicationRuntimeBinding,
) -> None:
    """Apply the target-system scope before an existing relationship is changed."""
    if isinstance(binding, ApplicationResourceBinding):
        RBACService.require_resource_access(db, user, binding.cloud_resource_id, "view")
        return
    if binding.target_type == "k8s_cluster":
        KubernetesAccessService.require_cluster(db, user, binding.k8s_cluster_id, cluster_scoped=True)
        return
    if binding.k8s_cluster_id is None or not binding.namespace:
        raise AppException("运行时资源绑定缺少集群或 Namespace 范围", status_code=409)
    KubernetesAccessService.require_cluster(
        db, user, binding.k8s_cluster_id, namespace=binding.namespace,
    )


@router.get(
    "",
    response_model=ApiResponse[Page[ApplicationItem]],
    summary="应用列表（搜索/筛选/分页）",
)
def list_applications(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    skip: Optional[int] = Query(None, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="应用名称/编码/部门/业务线模糊搜索"),
    name: Optional[str] = Query(None),
    code: Optional[str] = Query(None),
    owner_id: Optional[int] = Query(None, ge=1),
    business_system_id: Optional[int] = Query(None, ge=1),
    department: Optional[str] = Query(None),
    business_line: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    created_start: Optional[datetime] = Query(None),
    created_end: Optional[datetime] = Query(None),
):
    _, application_ids = FinOpsService.data_scope(db, user_id=current_user.id, role=current_user.role)
    if limit is not None:
        page_size = limit
    if skip is not None:
        page = (skip // page_size) + 1
    return ok(
        ApplicationService.list_applications(
            db,
            application_ids=application_ids,
            page=page,
            page_size=page_size,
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
    )


@router.get(
    "/",
    response_model=ApiResponse[Page[ApplicationItem]],
    include_in_schema=False,
)
def list_applications_compat(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    skip: Optional[int] = Query(None, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=200),
    keyword: Optional[str] = Query(None),
    name: Optional[str] = Query(None),
    code: Optional[str] = Query(None),
    owner_id: Optional[int] = Query(None, ge=1),
    business_system_id: Optional[int] = Query(None, ge=1),
    department: Optional[str] = Query(None),
    business_line: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    created_start: Optional[datetime] = Query(None),
    created_end: Optional[datetime] = Query(None),
):
    return list_applications(
        db=db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        skip=skip,
        limit=limit,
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


@router.post(
    "",
    response_model=ApiResponse[ApplicationItem],
    summary="创建应用",
)
def create_application(
    body: ApplicationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "create")),
    request: Request = None,
):
    app = ApplicationService.create_application(
        db,
        payload=body,
        owner_id=body.owner_id or current_user.id,
        operator_id=current_user.id,
    )
    record_audit_change(
        request,
        entity="application",
        entity_id=app.id,
        before=None,
        after=_audit_application_snapshot(app),
    )
    return ok(ApplicationService.get_application_item(db, app.id), message="创建成功")


@router.post(
    "/",
    response_model=ApiResponse[ApplicationItem],
    include_in_schema=False,
)
def create_application_compat(
    body: ApplicationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "create")),
    request: Request = None,
):
    return create_application(body=body, db=db, current_user=current_user, request=request)


@router.get(
    "/environments",
    response_model=ApiResponse[Page[EnvironmentItem]],
    summary="环境列表（可跨应用查询）",
)
def list_all_environments(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    application_id: Optional[int] = Query(None, ge=1),
    keyword: Optional[str] = Query(None),
    name: Optional[str] = Query(None),
    env_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    _, application_ids = FinOpsService.data_scope(db, user_id=current_user.id, role=current_user.role)
    if application_id is not None:
        FinOpsService.ensure_application_scope(application_id, application_ids)
    return ok(
        ApplicationService.list_environments(
            db,
            application_id=application_id,
            application_ids=application_ids,
            page=page,
            page_size=page_size,
            keyword=keyword,
            name=name,
            env_type=env_type,
            status=status,
        )
    )


@router.get(
    "/resource-candidates",
    response_model=ApiResponse[Page[ResourceCandidate]],
    summary="可绑定资源候选列表",
)
def list_resource_candidates(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    target_type: str = Query(..., pattern="^(cloud_resource|k8s_cluster|k8s_namespace|k8s_deployment|k8s_service|k8s_ingress)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    cluster_id: Optional[int] = Query(None, ge=1),
    namespace: Optional[str] = Query(None),
):
    return ok(
        ApplicationService.list_resource_candidates(
            db,
            cloud_resource_ids=RBACService.accessible_resource_ids(db, current_user, "view"),
            kubernetes_user=current_user,
            target_type=target_type,
            page=page,
            page_size=page_size,
            keyword=keyword,
            resource_type=resource_type,
            cluster_id=cluster_id,
            namespace=namespace,
        )
    )


@router.get(
    "/audit-logs",
    response_model=ApiResponse[Page[dict[str, Any]]],
    summary="应用中心审计日志",
)
def list_audit_logs(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    application_id: Optional[int] = Query(None, ge=1),
    environment_id: Optional[int] = Query(None, ge=1),
    operator_id: Optional[int] = Query(None, ge=1),
    action: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
):
    _, application_ids = FinOpsService.data_scope(db, user_id=current_user.id, role=current_user.role)
    if application_ids is not None:
        if application_id is None:
            from app.core.exceptions import PermissionDeniedError
            raise PermissionDeniedError("非全局应用权限必须指定 application_id")
        FinOpsService.ensure_application_scope(application_id, application_ids)
    return ok(
        ApplicationService.list_audit_logs(
            db,
            page=page,
            page_size=page_size,
            application_id=application_id,
            environment_id=environment_id,
            operator_id=operator_id,
            action=action,
            keyword=keyword,
        )
    )


@router.get(
    "/{app_id}",
    response_model=ApiResponse[ApplicationItem],
    summary="应用详情",
)
def get_application(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(ApplicationService.get_application_item(db, app_id))


@router.put(
    "/{app_id}",
    response_model=ApiResponse[ApplicationItem],
    summary="编辑应用",
)
def update_application(
    app_id: int,
    body: ApplicationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    existing = ApplicationService.get_application(db, app_id)
    before = _audit_application_snapshot(existing) if existing else None
    app = ApplicationService.update_application(
        db,
        app_id,
        payload=body,
        operator_id=current_user.id,
    )
    record_audit_change(
        request,
        entity="application",
        entity_id=app.id,
        before=before,
        after=_audit_application_snapshot(app),
    )
    return ok(ApplicationService.get_application_item(db, app.id), message="更新成功")


@router.delete(
    "/{app_id}",
    response_model=ApiResponse[None],
    summary="删除应用",
)
def delete_application(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "delete")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    existing = ApplicationService.get_application(db, app_id)
    before = _audit_application_snapshot(existing) if existing else None
    ApplicationService.delete_application(db, app_id, operator_id=current_user.id)
    record_audit_change(
        request,
        entity="application",
        entity_id=app_id,
        before=before,
        after={"id": app_id, "deleted": True},
    )
    return ok(None, message="删除成功")


@router.get(
    "/{app_id}/pipelines",
    response_model=ApiResponse[Page[ApplicationPipelineItem]],
    summary="应用关联流水线",
)
def list_application_pipelines(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    environment_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(
        ApplicationService.list_application_pipelines(
            db,
            app_id=app_id,
            page=page,
            page_size=page_size,
            environment_id=environment_id,
            status=status,
            keyword=keyword,
        )
    )


@router.post(
    "/{app_id}/pipelines/{pipeline_id}/attach",
    response_model=ApiResponse[ApplicationPipelineItem],
    summary="关联流水线到应用",
)
def attach_application_pipeline(
    app_id: int,
    pipeline_id: int,
    body: ApplicationPipelineAttach,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    previous = db.get(Pipeline, pipeline_id)
    # Moving an already-attached pipeline mutates its former application's
    # configuration as well.  The caller must therefore hold scope for both
    # applications; an unassigned pipeline has no former application scope.
    if previous is not None and previous.application_id not in {None, app_id}:
        _ensure_finops_application_scope(db, current_user, previous.application_id)
    before = _audit_pipeline_attachment_snapshot(previous) if previous else None
    pipeline = ApplicationService.attach_pipeline(
        db,
        app_id=app_id,
        pipeline_id=pipeline_id,
        environment_id=body.environment_id,
        operator_id=current_user.id,
    )
    record_audit_change(
        request,
        entity="application_pipeline_attachment",
        entity_id=pipeline.id,
        before=before,
        after=_audit_pipeline_attachment_snapshot(pipeline),
    )
    page = ApplicationService.list_application_pipelines(
        db,
        app_id=app_id,
        page=1,
        page_size=1,
        keyword=pipeline.name,
    )
    return ok(page.items[0], message="关联成功")


@router.delete(
    "/{app_id}/pipelines/{pipeline_id}/attach",
    response_model=ApiResponse[None],
    summary="解除应用流水线关联",
)
def detach_application_pipeline(
    app_id: int,
    pipeline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    pipeline = db.get(Pipeline, pipeline_id)
    before = _audit_pipeline_attachment_snapshot(pipeline) if pipeline else None
    ApplicationService.detach_pipeline(
        db,
        app_id=app_id,
        pipeline_id=pipeline_id,
        operator_id=current_user.id,
    )
    if pipeline:
        record_audit_change(
            request,
            entity="application_pipeline_attachment",
            entity_id=pipeline.id,
            before=before,
            after=_audit_pipeline_attachment_snapshot(pipeline),
        )
    return ok(None, message="解除关联成功")


@router.get(
    "/{app_id}/releases",
    response_model=ApiResponse[Page[ApplicationReleaseItem]],
    summary="应用发布记录",
)
def list_application_releases(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    environment_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(
        ApplicationService.list_application_releases(
            db,
            app_id=app_id,
            page=page,
            page_size=page_size,
            environment_id=environment_id,
            status=status,
            keyword=keyword,
        )
    )


@router.post(
    "/{app_id}/releases",
    response_model=ApiResponse[ApplicationReleaseItem],
    summary="创建应用发布记录",
)
def create_application_release(
    app_id: int,
    body: ApplicationReleaseCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    item = ApplicationService.create_release_record(
        db,
        app_id=app_id,
        payload=body,
        operator_id=current_user.id,
    )
    record_audit_change(
        request,
        entity="application_release",
        entity_id=item.id,
        before=None,
        after=_audit_release_snapshot(item),
    )
    return ok(item, message="创建成功")


@router.patch(
    "/{app_id}/releases/{release_id}",
    response_model=ApiResponse[ApplicationReleaseItem],
    summary="更新应用发布记录状态",
)
def update_application_release(
    app_id: int,
    release_id: int,
    body: ApplicationReleaseUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    before = _audit_release_snapshot(
        ApplicationService.get_application_release_item(db, app_id=app_id, release_id=release_id)
    )
    item = ApplicationService.update_release_record(
        db,
        app_id=app_id,
        release_id=release_id,
        payload=body,
        operator_id=current_user.id,
    )
    record_audit_change(
        request,
        entity="application_release",
        entity_id=item.id,
        before=before,
        after=_audit_release_snapshot(item),
    )
    return ok(item, message="更新成功")


@router.post(
    "/{app_id}/releases/{release_id}/rollback",
    response_model=ApiResponse[ApplicationReleaseItem],
    summary="提交应用发布回滚请求",
)
def request_application_release_rollback(
    app_id: int,
    release_id: int,
    body: ApplicationReleaseRollbackCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    source_before = _audit_release_snapshot(
        ApplicationService.get_application_release_item(db, app_id=app_id, release_id=release_id)
    )
    item = ApplicationService.request_release_rollback(
        db,
        app_id=app_id,
        release_id=release_id,
        payload=body,
        operator_id=current_user.id,
    )
    source_after = ApplicationService.get_application_release_item(db, app_id=app_id, release_id=release_id)
    record_audit_change(
        request,
        entity="application_release",
        entity_id=release_id,
        before=source_before,
        after=_audit_release_snapshot(source_after),
    )
    record_audit_change(
        request,
        entity="application_release",
        entity_id=item.id,
        before=None,
        after=_audit_release_snapshot(item),
    )
    return ok(item, message="回滚请求已提交")


@router.get(
    "/{app_id}/monitoring",
    response_model=ApiResponse[ApplicationMonitoringData],
    summary="应用基础健康监控（基于真实绑定资源状态）",
)
def get_application_monitoring(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(ApplicationService.get_monitoring_summary(
        db,
        app_id=app_id,
        cloud_resource_ids=RBACService.accessible_resource_ids(db, current_user, "view"),
        kubernetes_user=current_user,
    ))


@router.get(
    "/{app_id}/monitoring/metrics",
    response_model=ApiResponse[ApplicationMonitoringMetricsData],
    summary="应用 Prometheus 监控指标",
)
def get_application_monitoring_metrics(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
    provider_id: Optional[int] = Query(None, ge=1),
    environment_id: Optional[int] = Query(None, ge=1),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(
        asyncio.run(
            ApplicationService.get_monitoring_metrics(
                db,
                app_id=app_id,
                provider_id=provider_id,
                environment_id=environment_id,
                cloud_resource_ids=RBACService.accessible_resource_ids(db, current_user, "view"),
                kubernetes_user=current_user,
            )
        )
    )


@router.get(
    "/{app_id}/monitoring/integrations",
    response_model=ApiResponse[list[ApplicationMonitoringIntegrationItem]],
    summary="应用监控集成列表",
)
def list_monitoring_integrations(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(ApplicationService.list_monitoring_integrations(db, app_id=app_id))


@router.post(
    "/{app_id}/monitoring/integrations",
    response_model=ApiResponse[ApplicationMonitoringIntegrationItem],
    summary="创建应用监控集成",
)
def create_monitoring_integration(
    app_id: int,
    body: ApplicationMonitoringIntegrationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    item = ApplicationService.create_monitoring_integration(
        db,
        app_id=app_id,
        payload=body,
        operator_id=current_user.id,
    )
    integration = db.get(ApplicationMonitoringIntegration, item.id)
    if integration:
        record_audit_change(
            request,
            entity="application_monitoring_integration",
            entity_id=integration.id,
            before=None,
            after=_audit_monitoring_integration_snapshot(integration),
        )
    return ok(item, message="创建成功")


@router.put(
    "/{app_id}/monitoring/integrations/{integration_id}",
    response_model=ApiResponse[ApplicationMonitoringIntegrationItem],
    summary="更新应用监控集成",
)
def update_monitoring_integration(
    app_id: int,
    integration_id: int,
    body: ApplicationMonitoringIntegrationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    integration = db.get(ApplicationMonitoringIntegration, integration_id)
    before = _audit_monitoring_integration_snapshot(integration) if integration else None
    item = ApplicationService.update_monitoring_integration(
        db,
        app_id=app_id,
        integration_id=integration_id,
        payload=body,
        operator_id=current_user.id,
    )
    integration = db.get(ApplicationMonitoringIntegration, item.id)
    if integration:
        record_audit_change(
            request,
            entity="application_monitoring_integration",
            entity_id=integration.id,
            before=before,
            after=_audit_monitoring_integration_snapshot(integration),
        )
    return ok(item, message="更新成功")


@router.delete(
    "/{app_id}/monitoring/integrations/{integration_id}",
    response_model=ApiResponse[None],
    summary="删除应用监控集成",
)
def delete_monitoring_integration(
    app_id: int,
    integration_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    integration = db.get(ApplicationMonitoringIntegration, integration_id)
    before = _audit_monitoring_integration_snapshot(integration) if integration else None
    ApplicationService.delete_monitoring_integration(
        db,
        app_id=app_id,
        integration_id=integration_id,
        operator_id=current_user.id,
    )
    if before:
        record_audit_change(
            request,
            entity="application_monitoring_integration",
            entity_id=integration_id,
            before=before,
            after={"id": integration_id, "application_id": app_id, "deleted": True},
        )
    return ok(None, message="删除成功")


@router.post(
    "/{app_id}/monitoring/integrations/{integration_id}/test",
    response_model=ApiResponse[ApplicationMonitoringIntegrationItem],
    summary="测试应用监控集成连接",
)
def test_monitoring_integration(
    app_id: int,
    integration_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    # This action changes the persisted connection state even when probing the
    # external endpoint fails. Capture that committed outcome without copying
    # the endpoint, token, transport exception or remote response.
    before = None
    if request is not None:
        integration = db.get(ApplicationMonitoringIntegration, integration_id)
        before = _audit_monitoring_integration_snapshot(integration) if integration else None
    try:
        item = asyncio.run(
            ApplicationService.test_monitoring_integration(
                db,
                app_id=app_id,
                integration_id=integration_id,
            )
        )
    except AppException:
        if request is not None:
            integration = db.get(ApplicationMonitoringIntegration, integration_id)
            if integration:
                record_audit_change(
                    request,
                    entity="application_monitoring_integration_probe",
                    entity_id=integration.id,
                    before=before,
                    after=_audit_monitoring_integration_snapshot(integration),
                )
        raise
    if request is not None:
        integration = db.get(ApplicationMonitoringIntegration, item.id)
        if integration:
            record_audit_change(
                request,
                entity="application_monitoring_integration_probe",
                entity_id=integration.id,
                before=before,
                after=_audit_monitoring_integration_snapshot(integration),
            )
    return ok(item, message="连接成功")


@router.get(
    "/{app_id}/environments",
    response_model=ApiResponse[Page[EnvironmentItem]],
    summary="应用环境列表",
)
def list_environments(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=200),
    keyword: Optional[str] = Query(None),
    name: Optional[str] = Query(None),
    env_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(
        ApplicationService.list_environments(
            db,
            application_id=app_id,
            page=page,
            page_size=page_size,
            keyword=keyword,
            name=name,
            env_type=env_type,
            status=status,
        )
    )


@router.post(
    "/{app_id}/environments",
    response_model=ApiResponse[EnvironmentItem],
    summary="创建环境",
)
def create_environment(
    app_id: int,
    body: EnvironmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    env = ApplicationService.create_environment(
        db,
        application_id=app_id,
        payload=body,
        operator_id=current_user.id,
    )
    record_audit_change(
        request,
        entity="application_environment",
        entity_id=env.id,
        before=None,
        after=_audit_environment_snapshot(env),
    )
    page = ApplicationService.list_environments(db, application_id=app_id, page=1, page_size=1, name=env.name)
    return ok(page.items[0], message="创建成功")


@router.put(
    "/{app_id}/environments/{env_id}",
    response_model=ApiResponse[EnvironmentItem],
    summary="编辑环境",
)
def update_environment(
    app_id: int,
    env_id: int,
    body: EnvironmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    current = ApplicationService._ensure_environment(db, app_id, env_id)
    before = _audit_environment_snapshot(current)
    env = ApplicationService.update_environment(db, env_id, payload=body, operator_id=current_user.id)
    record_audit_change(
        request,
        entity="application_environment",
        entity_id=env.id,
        before=before,
        after=_audit_environment_snapshot(env),
    )
    page = ApplicationService.list_environments(db, application_id=app_id, page=1, page_size=1, name=env.name)
    return ok(page.items[0], message="更新成功")


@router.delete(
    "/{app_id}/environments/{env_id}",
    response_model=ApiResponse[None],
    summary="删除环境",
)
def delete_environment(
    app_id: int,
    env_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    before = _audit_environment_snapshot(ApplicationService._ensure_environment(db, app_id, env_id))
    ApplicationService.delete_environment(db, env_id, operator_id=current_user.id)
    record_audit_change(
        request,
        entity="application_environment",
        entity_id=env_id,
        before=before,
        after={"id": env_id, "application_id": app_id, "deleted": True},
    )
    return ok(None, message="删除成功")


@router.get(
    "/{app_id}/environments/{env_id}/resources",
    response_model=ApiResponse[list[ResourceBindingItem]],
    summary="环境绑定资源列表",
)
def list_environment_resources(
    app_id: int,
    env_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    ApplicationService._ensure_environment(db, app_id, env_id)
    return ok(ApplicationService.list_resource_bindings(
        db,
        env_id=env_id,
        cloud_resource_ids=RBACService.accessible_resource_ids(db, current_user, "view"),
        kubernetes_user=current_user,
    ))


@router.post(
    "/{app_id}/environments/{env_id}/resources",
    response_model=ApiResponse[ResourceBindingItem],
    summary="绑定资源到环境",
)
def bind_environment_resource(
    app_id: int,
    env_id: int,
    body: ResourceBindingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    _ensure_binding_target_scope(db, current_user, body)
    binding = ApplicationService.bind_resource(
        db,
        app_id=app_id,
        env_id=env_id,
        payload=body,
        operator_id=current_user.id,
    )
    record_audit_change(
        request,
        entity="application_resource_binding",
        entity_id=binding.id,
        before=None,
        after=_audit_binding_snapshot(binding),
    )
    item = ApplicationService._to_resource_binding_item(db, binding)
    return ok(item, message="绑定成功")


@router.delete(
    "/{app_id}/environments/{env_id}/resources/{binding_id}",
    response_model=ApiResponse[None],
    summary="解绑环境资源",
)
def unbind_environment_resource(
    app_id: int,
    env_id: int,
    binding_id: int,
    binding_source: Optional[str] = Query(None, pattern="^(cloud|runtime)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _ensure_finops_application_scope(db, current_user, app_id)
    binding = ApplicationService.get_resource_binding(
        db,
        app_id=app_id,
        env_id=env_id,
        binding_id=binding_id,
        binding_source=binding_source,
    )
    _ensure_existing_binding_target_scope(db, current_user, binding)
    before = _audit_binding_snapshot(binding)
    ApplicationService.unbind_resource(
        db,
        app_id=app_id,
        env_id=env_id,
        binding_id=binding_id,
        binding_source=binding_source,
        operator_id=current_user.id,
    )
    record_audit_change(
        request,
        entity="application_resource_binding",
        entity_id=binding.id,
        before=before,
        after={**before, "state": "unbound"},
    )
    return ok(None, message="解绑成功")


@router.get(
    "/{app_id}/topology",
    response_model=ApiResponse[ApplicationTopologyData],
    summary="应用运行拓扑（基于真实绑定关系生成）",
)
def get_application_topology(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(ApplicationService.build_topology(
        db,
        app_id,
        cloud_resource_ids=RBACService.accessible_resource_ids(db, current_user, "view"),
        kubernetes_user=current_user,
    ))


@router.get("/{app_id}/cost-overview", response_model=ApiResponse[dict], summary="应用成本分析")
def get_application_cost_overview(
    app_id: int,
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("finops", "cost_read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(FinOpsService.application_cost_overview(db, application_id=app_id, billing_cycle=billing_cycle))


@router.get("/{app_id}/resource-reconciliation", response_model=ApiResponse[dict], summary="应用资源对账")
def get_application_resource_reconciliation(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("app", "read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(FinOpsService.reconciliation(db, app_id))


@router.get("/{app_id}/efficiency", response_model=ApiResponse[list[dict]], summary="应用资源效率")
def get_application_efficiency(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("finops", "recommendation_read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(FinOpsService.efficiency_findings(db, application_ids={app_id}))


@router.get("/{app_id}/recommendations", response_model=ApiResponse[list[dict]], summary="应用优化建议")
def get_application_recommendations(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("finops", "recommendation_read")),
):
    _ensure_finops_application_scope(db, current_user, app_id)
    return ok(FinOpsService.list_recommendations(db, application_ids={app_id}))
