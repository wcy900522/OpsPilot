"""Cloud Resource Center API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from app.api.deps import require_any_permission, require_permission
from app.core.audit_change import record_audit_change
from app.database.session import get_db
from app.models.cloud_resource_center import CloudResourceTask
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
    DnsRecordCreate,
    DnsRecordCreated,
    DomainDnsRecordsOut,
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
from app.services.domain_dns_service import add_dns_record, list_dns_records
from app.services.region_directory_service import refresh_all_regions
from app.services.rbac_service import RBACService


router = APIRouter(prefix="/cloud-resource-center", tags=["云资源中心 Cloud Resource Center"])


def _audit_cloud_task_snapshot(task: CloudTaskOut | CloudResourceTask) -> dict:
    """Keep task state useful for audit without copying payload or errors."""
    return {
        "id": task.id,
        "action": task.action,
        "resource_id": task.resource_id,
        "account_id": task.account_id,
        "cloud_type": task.cloud_type,
        "resource_type": task.resource_type,
        "region": task.region,
        "status": task.status,
        "retry_count": task.retry_count,
        "created_by": task.created_by,
    }


@router.get("/overview", response_model=ApiResponse[CloudResourceCenterOverview], summary="云资源概览")
def overview(operational_only: bool = False, db: Session = Depends(get_db), user: User = Depends(require_permission("cloud_resource", "view"))):
    return ok(CloudResourceCenterService.overview(
        db, resource_ids=RBACService.accessible_resource_ids(db, user, "view"), operational_only=operational_only,
    ))


@router.get("/resources", response_model=ApiResponse[Page[CloudCenterResourceItem]], summary="云资源列表")
def list_resources(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    cloud_type: str | None = None,
    resource_type: str | None = None,
    region: str | None = None,
    status: str | None = None,
    operational_only: bool = False,
    inventory_state: str | None = Query("active", pattern="^(active|missing)$"),
    account_id: int | None = None,
    drift_status: str | None = Query(None, pattern="^(matched|drifted|unavailable)$"),
    sort_by: str = Query("sync_time"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(
        CloudResourceCenterService.list_resources(
            db,
            page=page,
            page_size=page_size,
            resource_ids=RBACService.accessible_resource_ids(db, user, "view"),
            keyword=keyword,
            cloud_type=cloud_type,
            resource_type=resource_type,
            region=region,
            status=status,
            operational_only=operational_only,
            inventory_state=inventory_state,
            account_id=account_id,
            drift_status=drift_status,
            sort_by=sort_by,
            order=order,
        )
    )


@router.get("/resources/{resource_id}", response_model=ApiResponse[CloudCenterResourceDetail], summary="云资源详情")
def get_resource(resource_id: int, db: Session = Depends(get_db), user: User = Depends(require_permission("cloud_resource", "view"))):
    RBACService.require_resource_access(db, user, resource_id, "view")
    return ok(CloudResourceCenterService.get_resource(db, resource_id))


@router.get("/resources/{resource_id}/dns-records", response_model=ApiResponse[DomainDnsRecordsOut], summary="注册域名解析记录")
def get_domain_dns_records(
    resource_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(list_dns_records(db, user, resource_id, page=page, page_size=page_size))


@router.post(
    "/resources/{resource_id}/dns-records", response_model=ApiResponse[DnsRecordCreated],
    summary="新增域名解析记录", dependencies=[Depends(require_permission("cloud_resource", "view"))],
)
def create_domain_dns_record(
    resource_id: int,
    payload: DnsRecordCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "update")),
):
    result = add_dns_record(db, user, resource_id, payload)
    record_audit_change(request, entity="cloud_dns_record", entity_id=result.record_id, before=None, after={
        "resource_id": resource_id, "host": payload.host, "type": payload.type,
        "ttl": payload.ttl, "request_id": result.request_id,
    })
    return ok(result, "解析记录已提交阿里云")


@router.post("/resources/{resource_id}/lifecycle", response_model=ApiResponse[CloudTaskOut], summary="资源生命周期操作")
def lifecycle(
    resource_id: int,
    payload: LifecycleRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "lifecycle")),
):
    RBACService.require_resource_access(db, user, resource_id, "admin")
    task = CloudResourceCenterService.create_lifecycle_task(
        db,
        resource_id=resource_id,
        action=payload.action,
        force=payload.force,
        parameters=payload.parameters,
        user_id=user.id,
        source_ip=request.client.host if request.client else None,
    )
    record_audit_change(
        request, entity="cloud_lifecycle_task", entity_id=task.id,
        before=None, after=_audit_cloud_task_snapshot(task),
    )
    return ok(task)


@router.post("/batch/lifecycle", response_model=ApiResponse[list[CloudTaskOut]], summary="批量生命周期操作")
def batch_lifecycle(
    payload: BatchLifecycleRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "batch")),
):
    # A batch is authorized as the conjunction of its target resources; do
    # this before task creation so a later denied ID cannot leave a partial
    # lifecycle batch behind.
    for resource_id in set(payload.resource_ids):
        RBACService.require_resource_access(db, user, resource_id, "admin")
    tasks = CloudResourceCenterService.batch_lifecycle(
        db,
        resource_ids=payload.resource_ids,
        action=payload.action,
        force=payload.force,
        parameters=payload.parameters,
        user_id=user.id,
        source_ip=request.client.host if request.client else None,
    )
    task_ids = [task.id for task in tasks]
    record_audit_change(
        request,
        entity="cloud_lifecycle_task_batch",
        entity_id=payload.action,
        before=None,
        after={
            "action": payload.action,
            "task_count": len(tasks),
            "task_ids": task_ids[:50],
            "task_ids_truncated": len(task_ids) > 50,
        },
    )
    return ok(tasks)


@router.get("/tasks", response_model=ApiResponse[Page[CloudTaskOut]], summary="异步任务中心")
def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    status: str | None = None,
    action: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_task", "manage")),
):
    return ok(CloudResourceCenterService.list_tasks(
        db,
        page=page,
        page_size=page_size,
        resource_ids=RBACService.accessible_resource_ids(db, user, "admin"),
        status=status,
        action=action,
    ))


@router.post("/tasks/{task_id}/retry", response_model=ApiResponse[CloudTaskOut], summary="重试任务")
def retry_task(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_task", "manage")),
):
    previous = db.get(CloudResourceTask, task_id)
    if not previous:
        from app.core.exceptions import AppException

        raise AppException("任务不存在", status_code=404)
    if previous.resource_id is None:
        from app.core.exceptions import AppException

        raise AppException("任务缺少资源引用，无法重试", status_code=400)
    RBACService.require_resource_access(db, user, previous.resource_id, "admin")
    before = _audit_cloud_task_snapshot(previous) if previous else None
    task = CloudResourceCenterService.retry_task(
        db, task_id, user.id, source_ip=request.client.host if request.client else None,
    )
    record_audit_change(
        request, entity="cloud_lifecycle_task", entity_id=task.id,
        before=before, after=_audit_cloud_task_snapshot(task),
    )
    return ok(task)


@router.get("/operations", response_model=ApiResponse[Page[CloudOperationOut]], summary="操作记录")
def list_operations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    status: str | None = None,
    operation: str | None = None,
    observed_at: AwareDatetime | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "view")),
):
    return ok(CloudResourceCenterService.list_operations(
        db,
        page=page,
        page_size=page_size,
        resource_ids=RBACService.accessible_resource_ids(db, user, "view"),
        keyword=keyword,
        status=status,
        operation=operation,
        observed_at=observed_at,
    ))


@router.get("/providers", response_model=ApiResponse[list[ProviderOut]], summary="Provider管理")
def list_providers(db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_provider", "manage", min_role="admin"))):
    return ok(CloudResourceCenterService.list_providers(db))


@router.post("/providers/check", response_model=ApiResponse[dict], summary="Provider健康检查")
def provider_check(
    payload: ProviderCheckRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_provider", "manage", min_role="admin")),
):
    result = CloudResourceCenterService.provider_health_check(
        db, account_id=payload.account_id, provider_type=payload.provider_type, user_id=user.id,
    )
    items = result.get("items", [])
    record_audit_change(
        request,
        entity="cloud_provider_health_check",
        entity_id=payload.account_id or payload.provider_type or "all",
        before=None,
        after={
            "checked_count": len(items),
            "accounts": [
                {"account_id": item.get("account_id"), "provider_type": item.get("provider_type"), "status": item.get("status")}
                for item in items[:50]
            ],
            "accounts_truncated": len(items) > 50,
        },
    )
    return ok(result)


@router.get("/regions", response_model=ApiResponse[list[dict]], summary="云厂商资源区目录")
def list_regions(
    provider_type: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage", min_role="admin")),
):
    return ok(CloudResourceCenterService.list_regions(db, provider_type=provider_type))


@router.post("/regions/refresh", response_model=ApiResponse[dict], summary="立即刷新全部云厂商资源区")
def refresh_regions(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_provider", "manage", min_role="admin")),
):
    result = refresh_all_regions(db)
    # Provider replies can contain account names and error details.  Retain
    # only aggregate lifecycle metadata in the operation audit.
    record_audit_change(
        request,
        entity="cloud_region_directory_refresh",
        entity_id="all",
        before=None,
        after={"refresh_requested": True, "provider_count": len(result)},
    )
    return ok(result)


@router.get("/costs", response_model=ApiResponse[Page[CloudCostOut]], summary="成本分析")
def list_costs(
    response: Response,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    billing_cycle: str | None = None,
    account_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "cost", min_role="admin", allow_site_viewer=True)),
):
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/finops/cost-line-items>; rel="successor-version"'
    return ok(CloudResourceCenterService.list_costs(db, page=page, page_size=page_size, billing_cycle=billing_cycle, account_id=account_id))


@router.post("/costs/sync", response_model=ApiResponse[dict], summary="同步云账单成本")
def sync_costs(
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "cost", min_role="admin")),
):
    response.headers["Deprecation"] = "true"
    response.headers["Link"] = '</api/finops/costs/sync>; rel="successor-version"'
    result = CloudResourceCenterService.sync_costs(db, user_id=user.id)
    items = result.get("items", [])
    # Billing amounts, currencies, account names and provider diagnostics are
    # cost facts rather than operation-audit payload.  Store counts only.
    record_audit_change(
        request,
        entity="cloud_cost_sync",
        entity_id=result.get("billing_cycle") or "current",
        before=None,
        after={
            "billing_cycle": result.get("billing_cycle"),
            "account_count": len(items),
            "supported_account_count": sum(bool(item.get("supported")) for item in items),
        },
    )
    return ok(result)


@router.get("/tags", response_model=ApiResponse[list[CloudTagOut]], summary="标签统计")
def tags(db: Session = Depends(get_db), user: User = Depends(require_permission("cloud_resource", "tag"))):
    return ok(CloudResourceCenterService.tags(
        db, resource_ids=RBACService.accessible_resource_ids(db, user, "view"),
    ))


@router.get("/history", response_model=ApiResponse[Page[CloudResourceHistoryOut]], summary="资源变更历史")
def history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    resource_id: int | None = None,
    event_type: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "view")),
    ):
    if resource_id is not None:
        RBACService.require_resource_access(db, user, resource_id, "view")
        resource_ids: set[int] | None = {resource_id}
    else:
        resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    return ok(CloudResourceCenterService.history(
        db, page=page, page_size=page_size, resource_ids=resource_ids,
        resource_id=resource_id, event_type=event_type,
    ))


@router.get("/drift", response_model=ApiResponse[ReconcileResultOut], summary="资源漂移检查")
def drift(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    resource_id: int | None = None,
    cloud_type: str | None = None,
    resource_type: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "view")),
):
    if resource_id is not None:
        RBACService.require_resource_access(db, user, resource_id, "view")
        resource_ids: set[int] | None = {resource_id}
    else:
        resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    return ok(CloudResourceCenterService.drift_check(
        db, page=page, page_size=page_size, resource_ids=resource_ids,
        resource_id=resource_id, cloud_type=cloud_type, resource_type=resource_type,
    ))


@router.post("/resources/{resource_id}/reconcile", response_model=ApiResponse[DriftCheckOut], summary="资源对账")
def reconcile(
    resource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("resource", "sync")),
):
    RBACService.require_resource_access(db, user, resource_id, "admin")
    return ok(CloudResourceCenterService.reconcile_resource(db, resource_id, user.id))


@router.get("/topology", response_model=ApiResponse[CloudTopologyOut], summary="资源关系拓扑")
def topology(db: Session = Depends(get_db), user: User = Depends(require_permission("cloud_resource", "view"))):
    return ok(CloudResourceCenterService.topology(
        db, resource_ids=RBACService.accessible_resource_ids(db, user, "view"),
    ))


@router.get("/cost-summary", response_model=ApiResponse[CloudCostSummaryOut], summary="成本汇总")
def cost_summary(
    response: Response,
    billing_cycle: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "cost", min_role="admin", allow_site_viewer=True)),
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
    user: User = Depends(require_permission("cloud_resource", "view")),
):
    if resource_id is not None:
        RBACService.require_resource_access(db, user, resource_id, "view")
        resource_ids: set[int] | None = {resource_id}
    else:
        resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    return ok(
        CloudResourceCenterService.operations_feed(
            db,
            page=page,
            page_size=page_size,
            resource_ids=resource_ids,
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
    user: User = Depends(require_any_permission(("audit", "read"), ("ops", "audit_read"))),
):
    if resource_id is not None:
        RBACService.require_resource_access(db, user, resource_id, "audit")
        resource_ids: set[int] | None = {resource_id}
    else:
        resource_ids = RBACService.accessible_resource_ids(db, user, "audit")
    return ok(
        CloudResourceCenterService.operations_feed(
            db,
            page=page,
            page_size=page_size,
            resource_ids=resource_ids,
            keyword=keyword,
            severity=severity,
            source=source,
            resource_id=resource_id,
            include_command_audit=RBACService.check_permission(db, user.id, "ops", "audit_read"),
        )
    )
