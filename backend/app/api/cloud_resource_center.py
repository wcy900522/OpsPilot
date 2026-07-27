"""Cloud Resource Center API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.user import User
from app.schemas.cloud_resource_center import (
    BatchLifecycleRequest,
    CloudCenterResourceDetail,
    CloudCenterResourceItem,
    CloudCostOut,
    CloudCostSummaryOut,
    CloudOperationOut,
    CloudResourceHistoryOut,
    CloudResourceCenterOverview,
    CloudTopologyOut,
    CloudTagOut,
    CloudTaskOut,
    DriftCheckOut,
    OperationalEventOut,
    LifecycleRequest,
    ProviderCheckRequest,
    ProviderOut,
    ReconcileResultOut,
    UnifiedAuditEventOut,
)
from app.schemas.common import ApiResponse, Page, ok
from app.services.cloud_resource_center_service import CloudResourceCenterService
from app.services.region_directory_service import refresh_all_regions


router = APIRouter(prefix="/cloud-resource-center", tags=["云资源中心 Cloud Resource Center"])


@router.get("/overview", response_model=ApiResponse[CloudResourceCenterOverview], summary="云资源概览")
def overview(db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "view"))):
    return ok(CloudResourceCenterService.overview(db))


@router.get("/resources", response_model=ApiResponse[Page[CloudCenterResourceItem]], summary="云资源列表")
def list_resources(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    cloud_type: str | None = None,
    resource_type: str | None = None,
    region: str | None = None,
    status: str | None = None,
    inventory_state: str | None = Query("active", pattern="^(active|missing)$"),
    account_id: int | None = None,
    drift_status: str | None = Query(None, pattern="^(matched|drifted|unavailable)$"),
    sort_by: str = Query("sync_time"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(
        CloudResourceCenterService.list_resources(
            db,
            page=page,
            page_size=page_size,
            keyword=keyword,
            cloud_type=cloud_type,
            resource_type=resource_type,
            region=region,
            status=status,
            inventory_state=inventory_state,
            account_id=account_id,
            drift_status=drift_status,
            sort_by=sort_by,
            order=order,
        )
    )


@router.get("/resources/{resource_id}", response_model=ApiResponse[CloudCenterResourceDetail], summary="云资源详情")
def get_resource(resource_id: int, db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "view"))):
    return ok(CloudResourceCenterService.get_resource(db, resource_id))


@router.post("/resources/{resource_id}/lifecycle", response_model=ApiResponse[CloudTaskOut], summary="资源生命周期操作")
def lifecycle(
    resource_id: int,
    payload: LifecycleRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "lifecycle")),
):
    return ok(
        CloudResourceCenterService.create_lifecycle_task(
            db,
            resource_id=resource_id,
            action=payload.action,
            force=payload.force,
            parameters=payload.parameters,
            user_id=user.id,
            source_ip=request.client.host if request.client else None,
        )
    )


@router.post("/batch/lifecycle", response_model=ApiResponse[list[CloudTaskOut]], summary="批量生命周期操作")
def batch_lifecycle(
    payload: BatchLifecycleRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "batch")),
):
    return ok(
        CloudResourceCenterService.batch_lifecycle(
            db,
            resource_ids=payload.resource_ids,
            action=payload.action,
            force=payload.force,
            parameters=payload.parameters,
            user_id=user.id,
            source_ip=request.client.host if request.client else None,
        )
    )


@router.get("/tasks", response_model=ApiResponse[Page[CloudTaskOut]], summary="异步任务中心")
def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    status: str | None = None,
    action: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_task", "manage")),
):
    return ok(CloudResourceCenterService.list_tasks(db, page=page, page_size=page_size, status=status, action=action))


@router.post("/tasks/{task_id}/retry", response_model=ApiResponse[CloudTaskOut], summary="重试任务")
def retry_task(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_task", "manage")),
):
    return ok(CloudResourceCenterService.retry_task(db, task_id, user.id, source_ip=request.client.host if request.client else None))


@router.get("/operations", response_model=ApiResponse[Page[CloudOperationOut]], summary="操作记录")
def list_operations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    status: str | None = None,
    operation: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(CloudResourceCenterService.list_operations(db, page=page, page_size=page_size, keyword=keyword, status=status, operation=operation))


@router.get("/providers", response_model=ApiResponse[list[ProviderOut]], summary="Provider管理")
def list_providers(db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_provider", "manage"))):
    return ok(CloudResourceCenterService.list_providers(db))


@router.post("/providers/check", response_model=ApiResponse[dict], summary="Provider健康检查")
def provider_check(payload: ProviderCheckRequest, db: Session = Depends(get_db), user: User = Depends(require_permission("cloud_provider", "manage"))):
    return ok(CloudResourceCenterService.provider_health_check(db, account_id=payload.account_id, provider_type=payload.provider_type, user_id=user.id))


@router.get("/regions", response_model=ApiResponse[list[dict]], summary="云厂商资源区目录")
def list_regions(
    provider_type: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage")),
):
    return ok(CloudResourceCenterService.list_regions(db, provider_type=provider_type))


@router.post("/regions/refresh", response_model=ApiResponse[dict], summary="立即刷新全部云厂商资源区")
def refresh_regions(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage")),
):
    return ok(refresh_all_regions(db))


@router.get("/costs", response_model=ApiResponse[Page[CloudCostOut]], summary="成本分析")
def list_costs(
    response: Response,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    billing_cycle: str | None = None,
    account_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "cost")),
):
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/finops/cost-line-items>; rel="successor-version"'
    return ok(CloudResourceCenterService.list_costs(db, page=page, page_size=page_size, billing_cycle=billing_cycle, account_id=account_id))


@router.post("/costs/sync", response_model=ApiResponse[dict], summary="同步云账单成本")
def sync_costs(response: Response, db: Session = Depends(get_db), user: User = Depends(require_permission("cloud_resource", "cost"))):
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/finops/costs/sync>; rel="successor-version"'
    return ok(CloudResourceCenterService.sync_costs(db, user_id=user.id))


@router.get("/tags", response_model=ApiResponse[list[CloudTagOut]], summary="标签统计")
def tags(db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "tag"))):
    return ok(CloudResourceCenterService.tags(db))


@router.get("/history", response_model=ApiResponse[Page[CloudResourceHistoryOut]], summary="资源变更历史")
def history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    resource_id: int | None = None,
    event_type: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
    ):
    return ok(CloudResourceCenterService.history(db, page=page, page_size=page_size, resource_id=resource_id, event_type=event_type))


@router.get("/drift", response_model=ApiResponse[ReconcileResultOut], summary="资源漂移检查")
def drift(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    resource_id: int | None = None,
    cloud_type: str | None = None,
    resource_type: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(CloudResourceCenterService.drift_check(db, page=page, page_size=page_size, resource_id=resource_id, cloud_type=cloud_type, resource_type=resource_type))


@router.post("/resources/{resource_id}/reconcile", response_model=ApiResponse[DriftCheckOut], summary="资源对账")
def reconcile(
    resource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("resource", "sync")),
):
    return ok(CloudResourceCenterService.reconcile_resource(db, resource_id, user.id))


@router.get("/topology", response_model=ApiResponse[CloudTopologyOut], summary="资源关系拓扑")
def topology(db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "view"))):
    return ok(CloudResourceCenterService.topology(db))


@router.get("/cost-summary", response_model=ApiResponse[CloudCostSummaryOut], summary="成本汇总")
def cost_summary(
    response: Response,
    billing_cycle: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "cost")),
):
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/finops/cost-analytics/summary>; rel="successor-version"'
    return ok(CloudResourceCenterService.cost_summary(db, billing_cycle=billing_cycle))


@router.get("/events", response_model=ApiResponse[Page[OperationalEventOut]], summary="统一运营事件流")
def events(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    severity: str | None = None,
    source: str | None = None,
    resource_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(
        CloudResourceCenterService.operations_feed(
            db,
            page=page,
            page_size=page_size,
            keyword=keyword,
            severity=severity,
            source=source,
            resource_id=resource_id,
    )
    )


@router.get("/audit-views", response_model=ApiResponse[Page[UnifiedAuditEventOut]], summary="统一审计视图")
def audit_views(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    severity: str | None = None,
    source: str | None = None,
    resource_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(
        CloudResourceCenterService.operations_feed(
            db,
            page=page,
            page_size=page_size,
            keyword=keyword,
            severity=severity,
            source=source,
            resource_id=resource_id,
        )
    )
