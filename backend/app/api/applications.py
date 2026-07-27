"""Application Center API endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.database.session import get_db
from app.models.user import User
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

router = APIRouter(prefix="/applications", tags=["应用中心 Application Center"])


def _ensure_finops_application_scope(db: Session, user: User, app_id: int) -> None:
    _, application_ids = FinOpsService.data_scope(db, user_id=user.id, role=user.role)
    FinOpsService.ensure_application_scope(app_id, application_ids)


@router.get(
    "",
    response_model=ApiResponse[Page[ApplicationItem]],
    summary="应用列表（搜索/筛选/分页）",
)
def list_applications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    skip: Optional[int] = Query(None, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="应用名称/编码/部门/业务线模糊搜索"),
    name: Optional[str] = Query(None),
    code: Optional[str] = Query(None),
    owner_id: Optional[int] = Query(None, ge=1),
    department: Optional[str] = Query(None),
    business_line: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    created_start: Optional[datetime] = Query(None),
    created_end: Optional[datetime] = Query(None),
):
    if limit is not None:
        page_size = limit
    if skip is not None:
        page = (skip // page_size) + 1
    return ok(
        ApplicationService.list_applications(
            db,
            page=page,
            page_size=page_size,
            keyword=keyword,
            name=name,
            code=code,
            owner_id=owner_id,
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
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    skip: Optional[int] = Query(None, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=200),
    keyword: Optional[str] = Query(None),
    name: Optional[str] = Query(None),
    code: Optional[str] = Query(None),
    owner_id: Optional[int] = Query(None, ge=1),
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
    current_user: User = Depends(get_current_user),
):
    app = ApplicationService.create_application(
        db,
        payload=body,
        owner_id=body.owner_id or current_user.id,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    return create_application(body=body, db=db, current_user=current_user)


@router.get(
    "/environments",
    response_model=ApiResponse[Page[EnvironmentItem]],
    summary="环境列表（可跨应用查询）",
)
def list_all_environments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    application_id: Optional[int] = Query(None, ge=1),
    keyword: Optional[str] = Query(None),
    name: Optional[str] = Query(None),
    env_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    return ok(
        ApplicationService.list_environments(
            db,
            application_id=application_id,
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
    current_user: User = Depends(get_current_user),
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
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    application_id: Optional[int] = Query(None, ge=1),
    environment_id: Optional[int] = Query(None, ge=1),
    operator_id: Optional[int] = Query(None, ge=1),
    action: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
):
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
    current_user: User = Depends(get_current_user),
):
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
    current_user: User = Depends(get_current_user),
):
    app = ApplicationService.update_application(
        db,
        app_id,
        payload=body,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    ApplicationService.delete_application(db, app_id, operator_id=current_user.id)
    return ok(None, message="删除成功")


@router.get(
    "/{app_id}/pipelines",
    response_model=ApiResponse[Page[ApplicationPipelineItem]],
    summary="应用关联流水线",
)
def list_application_pipelines(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    environment_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
):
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
    current_user: User = Depends(get_current_user),
):
    pipeline = ApplicationService.attach_pipeline(
        db,
        app_id=app_id,
        pipeline_id=pipeline_id,
        environment_id=body.environment_id,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    ApplicationService.detach_pipeline(
        db,
        app_id=app_id,
        pipeline_id=pipeline_id,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    environment_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
):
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
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = ApplicationService.create_release_record(
        db,
        app_id=app_id,
        payload=body,
        operator_id=current_user.id,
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
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = ApplicationService.update_release_record(
        db,
        app_id=app_id,
        release_id=release_id,
        payload=body,
        operator_id=current_user.id,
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
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = ApplicationService.request_release_rollback(
        db,
        app_id=app_id,
        release_id=release_id,
        payload=body,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    return ok(ApplicationService.get_monitoring_summary(db, app_id=app_id))


@router.get(
    "/{app_id}/monitoring/metrics",
    response_model=ApiResponse[ApplicationMonitoringMetricsData],
    summary="应用 Prometheus 监控指标",
)
async def get_application_monitoring_metrics(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    provider_id: Optional[int] = Query(None, ge=1),
    environment_id: Optional[int] = Query(None, ge=1),
):
    return ok(
        await ApplicationService.get_monitoring_metrics(
            db,
            app_id=app_id,
            provider_id=provider_id,
            environment_id=environment_id,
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
    current_user: User = Depends(get_current_user),
):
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
    current_user: User = Depends(get_current_user),
):
    item = ApplicationService.create_monitoring_integration(
        db,
        app_id=app_id,
        payload=body,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    item = ApplicationService.update_monitoring_integration(
        db,
        app_id=app_id,
        integration_id=integration_id,
        payload=body,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    ApplicationService.delete_monitoring_integration(
        db,
        app_id=app_id,
        integration_id=integration_id,
        operator_id=current_user.id,
    )
    return ok(None, message="删除成功")


@router.post(
    "/{app_id}/monitoring/integrations/{integration_id}/test",
    response_model=ApiResponse[ApplicationMonitoringIntegrationItem],
    summary="测试应用监控集成连接",
)
async def test_monitoring_integration(
    app_id: int,
    integration_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = await ApplicationService.test_monitoring_integration(
        db,
        app_id=app_id,
        integration_id=integration_id,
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
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=200),
    keyword: Optional[str] = Query(None),
    name: Optional[str] = Query(None),
    env_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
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
    current_user: User = Depends(get_current_user),
):
    env = ApplicationService.create_environment(
        db,
        application_id=app_id,
        payload=body,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    ApplicationService._ensure_environment(db, app_id, env_id)
    env = ApplicationService.update_environment(db, env_id, payload=body, operator_id=current_user.id)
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
    current_user: User = Depends(get_current_user),
):
    ApplicationService._ensure_environment(db, app_id, env_id)
    ApplicationService.delete_environment(db, env_id, operator_id=current_user.id)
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
    current_user: User = Depends(get_current_user),
):
    ApplicationService._ensure_environment(db, app_id, env_id)
    return ok(ApplicationService.list_resource_bindings(db, env_id=env_id))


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
    current_user: User = Depends(get_current_user),
):
    binding = ApplicationService.bind_resource(
        db,
        app_id=app_id,
        env_id=env_id,
        payload=body,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    ApplicationService.unbind_resource(
        db,
        app_id=app_id,
        env_id=env_id,
        binding_id=binding_id,
        binding_source=binding_source,
        operator_id=current_user.id,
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
    current_user: User = Depends(get_current_user),
):
    return ok(ApplicationService.build_topology(db, app_id))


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
