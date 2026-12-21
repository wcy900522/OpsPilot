"""Product metadata and scoped observations for the multi-cloud center."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.models.cloud_account import CloudAccount
from app.schemas.cloud_product_catalog import Category, Provider
from app.schemas.common import ok
from app.services import cloud_product_catalog as catalog
from app.models.user import User
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/cloud-resource-center/product-catalog", tags=["云产品目录"])
catalog_reader = require_permission("cloud_resource", "view")
account_reader = require_permission("cloud_resource", "view", min_role="admin", allow_site_viewer=True)


@router.get("", summary="查询独立云产品目录")
def list_products(
    provider: Provider | None = None,
    category: Category | None = None,
    keyword: str | None = Query(None, max_length=200),
    only_with_resources: bool = True,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(catalog_reader),
):
    return ok(catalog.list_products(
        db, provider=provider, category=category, keyword=keyword, page=page, page_size=page_size,
        only_with_resources=only_with_resources, with_resource_counts=True,
        resource_ids=RBACService.accessible_resource_ids(db, user, "view"),
    ))


@router.get("/versions", summary="查询七家厂商已发布的版本和来源")
def versions(provider: Provider | None = None, db: Session = Depends(get_db), _=Depends(catalog_reader)):
    return ok(catalog.list_versions(db, provider=provider))


def _find_product(db, provider, product_code):
    product = catalog.product_detail(db, provider, product_code)
    if product is None:
        raise HTTPException(status_code=404, detail="产品目录中没有该产品")
    return product


@router.get("/{provider}/{product_code}", summary="查看产品与资源类型")
def product_detail(provider: Provider, product_code: str, db: Session = Depends(get_db), _=Depends(catalog_reader)):
    return ok(_find_product(db, provider, product_code))


@router.get("/{provider}/{product_code}/discovery", summary="查看指定云账号已有的采集观察")
def discovery(
    provider: Provider,
    product_code: str,
    account_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    _=Depends(account_reader),
):
    product = _find_product(db, provider, product_code)
    existing = db.scalar(select(CloudAccount.id).where(CloudAccount.id == account_id, CloudAccount.cloud_type == provider))
    if existing is None:
        raise HTTPException(status_code=404, detail="没有该厂商的云账号")
    return ok({"account_id": account_id, "items": catalog.discovery_observations(db, product, account_id)})
