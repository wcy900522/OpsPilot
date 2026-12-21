"""Import and read immutable product catalog versions."""
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.cloud_product_catalog import (
    CloudCatalogProduct as Product, CloudCatalogPublication as Publication,
    CloudCatalogRelease as Release, CloudCatalogResourceType as ResourceType,
)
from app.models.resource_type_catalog import CloudResourceTypeCatalog
from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
from app.services.providers.native_inventory import canonical_type
from app.schemas.cloud_product_catalog import CatalogDataset

CATEGORIES = {
    "compute": "计算", "container": "容器", "network": "网络", "storage": "存储",
    "database": "数据库", "middleware": "中间件", "security": "安全", "observability": "监控与日志",
    "cdn_edge": "CDN 与边缘计算", "big_data": "大数据", "ai": "人工智能", "developer_tools": "开发工具",
    "iot": "物联网", "domain_web": "域名与网站", "media": "媒体服务", "enterprise_other": "企业管理及其他云服务",
}
SUPPORTED = ("dedicated", "cross_service_only")


def _hash(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _set_publication(db: Session, release: Release, publication: Publication | None) -> None:
    now = datetime.now(timezone.utc)
    if publication is None:
        db.add(Publication(provider=release.provider, release_id=release.id, published_at=now))
    elif publication.release_id != release.id:
        publication.release_id = release.id
        publication.published_at = now


def activate_version(db: Session, provider: str, version: str) -> None:
    publication = db.scalar(select(Publication).where(Publication.provider == provider).with_for_update())
    release = db.scalar(select(Release).where(Release.provider == provider, Release.version == version))
    if release is None:
        raise ValueError(f"unknown catalog version: {provider}/{version}")
    _set_publication(db, release, publication)


def import_dataset(db: Session, dataset: CatalogDataset, *, publish: bool = True) -> dict:
    publication = db.scalar(select(Publication).where(Publication.provider == dataset.provider).with_for_update())
    products = {
        entry.product_code: entry.model_dump(mode="json")
        for entry in dataset.products
    }
    for entry in products.values():
        entry["resource_types"].sort(key=lambda row: row["resource_type_code"])
    sources = [source.model_dump(mode="json") for source in dataset.sources]
    fingerprint = _hash({
        "products": products, "official_total": dataset.official_total,
        "sources": sorted((item["key"], item["url"], item["role"]) for item in sources),
    })
    same_version = db.scalar(select(Release).where(Release.provider == dataset.provider, Release.version == dataset.version))
    if same_version is not None and same_version.fingerprint != fingerprint:
        raise ValueError(f"immutable catalog version already exists: {dataset.provider}/{dataset.version}")
    existing = same_version or db.scalar(
        select(Release).where(Release.provider == dataset.provider, Release.fingerprint == fingerprint)
    )
    if existing is not None:
        # Re-importing an old snapshot must not move the active version backwards.
        if publish and publication is None:
            _set_publication(db, existing, publication)
        return {"provider": dataset.provider, "version": existing.version, "changed": False, "products": len(products)}

    active_id = publication.release_id if publication else None
    previous = {}
    if active_id is not None:
        previous_types = defaultdict(list)
        for item in db.scalars(
            select(ResourceType).join(Product, Product.id == ResourceType.product_id)
            .where(Product.release_id == active_id).order_by(ResourceType.resource_type_code)
        ):
            previous_types[item.product_id].append(_type_entry(item))
        for row in db.scalars(select(Product).where(Product.release_id == active_id)):
            previous[row.product_code] = _product_entry(row, previous_types[row.id])
    added = sorted(products.keys() - previous.keys())
    removed = sorted(previous.keys() - products.keys())
    updated = sorted(code for code in products.keys() & previous.keys() if products[code] != previous[code])

    release = Release(
        provider=dataset.provider, version=dataset.version, fingerprint=fingerprint,
        fetched_at=dataset.fetched_at, sources=sources, official_total=dataset.official_total,
    )
    db.add(release)
    db.flush()
    for original in products.values():
        entry = dict(original)
        resources = entry.pop("resource_types")
        code, name, category, status = (entry.pop(field) for field in ("product_code", "name", "category", "status"))
        search_text = " ".join(filter(None, [code, name, entry["english_name"], entry["official_code"], *entry["aliases"]]))
        row = Product(release_id=release.id, product_code=code, name=name, category=category,
                      status=status, search_text=search_text, details=entry)
        db.add(row)
        db.flush()
        for source in resources:
            resource = dict(source)
            db.add(ResourceType(
                product_id=row.id, resource_type_code=resource.pop("resource_type_code"),
                adapter_status=resource.pop("adapter_status"), details=resource,
            ))
    if publish:
        _set_publication(db, release, publication)
    return {"provider": dataset.provider, "version": dataset.version, "changed": True,
            "products": len(products), "added": added, "updated": updated, "removed": removed}


def _type_entry(row: ResourceType) -> dict:
    return {"resource_type_code": row.resource_type_code, "adapter_status": row.adapter_status, **row.details}


def _types_for_product(db: Session, product_id: int) -> list[dict]:
    return [_type_entry(row) for row in db.scalars(
        select(ResourceType).where(ResourceType.product_id == product_id).order_by(ResourceType.resource_type_code)
    )]


def _product_entry(row: Product, types: list[dict]) -> dict:
    return {"product_code": row.product_code, "name": row.name, "category": row.category,
            "status": row.status, **row.details, "resource_types": types}


def _live_products():
    return select(Product, Release).join(Release, Release.id == Product.release_id).join(
        Publication, Publication.release_id == Release.id
    )


def _version_entry(release: Release) -> dict:
    return {"provider": release.provider, "version": release.version, "fetched_at": release.fetched_at,
            "sha256": release.fingerprint, "sources": release.sources, "official_total": release.official_total}


def _type_summary_query(product_ids):
    return select(
        ResourceType.product_id, func.count(ResourceType.id).label("types"),
        func.sum(case((ResourceType.adapter_status.in_(SUPPORTED), 1), else_=0)).label("supported"),
        func.sum(case((ResourceType.adapter_status == "not_integrated", 1), else_=0)).label("unintegrated")
    ).where(ResourceType.product_id.in_(product_ids)).group_by(ResourceType.product_id)


def _product_resource_counts(db: Session, products, resource_ids) -> dict[int, int]:
    """Count active, authorized inventory using explicit catalog type mappings."""
    inventory = select(
        func.lower(CloudResource.cloud_type), func.upper(CloudResource.resource_type),
        func.count(CloudResource.id),
    ).where(CloudResource.inventory_state == "active", resource_display_condition())
    if resource_ids is not None:
        inventory = inventory.where(CloudResource.id.in_(resource_ids))
    inventory_counts = {(cloud, code): count for cloud, code, count in db.execute(
        inventory.group_by(func.lower(CloudResource.cloud_type), func.upper(CloudResource.resource_type))
    )}
    product_types = defaultdict(set)
    for product, release in db.execute(products):
        # These inventory-only families have no dedicated type in the published
        # product snapshot yet. Keep the association explicit and provider-scoped.
        if release.provider == "aliyun":
            native_types = {
                "ram": ("ACS::RAM::Role", "ACS::RAM::User"),
                "ecs": ("ACS::ECS::AutoSnapshotPolicy", "ACS::ECS::NetworkInterface"),
                "vpc": ("ACS::VPC::RouteTable",),
                "sas": ("ACS::ThreatDetection::Instance",),
                "bailian": ("ACS::ModelStudio::Workspace",),
                "ssl-certificate": ("ACS::SSLCertificatesService::Certificate",),
                "p-f41f57e582d0": ("ACS::Domain::Domain",),
            }.get(product.product_code, ())
            product_types[product.id].update(
                (release.provider, canonical_type(release.provider, native).value.upper())
                for native in native_types
            )
    for kind, cloud in db.execute(
        select(ResourceType, Release.provider).join(Product, Product.id == ResourceType.product_id)
        .join(Release, Release.id == Product.release_id)
        .where(Product.id.in_(products.with_only_columns(Product.id)))
    ):
        details = kind.details
        code = details.get("cmdb_type")
        native = details.get("legacy_scan_type") or details.get("native_type")
        if code:
            product_types[kind.product_id].add((cloud, code.upper()))
        elif native:
            product_types[kind.product_id].add((cloud, canonical_type(cloud, native).value.upper()))
    return {product_id: sum(inventory_counts.get(key, 0) for key in keys)
            for product_id, keys in product_types.items() if keys}


def list_products(db: Session, *, provider=None, category=None, keyword=None, page=1, page_size=50, only_with_resources=False, with_resource_counts=False, resource_ids=None) -> dict:
    products = _live_products()
    if provider:
        products = products.where(Release.provider == provider)
    if category:
        products = products.where(Product.category == category)
    if keyword and keyword.strip():
        products = products.where(Product.search_text.icontains(keyword.strip(), autoescape=True))
    resource_counts = _product_resource_counts(db, products, resource_ids) if with_resource_counts or only_with_resources else {}
    if only_with_resources:
        products = products.where(Product.id.in_([pid for pid, count in resource_counts.items() if count > 0]))
    ids = products.with_only_columns(Product.id).subquery()
    summaries = _type_summary_query(select(ids.c.id)).subquery()
    counts = db.execute(select(
        func.coalesce(func.sum(summaries.c.types), 0), func.count().filter(summaries.c.supported > 0),
        func.count().filter(summaries.c.types == summaries.c.unintegrated),
    )).one()
    category_counts = dict(db.execute(
        products.with_only_columns(Product.category, func.count(Product.id)).group_by(Product.category)
    ).all())
    rows = db.execute(
        products.outerjoin(summaries, summaries.c.product_id == Product.id)
        .add_columns(summaries.c.types, summaries.c.supported, summaries.c.unintegrated)
        .order_by(Release.provider, Product.category, Product.product_code)
        .offset((page - 1) * page_size).limit(page_size)
    )
    items = [{
        "provider": release.provider, "catalog_version": release.version, "updated_at": release.fetched_at,
        "product_code": item.product_code, "name": item.name, "category": item.category, "status": item.status,
        **item.details, "resource_type_count": types or 0, "supported_resource_type_count": supported or 0,
        "collection_status": "supported" if supported else "not_integrated" if types and types == unintegrated else "unverified",
        "resource_count": resource_counts.get(item.id),
    } for item, release, types, supported, unintegrated in rows]
    return {"items": items, "total": sum(category_counts.values()), "page": page, "page_size": page_size,
            "categories": [{"code": code, "name": name, "count": category_counts.get(code, 0)}
                           for code, name in CATEGORIES.items()],
            "summary": {"resource_types": counts[0], "supported_products": counts[1],
                        "not_integrated_products": counts[2],
                        "unverified_products": sum(category_counts.values()) - counts[1] - counts[2],
                        "discovery_success_rate": None},
            "versions": list_versions(db, provider=provider)}


def list_versions(db: Session, *, provider=None) -> list[dict]:
    statement = select(Release).join(Publication, Publication.release_id == Release.id).order_by(Release.provider)
    if provider:
        statement = statement.where(Release.provider == provider)
    return [_version_entry(release) for release in db.scalars(statement)]


def product_detail(db: Session, provider: str, product_code: str) -> dict | None:
    match = db.execute(_live_products().where(Release.provider == provider, Product.product_code == product_code)).one_or_none()
    if match is None:
        return None
    product, release = match
    return {**_product_entry(product, _types_for_product(db, product.id)),
            "provider": provider, "catalog_version": release.version, "updated_at": release.fetched_at,
            "sources": release.sources}


def discovery_observations(db: Session, product: dict, account_id: int) -> list[dict]:
    """Project an administrator's legacy account observations alongside the catalog."""
    keys = {entry["legacy_scan_type"] for entry in product["resource_types"] if entry["legacy_scan_type"]}
    by_type = {}
    if keys:
        by_type = {row.native_type: row for row in db.scalars(select(CloudResourceTypeCatalog).where(
            CloudResourceTypeCatalog.account_id == account_id,
            CloudResourceTypeCatalog.cloud_type == product["provider"],
            CloudResourceTypeCatalog.native_type.in_(keys),
        ))}
    observations = []
    for entry in product["resource_types"]:
        scan = by_type.get(entry["legacy_scan_type"])
        status = "waiting_sync" if entry["adapter_status"] in SUPPORTED else entry["adapter_status"]
        count = message = None
        if scan:
            status = scan.status
            if status == "empty" and scan.resource_count == 0:
                count = 0
            if status == "observed" and scan.resource_count is not None and scan.resource_count > 0:
                count = scan.resource_count
            if status == "access_denied":
                message = "需要账号授权"
        observations.append({"resource_type_code": entry["resource_type_code"], "status": status,
                             "resource_count": count, "message": message,
                             "observed_at": scan.observed_at if scan else None})
    return observations
