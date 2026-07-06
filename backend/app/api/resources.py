"""Resource (CMDB asset) endpoints."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.cloud_resource import CloudResource
from app.models.enums import CloudType, ResourceStatus, ResourceType
from app.models.user import User
from app.schemas.cloud_resource import CloudResourceDetail, CloudResourceListItem
from app.schemas.common import ApiResponse, Page, ok
from app.services import resource_service
from app.utils.regions import region_label

router = APIRouter(prefix="/resources", tags=["资产中心 Resources"])


@router.get(
    "/filters",
    response_model=ApiResponse[Dict[str, Any]],
    summary="资源筛选项",
)
def resource_filters(
    db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    regions = [
        r[0]
        for r in db.execute(
            select(CloudResource.region)
            .where(CloudResource.region.isnot(None))
            .distinct()
            .order_by(CloudResource.region)
        ).all()
    ]
    return ok(
        {
            "cloud_types": [{"value": c.value, "label": c.label} for c in CloudType],
            "resource_types": [
                {"value": t.value, "label": t.label} for t in ResourceType
            ],
            "statuses": [s.value for s in ResourceStatus],
            "regions": [{"value": r, "label": region_label(r)} for r in regions],
        }
    )


@router.get(
    "",
    response_model=ApiResponse[Page[CloudResourceListItem]],
    summary="资源列表（搜索/筛选/分页/排序）",
)
def list_resources(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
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
    result = resource_service.list_resources(
        db,
        page=page,
        page_size=page_size,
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
    _: User = Depends(get_current_user),
):
    return ok(resource_service.get_resource_detail(db, resource_id))


@router.post(
    "/{resource_id}/refresh",
    response_model=ApiResponse[Dict[str, Any]],
    summary="刷新资源",
)
def refresh_resource(
    resource_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    resource = db.get(CloudResource, resource_id)
    if not resource:
        from app.core.exceptions import AppException

        raise AppException("资源不存在", status_code=404)
    return ok({"id": resource.id, "sync_time": resource.sync_time})
