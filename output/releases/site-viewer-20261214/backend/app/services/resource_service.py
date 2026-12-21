"""Resource query service: search, filter, sort, paginate, detail."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
from app.schemas.common import Page
from app.schemas.cloud_resource import CloudResourceDetail, CloudResourceListItem

# Columns the API is allowed to sort by (prevents arbitrary column injection).
_SORTABLE = {
    "id": CloudResource.id,
    "instance_name": CloudResource.instance_name,
    "instance_id": CloudResource.instance_id,
    "resource_type": CloudResource.resource_type,
    "cloud_type": CloudResource.cloud_type,
    "region": CloudResource.region,
    "status": CloudResource.status,
    "created_time": CloudResource.created_time,
    "sync_time": CloudResource.sync_time,
}


def _apply_filters(
    stmt: Select,
    *,
    keyword: Optional[str],
    cloud_type: Optional[str],
    resource_type: Optional[str],
    region: Optional[str],
    status: Optional[str],
    account_id: Optional[int],
) -> Select:
    stmt = stmt.where(CloudResource.inventory_state == "active", resource_display_condition())
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(
            or_(
                CloudResource.instance_name.ilike(like),
                CloudResource.instance_id.ilike(like),
                CloudResource.public_ip.ilike(like),
                CloudResource.private_ip.ilike(like),
            )
        )
    if cloud_type:
        stmt = stmt.where(func.lower(CloudResource.cloud_type) == cloud_type.strip().lower())
    if resource_type:
        stmt = stmt.where(func.upper(CloudResource.resource_type) == resource_type.strip().upper())
    if region:
        stmt = stmt.where(CloudResource.region == region)
    if status:
        stmt = stmt.where(CloudResource.status == status)
    if account_id:
        stmt = stmt.where(CloudResource.account_id == account_id)
    return stmt


def list_resources(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    keyword: Optional[str] = None,
    cloud_type: Optional[str] = None,
    resource_type: Optional[str] = None,
    region: Optional[str] = None,
    status: Optional[str] = None,
    account_id: Optional[int] = None,
    sort_by: str = "sync_time",
    order: str = "desc",
) -> Page[CloudResourceListItem]:
    base = _apply_filters(
        select(CloudResource),
        keyword=keyword,
        cloud_type=cloud_type,
        resource_type=resource_type,
        region=region,
        status=status,
        account_id=account_id,
    )

    total = db.execute(
        select(func.count()).select_from(base.subquery())
    ).scalar_one()

    sort_col = _SORTABLE.get(sort_by, CloudResource.sync_time)
    sort_col = sort_col.desc() if order.lower() == "desc" else sort_col.asc()

    stmt = (
        _apply_filters(
            select(CloudResource, CloudAccount.name),
            keyword=keyword,
            cloud_type=cloud_type,
            resource_type=resource_type,
            region=region,
            status=status,
            account_id=account_id,
        )
        .join(CloudAccount, CloudAccount.id == CloudResource.account_id)
        .order_by(sort_col, CloudResource.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    rows = db.execute(stmt).all()
    items = []
    for resource, account_name in rows:
        item = CloudResourceListItem.model_validate(resource)
        item.account_name = account_name
        items.append(item)

    return Page.create(items, total=total, page=page, page_size=page_size)


def get_resource_detail(db: Session, resource_id: int) -> CloudResourceDetail:
    row = db.execute(
        select(CloudResource, CloudAccount.name)
        .join(CloudAccount, CloudAccount.id == CloudResource.account_id)
        .where(CloudResource.id == resource_id, resource_display_condition())
    ).first()
    if row is None:
        raise NotFoundError("资源不存在")
    resource, account_name = row
    detail = CloudResourceDetail.model_validate(resource)
    detail.account_name = account_name
    return detail
