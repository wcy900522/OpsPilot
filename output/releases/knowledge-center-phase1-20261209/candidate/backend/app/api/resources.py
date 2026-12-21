"""Resource (CMDB asset) endpoints."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
from app.database.session import get_db
from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
from app.models.cloud_account import CloudAccount
from app.models.application import Application
from app.models.finops import ApplicationResourceBinding
from app.models.enums import CloudType, ResourceStatus, ResourceType, SyncTrigger
from app.models.user import User
from app.schemas.cloud_resource import CloudResourceDetail, CloudResourceListItem, ResourceApplicationReference
from app.schemas.common import ApiResponse, Page, ok
from app.services import sync_service
from app.services.cloud_resource_center_service import CloudResourceCenterService
from app.services.rbac_service import RBACService
from app.services.finops_service import FinOpsService
from app.utils.regions import region_label

router = APIRouter(prefix="/resources", tags=["资产中心 Resources"])


@router.get(
    "/filters",
    response_model=ApiResponse[Dict[str, Any]],
    summary="资源筛选项",
)
def resource_filters(
    db: Session = Depends(get_db), user: User = Depends(require_permission("cloud_resource", "view"))
):
    known_clouds = {cloud.value: cloud.label for cloud in CloudType}
    resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    scope_conditions = [resource_display_condition()]
    if resource_ids is not None:
        scope_conditions.append(CloudResource.id.in_(resource_ids))
    discovered_clouds = {
        str(code).strip().lower()
        for code in (
            db.execute(select(CloudResource.cloud_type).where(*scope_conditions)).scalars().all()
        )
        if code and str(code).strip()
    }
    # Keep supported providers available before their first sync, then include
    # anything configured in CMDB so a newly added provider never needs a
    # frontend option-list change.
    cloud_codes = [cloud.value for cloud in CloudType]
    cloud_codes.extend(sorted(discovered_clouds - set(cloud_codes)))
    regions = [
        r[0]
        for r in db.execute(
            select(CloudResource.region)
            .where(CloudResource.inventory_state == "active", CloudResource.region.isnot(None), *scope_conditions)
            .distinct()
            .order_by(CloudResource.region)
        ).all()
    ]
    from app.services.resource_catalog_service import list_scan_catalog
    catalog = list_scan_catalog(db, resource_ids, include_services=False, only_with_resources=True)
    type_options = {t.value: {"value":t.value,"label":t.label} for t in ResourceType if t!=ResourceType.CLOUD_NATIVE}
    for item in catalog:
        if item['source'] == 'official_sdk_service_catalog':
            continue
        type_options.setdefault(item['resource_type'], {"value":item['resource_type'],"label":item['label']})
    return ok(
        {
            "cloud_types": [
                {"value": code, "label": known_clouds.get(code, code)}
                for code in cloud_codes
            ],
            "resource_types": list(type_options.values()),
            "statuses": [s.value for s in ResourceStatus if s not in {ResourceStatus.MISSING, ResourceStatus.UNREPORTED}],
            "regions": [{"value": r, "label": region_label(r)} for r in regions],
        }
    )


@router.get('/type-catalog', summary='资源类型及服务目录（含零资源、未开通及未接入类型）')
def resource_type_catalog(
    cloud_type: str | None = None,
    keyword: str | None = None,
    status: str | None = None,
    only_with_resources: bool = True,
    page: int = Query(1,ge=1),
    page_size: int = Query(50,ge=1,le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission('cloud_resource','view')),
):
    from app.services.resource_catalog_service import list_scan_catalog
    resource_ids = RBACService.accessible_resource_ids(db,user,'view')
    return ok(list_scan_catalog(db,resource_ids,cloud_type=cloud_type,keyword=keyword,status=status,page=page,page_size=page_size,only_with_resources=only_with_resources))


@router.get(
    "",
    response_model=ApiResponse[Page[CloudResourceListItem]],
    summary="资源列表（搜索/筛选/分页/排序）",
)
def list_resources(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "view")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    skip: Optional[int] = Query(None, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="实例名称/ID/IP 模糊搜索"),
    cloud_type: Optional[str] = Query(None),
    cloud: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    region: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    account_id: Optional[int] = Query(None),
    sort_by: str = Query("sync_time"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
):
    if limit is not None:
        page_size = limit
    if skip is not None:
        page = (skip // page_size) + 1
    cloud_type = cloud_type or cloud
    resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    result = CloudResourceCenterService.list_resources(
        db,
        page=page,
        page_size=page_size,
        resource_ids=resource_ids,
        keyword=keyword,
        cloud_type=cloud_type,
        resource_type=resource_type,
        region=region,
        status=status,
        account_id=account_id,
        sort_by=sort_by,
        order=order,
    )
    return ok(result)


@router.get(
    "/{resource_id}",
    response_model=ApiResponse[CloudResourceDetail],
    summary="资源详情",
)
def get_resource(
    resource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "view")),
):
    RBACService.require_resource_access(db, user, resource_id, "view")
    return ok(CloudResourceCenterService.get_resource(db, resource_id))


@router.get(
    "/{resource_id}/applications",
    response_model=ApiResponse[Page[ResourceApplicationReference]],
    dependencies=[Depends(require_permission("app", "read"))],
    summary="资产已确认的可见应用归属",
)
def resource_applications(
    resource_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cloud_resource", "view")),
):
    RBACService.require_resource_access(db, user, resource_id, "view")
    _, visible = FinOpsService.data_scope(db, user_id=user.id, role=user.role)
    bindings = select(ApplicationResourceBinding.application_id).where(
        ApplicationResourceBinding.cloud_resource_id == resource_id,
        ApplicationResourceBinding.confidence == "confirmed",
        ApplicationResourceBinding.valid_to.is_(None),
    )
    stmt = select(Application.id, Application.name, Application.code).where(Application.id.in_(bindings))
    if visible is not None:
        stmt = stmt.where(Application.id.in_(visible))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(Application.id).offset((page - 1) * page_size).limit(page_size)).mappings()
    return ok(Page.create([ResourceApplicationReference(**row) for row in rows], total, page, page_size))


@router.post(
    "/{resource_id}/refresh",
    response_model=ApiResponse[Dict[str, Any]],
    summary="刷新资源",
)
def refresh_resource(
    resource_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("resource", "sync", min_role="admin")),
    request: Request = None,
):
    resource = db.get(CloudResource, resource_id)
    if not resource:
        from app.core.exceptions import AppException

        raise AppException("资源不存在", status_code=404)
    account = db.get(CloudAccount, resource.account_id)
    if not account:
        from app.core.exceptions import AppException

        raise AppException("资源关联云账号不存在", status_code=404)
    task = sync_service.start_sync(
        db, account, background_tasks, trigger=SyncTrigger.MANUAL
    )
    record_audit_change(
        request,
        entity="cloud_resource_refresh",
        entity_id=resource.id,
        before=None,
        after={
            "resource_id": resource.id,
            "account_id": resource.account_id,
            "sync_task_id": task.id,
            "sync_status": task.status,
            "trigger": SyncTrigger.MANUAL.value,
        },
    )
    return ok({
        "id": resource.id,
        "task_id": task.id,
        "status": task.status,
        "message": "已触发所属云账号真实同步",
    })
