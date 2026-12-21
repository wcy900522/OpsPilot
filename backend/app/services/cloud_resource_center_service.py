"""Cloud Resource Center service layer."""
from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import Select, case, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.services.observation_window import preceding_day
from app.core.secret_redaction import redact_secret_fields
from app.database.session import SessionLocal
from app.models.application import Application
from app.models.environment import Environment
from app.models.finops import ApplicationResourceBinding, CloudCostLineItem
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
from app.models.cloud_resource_center import (
    CloudProviderRegistry,
    CloudRegion,
    CloudRequestLog,
    CloudResourceCost,
    CloudResourceHistory,
    CloudResourceDriftFact,
    CloudResourceDriftObservation,
    CloudResourceOperation,
    CloudResourceTask,
)
from app.models.enums import ResourceStatus, ResourceType
from app.models.user import User
from app.schemas.common import Page
from app.schemas.cloud_resource_center import CloudCenterResourceDetail, CloudCenterResourceItem, DriftCheckOut, ReconcileResultOut
from app.services.domain_dns_service import domain_dns_inventory
from app.services.providers import provider_from_account, supported_clouds
from app.services.providers.base import NormalizedResource
from app.services.providers.domain_inventory import registered_domain_summary
from app.services.providers.inventory_api import safe_error, safe_message
from app.services.region_directory_service import record_provider_regions
from app.services.rbac_service import RBACService


logger = logging.getLogger("opspilot.cloud_center")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _escape_like(value: str) -> str:
    r"""Escape LIKE/ILIKE wildcards so user input matches literally.

    Without this a keyword such as ``100%`` or ``a_b`` is treated as a pattern
    (``%`` = any run, ``_`` = any char). Callers must pass ``escape="\\"``.
    """
    return (
        value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )


def _decimal_amount(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value or 0))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


def _money_value(value: Any) -> float:
    return float(_decimal_amount(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


RESOURCE_TYPE_ALIASES = {
    "ecs": ResourceType.ECS.value,
    "cvm": ResourceType.ECS.value,
    "rds": ResourceType.RDS.value,
    "redis": ResourceType.REDIS.value,
    "oss": ResourceType.OSS.value,
    "cos": ResourceType.OSS.value,
    "slb": ResourceType.LB.value,
    "clb": ResourceType.LB.value,
    "lb": ResourceType.LB.value,
    "vpc": ResourceType.VPC.value,
    "eip": ResourceType.EIP.value,
    "security-group": ResourceType.SECURITY_GROUP.value,
    "security_group": ResourceType.SECURITY_GROUP.value,
    "kubernetes": ResourceType.K8S.value,
    "k8s": ResourceType.K8S.value,
    "disk": ResourceType.DISK.value,
    "disks": ResourceType.DISK.value,
    "cbs": ResourceType.DISK.value,
    "cloud_disk": ResourceType.DISK.value,
    "snapshot": ResourceType.SNAPSHOT.value,
    "snapshots": ResourceType.SNAPSHOT.value,
    "image": ResourceType.IMAGE.value,
    "images": ResourceType.IMAGE.value,
    "dns": ResourceType.DNS.value,
    "subnet": ResourceType.SUBNET.value,
    "subnets": ResourceType.SUBNET.value,
}


ACTION_LABELS = {
    "start": "启动",
    "stop": "停止",
    "restart": "重启",
    "delete": "删除",
    "resize": "变更配置",
    "backup": "备份",
    "restore": "恢复",
    "tag": "标签变更",
    "create_snapshot": "创建快照",
    "create_image": "创建镜像",
}


RESOURCE_SORT_COLUMNS = {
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


def normalize_resource_type(resource_type: str | None) -> str | None:
    if not resource_type:
        return None
    key = resource_type.strip()
    return RESOURCE_TYPE_ALIASES.get(key.lower(), key.upper())


def _page(db: Session, stmt: Select, count_stmt: Select, page: int, page_size: int):
    total = int(db.scalar(count_stmt) or 0)
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return rows, total


def _scalar_page(db: Session, stmt: Select, count_stmt: Select, page: int, page_size: int):
    total = int(db.scalar(count_stmt) or 0)
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return Page.create(rows, total=total, page=page, page_size=page_size)


def _resource_summary(resource: CloudResource) -> dict[str, Any]:
    raw = resource.raw_data or {}
    if resource.resource_type == ResourceType.DOMAIN.value:
        return registered_domain_summary(raw)
    if resource.resource_type == ResourceType.DISK.value:
        return {
            "size_gb": raw.get("Size") or raw.get("DiskSize") or raw.get("normalized_size_gb"),
            "category": raw.get("Category") or raw.get("DiskType") or raw.get("normalized_category"),
            "attached_instance": raw.get("InstanceId") or ",".join(raw.get("AttachedInstances") or []),
        }
    if resource.resource_type == ResourceType.SNAPSHOT.value:
        return {
            "progress": raw.get("Progress") or raw.get("Percent"),
            "source_disk": raw.get("SourceDiskId") or raw.get("DiskId"),
            "size_gb": raw.get("SourceDiskSize") or raw.get("DiskSize"),
        }
    if resource.resource_type == ResourceType.IMAGE.value:
        return {
            "os": raw.get("OSType") or raw.get("Platform") or raw.get("OsName"),
            "image_type": raw.get("ImageOwnerAlias") or raw.get("ImageType") or raw.get("ImageSource"),
            "architecture": raw.get("Architecture"),
        }
    return {}


def _allowed_image_condition():
    return or_(
        func.lower(CloudResource.raw_data["normalized_image_scope"].astext).in_(["custom", "shared"]),
        func.lower(CloudResource.raw_data["ImageOwnerAlias"].astext).in_(["self", "others", "shared"]),
        func.upper(CloudResource.raw_data["ImageType"].astext).in_(["PRIVATE_IMAGE", "SHARED_IMAGE", "CUSTOM_IMAGE"]),
        func.lower(CloudResource.raw_data["ImageSource"].astext).in_(["self", "private", "custom", "shared"]),
    )


def _short_text(value: Any, limit: int = 180) -> str:
    if value is None:
        return ""
    text = str(value).strip().replace("\n", " ")
    return text[:limit]


def _raw_lookup(raw: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in raw and raw.get(key) not in {None, ""}:
            return raw.get(key)
    return None


def _resource_state(resource: CloudResource) -> dict[str, Any]:
    return {
        "instance_name": resource.instance_name,
        "region": resource.region,
        "zone": resource.zone,
        "status": resource.status,
        "public_ip": resource.public_ip,
        "private_ip": resource.private_ip,
        "tags": resource.tags or {},
        "inventory_state": resource.inventory_state,
    }


def _resource_history_state(resource: CloudResource) -> dict[str, Any]:
    state = _resource_state(resource)
    state.update({
        "raw_data": resource.raw_data,
        "created_time": resource.created_time.isoformat() if resource.created_time else None,
        "sync_time": resource.sync_time.isoformat() if resource.sync_time else None,
        "missing_since": resource.missing_since.isoformat() if resource.missing_since else None,
    })
    return state


def _normalized_state(resource: NormalizedResource) -> dict[str, Any]:
    return {
        "instance_name": resource.instance_name,
        "region": resource.region,
        "zone": resource.zone,
        "status": resource.status,
        "public_ip": resource.public_ip,
        "private_ip": resource.private_ip,
        "tags": resource.tags or {},
        "inventory_state": "active",
    }


def _drift_item(
    resource: CloudResource,
    live: NormalizedResource | None,
    error: str | None = None,
) -> DriftCheckOut:
    if error:
        return DriftCheckOut(
            resource_id=resource.id,
            instance_id=resource.instance_id,
            resource_type=resource.resource_type,
            cloud_type=resource.cloud_type,
            status="unavailable",
            drift_count=0,
            details={"provider": {"error": error}},
            error=error,
        )
    if live is None:
        missing_is_expected = resource.inventory_state == "missing"
        return DriftCheckOut(
            resource_id=resource.id,
            instance_id=resource.instance_id,
            resource_type=resource.resource_type,
            cloud_type=resource.cloud_type,
            status="matched" if missing_is_expected else "drifted",
            drift_count=0 if missing_is_expected else 1,
            details=None if missing_is_expected else {
                "existence": {"expected": "present", "actual": "missing upstream"}
            },
        )
    current = _resource_state(resource)
    upstream = _normalized_state(live)
    details = {
        field: {"expected": upstream[field], "actual": current[field]}
        for field in upstream
        if upstream[field] != current[field]
    }
    return DriftCheckOut(
        resource_id=resource.id,
        instance_id=resource.instance_id,
        resource_type=resource.resource_type,
        cloud_type=resource.cloud_type,
        status="drifted" if details else "matched",
        drift_count=len(details),
        details=details or None,
    )


def _state_hash(value: Any) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _persist_drift_fact(
    db: Session,
    *,
    resource: CloudResource,
    live: NormalizedResource | None,
    item: DriftCheckOut,
    source: str,
    scan_id: str,
    observed_at: datetime,
    existing_fact: CloudResourceDriftFact | None = None,
    fact_preloaded: bool = False,
) -> CloudResourceDriftFact:
    """Upsert the current fact and retain append-only observation evidence."""
    expected_state = _normalized_state(live) if live is not None else None
    actual_state = _resource_state(resource)
    expected_hash = _state_hash(expected_state)
    actual_hash = _state_hash(actual_state)
    # ``cloud_resource_drift_fact`` is unique on ``resource_id`` (one current
    # fact per resource). Pick the newest row defensively in case a deployment
    # predates that constraint and left duplicates behind.
    def _apply_current_state(target: CloudResourceDriftFact) -> None:
        target.account_id = resource.account_id
        target.cloud_type = resource.cloud_type
        target.resource_type = resource.resource_type
        target.status = item.status
        target.drift_count = item.drift_count
        target.expected_hash = expected_hash
        target.actual_hash = actual_hash
        target.difference = item.details
        target.observed_at = observed_at
        target.source = source
        target.scan_id = scan_id
        target.error = item.error

    fact = existing_fact
    if not fact_preloaded:
        fact = db.scalar(
            select(CloudResourceDriftFact)
            .where(CloudResourceDriftFact.resource_id == resource.id)
            .order_by(CloudResourceDriftFact.id.desc())
        )
    if fact is None:
        fact = CloudResourceDriftFact(resource_id=resource.id)
        # Populate every NOT NULL column *before* flushing: the SAVEPOINT insert
        # below writes the row immediately, so leaving account_id/cloud_type/...
        # unset until after the flush would trip their NOT NULL constraints.
        _apply_current_state(fact)
        try:
            # Isolate the insert in a SAVEPOINT so a concurrent scan that wins
            # the unique(resource_id) race raises here instead of aborting the
            # caller's whole transaction; then reuse the row it committed.
            with db.begin_nested():
                db.add(fact)
                db.flush()
        except IntegrityError:
            if fact in db.new:
                db.expunge(fact)
            fact = db.scalar(
                select(CloudResourceDriftFact)
                .where(CloudResourceDriftFact.resource_id == resource.id)
                .order_by(CloudResourceDriftFact.id.desc())
            )
            if fact is None:
                raise
            _apply_current_state(fact)
    else:
        _apply_current_state(fact)
    db.add(CloudResourceDriftObservation(
        resource_id=resource.id,
        account_id=resource.account_id,
        cloud_type=resource.cloud_type,
        resource_type=resource.resource_type,
        instance_id=resource.instance_id,
        status=item.status,
        drift_count=item.drift_count,
        expected_hash=expected_hash,
        actual_hash=actual_hash,
        difference=item.details,
        observed_at=observed_at,
        source=source,
        scan_id=scan_id,
        error=item.error,
    ))
    item.observed_at = observed_at
    item.source = source
    return fact


def _resource_view_conditions(resource_ids: set[int] | None, operational_only: bool):
    conditions = [resource_display_condition()]
    if resource_ids is not None:
        conditions.append(CloudResource.id.in_(resource_ids))
    if operational_only:
        conditions.extend([
            CloudResource.inventory_state == "active",
            func.lower(CloudResource.status).in_((ResourceStatus.RUNNING.value.lower(), ResourceStatus.AVAILABLE.value.lower())),
        ])
    return conditions


class CloudResourceCenterService:
    @staticmethod
    def overview(db: Session, *, resource_ids: set[int] | None = None, operational_only: bool = False) -> dict[str, Any]:
        active = CloudResource.inventory_state == "active"
        scope_conditions = _resource_view_conditions(resource_ids, operational_only)
        discovered_since = utcnow() - timedelta(hours=24)
        total = int(db.scalar(select(func.count(CloudResource.id)).where(active, *scope_conditions)) or 0)
        new_resources_24h = int(db.scalar(select(func.count(CloudResource.id)).where(active, CloudResource.first_seen_at >= discovered_since, *scope_conditions)) or 0)
        missing_resources = int(db.scalar(select(func.count(CloudResource.id)).where(CloudResource.inventory_state == "missing", *scope_conditions)) or 0)
        scoped_accounts = select(CloudResource.account_id).where(*scope_conditions).distinct()
        active_accounts = int(db.scalar(select(func.count(CloudAccount.id)).where(CloudAccount.status == "active", CloudAccount.id.in_(scoped_accounts))) or 0)
        running = int(db.scalar(select(func.count(CloudResource.id)).where(active, func.lower(CloudResource.status) == ResourceStatus.RUNNING.value.lower(), *scope_conditions)) or 0)
        stopped = int(db.scalar(select(func.count(CloudResource.id)).where(active, func.lower(CloudResource.status) == ResourceStatus.STOPPED.value.lower(), *scope_conditions)) or 0)
        non_alerting = {ResourceStatus.RUNNING.value.lower(), ResourceStatus.AVAILABLE.value.lower(), ResourceStatus.STOPPED.value.lower(), ResourceStatus.NORMAL.value.lower(), ResourceStatus.UNREPORTED.value.lower()}
        abnormal = int(db.scalar(select(func.count(CloudResource.id)).where(active, or_(CloudResource.status.is_(None), ~func.lower(CloudResource.status).in_(non_alerting)), *scope_conditions)) or 0)
        untagged = int(db.scalar(select(func.count(CloudResource.id)).where(active, or_(CloudResource.tags.is_(None), CloudResource.tags == {}), *scope_conditions)) or 0)
        # The overview deliberately reads only the unified inventory table.
        # CloudResourceSnapshot/Image are management-side metadata tables and
        # must never be added here, otherwise one cloud asset is double counted.
        snapshots = int(db.scalar(select(func.count(CloudResource.id)).where(active, CloudResource.resource_type == ResourceType.SNAPSHOT.value, *scope_conditions)) or 0)
        images = int(db.scalar(select(func.count(CloudResource.id)).where(active, CloudResource.resource_type == ResourceType.IMAGE.value, *scope_conditions)) or 0)
        drift_scope = CloudResourceDriftFact.resource_id.in_(
            select(CloudResource.id).where(CloudResource.inventory_state == "active", *scope_conditions)
        )
        drifted_resources = int(db.scalar(select(func.count(CloudResourceDriftFact.id)).where(
            drift_scope, CloudResourceDriftFact.status == "drifted"
        )) or 0)
        drift_unavailable_resources = int(db.scalar(select(func.count(CloudResourceDriftFact.id)).where(
            drift_scope, CloudResourceDriftFact.status == "unavailable"
        )) or 0)
        drift_fact_count = int(db.scalar(select(func.count(CloudResourceDriftFact.id)).where(drift_scope)) or 0)
        drift_stale_resources = int(db.scalar(select(func.count(CloudResourceDriftFact.id)).where(
            drift_scope,
            CloudResourceDriftFact.observed_at < utcnow() - timedelta(hours=24),
        )) or 0)
        drift_observed_at = db.scalar(select(func.max(CloudResourceDriftFact.observed_at)).where(drift_scope))
        status_column = case(
            (func.lower(CloudResource.status) == ResourceStatus.RUNNING.value.lower(), ResourceStatus.RUNNING.value),
            else_=ResourceStatus.AVAILABLE.value,
        ) if operational_only else CloudResource.status
        return {
            "total_resources": total,
            "new_resources_24h": new_resources_24h,
            "missing_resources": missing_resources,
            "active_accounts": active_accounts,
            "running_resources": running,
            "stopped_resources": stopped,
            "abnormal_resources": abnormal,
            "untagged_resources": untagged,
            "expired_soon_resources": 0,
            "snapshots": snapshots,
            "images": images,
            "drifted_resources": drifted_resources,
            "drift_unavailable_resources": drift_unavailable_resources,
            "drift_fact_count": drift_fact_count,
            "drift_stale_resources": drift_stale_resources,
            "drift_observed_at": drift_observed_at,
            "by_cloud": CloudResourceCenterService._group(db, CloudResource.cloud_type, resource_ids=resource_ids, operational_only=operational_only),
            "by_type": CloudResourceCenterService._group(db, CloudResource.resource_type, resource_ids=resource_ids, operational_only=operational_only),
            "by_region": CloudResourceCenterService._group(db, CloudResource.region, resource_ids=resource_ids, operational_only=operational_only),
            "by_status": CloudResourceCenterService._group(db, status_column, resource_ids=resource_ids, operational_only=operational_only),
        }

    @staticmethod
    def _group(db: Session, column, *, resource_ids: set[int] | None = None, operational_only: bool = False) -> list[dict[str, Any]]:
        scope_conditions = _resource_view_conditions(resource_ids, operational_only)
        rows = db.execute(select(column, func.count(CloudResource.id)).where(CloudResource.inventory_state == "active", *scope_conditions).group_by(column).order_by(func.count(CloudResource.id).desc()).limit(20)).all()
        return [{"name": key or "Unknown", "value": int(value)} for key, value in rows]

    @staticmethod
    def list_resources(
        db: Session,
        *,
        page: int,
        page_size: int,
        resource_ids: set[int] | None = None,
        keyword: str | None = None,
        cloud_type: str | None = None,
        resource_type: str | None = None,
        region: str | None = None,
        status: str | None = None,
        operational_only: bool = False,
        inventory_state: str | None = "active",
        account_id: int | None = None,
        drift_status: str | None = None,
        sort_by: str = "sync_time",
        order: str = "desc",
    ) -> Page[CloudCenterResourceItem]:
        # Apply visibility and access scope before both counting and pagination.
        conditions = _resource_view_conditions(resource_ids, operational_only)
        if inventory_state:
            conditions.append(CloudResource.inventory_state == inventory_state)
        if keyword:
            like = f"%{_escape_like(keyword.strip())}%"
            conditions.append(or_(CloudResource.instance_name.ilike(like, escape="\\"), CloudResource.instance_id.ilike(like, escape="\\"), CloudResource.public_ip.ilike(like, escape="\\"), CloudResource.private_ip.ilike(like, escape="\\")))
        if cloud_type:
            conditions.append(func.lower(CloudResource.cloud_type) == cloud_type.lower())
        normalized_type = normalize_resource_type(resource_type)
        if normalized_type:
            conditions.append(func.upper(CloudResource.resource_type) == normalized_type.upper())
            if normalized_type.upper() == ResourceType.IMAGE.value:
                conditions.append(_allowed_image_condition())
        if region:
            conditions.append(CloudResource.region == region)
        if status:
            conditions.append(func.lower(CloudResource.status) == status.lower())
        if account_id:
            conditions.append(CloudResource.account_id == account_id)
        if drift_status:
            conditions.append(CloudResource.id.in_(
                select(CloudResourceDriftFact.resource_id).where(
                    CloudResourceDriftFact.status == drift_status
                )
            ))

        base = select(CloudResource).where(*conditions)
        count_stmt = select(func.count()).select_from(base.subquery())
        sort_column = RESOURCE_SORT_COLUMNS.get(sort_by, CloudResource.sync_time)
        sort_column = sort_column.asc() if order.lower() == "asc" else sort_column.desc()
        # Join only the newest drift fact per resource. The fact table is unique
        # on resource_id, but selecting max(id) keeps the join single-valued even
        # if a legacy deployment left duplicates behind — otherwise the outerjoin
        # fans out and a resource appears multiple times on a page while ``total``
        # (which counts resources) disagrees with the rows returned.
        latest_fact = (
            select(
                CloudResourceDriftFact.resource_id.label("resource_id"),
                func.max(CloudResourceDriftFact.id).label("fact_id"),
            )
            .group_by(CloudResourceDriftFact.resource_id)
            .subquery()
        )
        stmt = (
            select(
                CloudResource,
                CloudAccount.name,
                CloudResourceDriftFact.status,
                CloudResourceDriftFact.observed_at,
            )
            .join(CloudAccount, CloudAccount.id == CloudResource.account_id)
            .outerjoin(latest_fact, latest_fact.c.resource_id == CloudResource.id)
            .outerjoin(CloudResourceDriftFact, CloudResourceDriftFact.id == latest_fact.c.fact_id)
            .where(*conditions)
            .order_by(sort_column, CloudResource.id.desc())
        )
        rows, total = _page(db, stmt, count_stmt, page, page_size)
        dns_inventory = domain_dns_inventory(db, [row[0] for row in rows], resource_ids)
        items: list[CloudCenterResourceItem] = []
        for resource, account_name, resource_drift_status, drift_observed_at in rows:
            item = CloudCenterResourceItem.model_validate(resource)
            item.account_name = account_name
            item.resource_summary = _resource_summary(resource)
            if resource.id in dns_inventory:
                item.resource_summary.update(dns_inventory[resource.id])
            item.drift_status = resource_drift_status
            item.drift_observed_at = drift_observed_at
            items.append(item)
        return Page.create(items, total=total, page=page, page_size=page_size)

    @staticmethod
    def get_resource(db: Session, resource_id: int) -> CloudCenterResourceDetail:
        row = db.execute(
            select(
                CloudResource,
                CloudAccount.name,
                CloudResourceDriftFact.status,
                CloudResourceDriftFact.observed_at,
            )
            .join(CloudAccount, CloudAccount.id == CloudResource.account_id)
            .outerjoin(CloudResourceDriftFact, CloudResourceDriftFact.resource_id == CloudResource.id)
            .where(CloudResource.id == resource_id, resource_display_condition())
        ).first()
        if not row:
            raise AppException("资源不存在", status_code=404)
        resource, account_name, resource_drift_status, drift_observed_at = row
        detail = CloudCenterResourceDetail.model_validate(resource)
        detail.account_name = account_name
        detail.resource_summary = _resource_summary(resource)
        detail.drift_status = resource_drift_status
        detail.drift_observed_at = drift_observed_at
        return detail

    @staticmethod
    def create_lifecycle_task(
        db: Session,
        *,
        resource_id: int,
        action: str,
        user_id: int,
        force: bool = False,
        parameters: dict[str, Any] | None = None,
        source_ip: str | None = None,
    ) -> CloudResourceTask:
        resource = db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("资源不存在", status_code=404)
        task = CloudResourceTask(
            task_no=f"crt-{uuid.uuid4().hex[:20]}",
            action=action,
            resource_id=resource.id,
            account_id=resource.account_id,
            cloud_type=resource.cloud_type,
            resource_type=resource.resource_type,
            region=resource.region,
            payload={
                "force": force,
                "parameters": parameters or {},
                "instance_id": resource.instance_id,
                "source_ip": source_ip,
            },
            status="queued",
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        return task

    @staticmethod
    def batch_lifecycle(
        db: Session,
        *,
        resource_ids: list[int],
        action: str,
        user_id: int,
        force: bool = False,
        parameters: dict[str, Any] | None = None,
        source_ip: str | None = None,
    ) -> list[CloudResourceTask]:
        tasks = []
        for resource_id in resource_ids:
            tasks.append(
                CloudResourceCenterService.create_lifecycle_task(
                    db,
                    resource_id=resource_id,
                    action=action,
                    user_id=user_id,
                    force=force,
                    parameters=parameters,
                    source_ip=source_ip,
                )
            )
        return tasks

    @staticmethod
    def retry_task(db: Session, task_id: int, user_id: int, source_ip: str | None = None) -> CloudResourceTask:
        task = db.get(CloudResourceTask, task_id)
        if not task or task.is_deleted:
            raise AppException("任务不存在", status_code=404)
        if not task.resource_id:
            raise AppException("任务缺少资源引用，无法重试", status_code=400)
        resource = db.get(CloudResource, task.resource_id)
        if not resource:
            raise AppException("任务关联资源不存在", status_code=404)
        # Retrying an in-flight (or already completed) external action can
        # duplicate a provider-side start/stop. Only an explicit retry of a
        # failed task may acquire it, and concurrent retry requests race via
        # the database predicate rather than an ORM identity-map snapshot.
        updated = db.execute(
            update(CloudResourceTask)
            .where(CloudResourceTask.id == task_id, CloudResourceTask.status == "failed")
            .values(
                retry_count=CloudResourceTask.retry_count + 1,
                status="queued",
                error_message=None,
                started_at=None,
                ended_at=None,
                updated_by=user_id,
                payload={**(task.payload or {}), "source_ip": source_ip},
            )
        )
        if updated.rowcount != 1:
            db.rollback()
            raise AppException("仅失败任务可在核对云厂商结果后重试", status_code=409)
        db.commit()
        db.refresh(task)
        return task

    @staticmethod
    def process_queued_tasks(limit: int = 20) -> int:
        """Atomically claim and execute persisted lifecycle tasks."""
        with SessionLocal() as db:
            task_ids = db.execute(
                select(CloudResourceTask.id)
                .where(
                    CloudResourceTask.status == "queued",
                    CloudResourceTask.is_deleted.is_(False),
                )
                .order_by(CloudResourceTask.id.asc())
                .limit(limit)
            ).scalars().all()

        processed = 0
        for task_id in task_ids:
            with SessionLocal() as db:
                claimed = db.execute(
                    update(CloudResourceTask)
                    .where(
                        CloudResourceTask.id == task_id,
                        CloudResourceTask.status == "queued",
                        CloudResourceTask.is_deleted.is_(False),
                    )
                    .values(status="running", started_at=utcnow())
                )
                db.commit()
                if claimed.rowcount != 1:
                    continue
                task = db.get(CloudResourceTask, task_id)
                resource = db.get(CloudResource, task.resource_id) if task and task.resource_id else None
                if task is None:
                    continue
                if resource is None:
                    task.status = "failed"
                    task.error_message = "任务关联资源不存在"
                    task.ended_at = utcnow()
                    db.commit()
                    processed += 1
                    continue
                actor_id = task.updated_by or task.created_by
                actor = db.get(User, actor_id) if actor_id else None
                if (
                    actor is None
                    or not RBACService.check_permission(db, actor.id, "cloud_resource", "lifecycle")
                    or not RBACService.check_resource_access(db, actor, resource.id, "admin")
                ):
                    task.status = "failed"
                    task.error_message = "任务触发身份已失效或资源权限已撤销"
                    task.ended_at = utcnow()
                    db.commit()
                    processed += 1
                    continue
                payload = task.payload or {}
                CloudResourceCenterService._run_task(
                    db,
                    task,
                    resource,
                    user_id=actor_id,
                    source_ip=payload.get("source_ip"),
                )
                db.commit()
                processed += 1
        return processed

    @staticmethod
    def recover_interrupted_tasks(max_age_minutes: int = 60) -> int:
        cutoff = utcnow() - timedelta(minutes=max_age_minutes)
        with SessionLocal() as db:
            result = db.execute(
                update(CloudResourceTask)
                .where(
                    CloudResourceTask.status == "running",
                    CloudResourceTask.started_at < cutoff,
                    CloudResourceTask.is_deleted.is_(False),
                )
                .values(
                    status="failed",
                    error_message="任务执行中断；云厂商操作结果未知，请人工核对后重试",
                    ended_at=utcnow(),
                )
            )
            db.commit()
            return int(result.rowcount or 0)

    @staticmethod
    def _run_task(db: Session, task: CloudResourceTask, resource: CloudResource, *, user_id: int | None, source_ip: str | None = None) -> None:
        start = time.monotonic()
        task.status = "running"
        task.started_at = utcnow()
        db.flush()
        request_params = {"action": task.action, "resource_id": resource.id, "instance_id": resource.instance_id, **(task.payload or {})}
        result_data: dict[str, Any] | None = None
        request_id = None
        error_message = None
        status = "failed"
        try:
            result_data = CloudResourceCenterService._execute_provider_action(db, resource, task.action, task.payload or {})
            status = "success" if result_data.get("success") else "failed"
            request_id = result_data.get("request_id")
            error_message = None if status == "success" else result_data.get("message") or "云厂商操作失败"
        except Exception as exc:  # noqa: BLE001
            error_message = safe_error(None, exc)
            result_data = {"success": False, "message": error_message}
        duration_ms = int((time.monotonic() - start) * 1000)
        task.status = status
        task.result = result_data
        task.error_message = error_message
        task.duration_ms = duration_ms
        task.ended_at = utcnow()
        task.updated_by = user_id
        operation = CloudResourceOperation(
            task_id=task.id,
            resource_id=resource.id,
            account_id=resource.account_id,
            operation=task.action,
            resource_type=resource.resource_type,
            cloud_type=resource.cloud_type,
            region=resource.region,
            request_params=request_params,
            response_data=result_data,
            status=status,
            error_message=error_message,
            request_id=request_id,
            duration_ms=duration_ms,
            operator_id=user_id,
            source_ip=source_ip,
        )
        request_log = CloudRequestLog(
            account_id=resource.account_id,
            resource_id=resource.id,
            provider_type=resource.cloud_type,
            region=resource.region,
            action=task.action,
            request_params=request_params,
            response_data=result_data,
            request_id=request_id,
            status=status,
            error_message=error_message,
            duration_ms=duration_ms,
            operator_id=user_id,
        )
        db.add(operation)
        db.add(request_log)

    @staticmethod
    def _execute_provider_action(db: Session, resource: CloudResource, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        if resource.resource_type != ResourceType.ECS.value and action in {"start", "stop", "restart"}:
            return {"supported": False, "success": False, "message": f"{ACTION_LABELS.get(action, action)}目前仅支持 ECS/CVM 资源"}
        if not resource.region:
            return {"supported": False, "success": False, "message": "资源缺少 Region，无法调用云厂商 API"}
        account = db.get(CloudAccount, resource.account_id)
        if not account:
            return {"supported": False, "success": False, "message": "资源关联云账号不存在"}
        provider = provider_from_account(account, regions=[resource.region])
        force = bool(payload.get("force"))
        try:
            if action == "start":
                result = provider.start_instance(region=resource.region, instance_id=resource.instance_id)
            elif action == "stop":
                result = provider.stop_instance(region=resource.region, instance_id=resource.instance_id, force=force)
            elif action == "restart":
                result = provider.restart_instance(region=resource.region, instance_id=resource.instance_id, force=force)
            else:
                return {"supported": False, "success": False, "message": f"{ACTION_LABELS.get(action, action)}暂未接入该云厂商真实 OpenAPI，已拒绝执行"}
        except Exception as exc:  # The caller persists the diagnostic on the task.
            raise AppException(safe_error(provider, exc), status_code=502) from None
        return {
            "supported": result.supported,
            "success": result.success,
            "message": safe_message(provider, result.message) if result.message else result.message,
            "request_id": result.request_id,
            "data": redact_secret_fields(result.data),
        }

    @staticmethod
    def list_tasks(
        db: Session,
        *,
        page: int,
        page_size: int,
        resource_ids: set[int] | None = None,
        status: str | None = None,
        action: str | None = None,
    ) -> Page[CloudResourceTask]:
        conditions = [CloudResourceTask.is_deleted.is_(False)]
        if resource_ids is not None:
            conditions.append(CloudResourceTask.resource_id.in_(resource_ids))
        if status:
            conditions.append(CloudResourceTask.status == status)
        if action:
            conditions.append(CloudResourceTask.action == action)
        stmt = select(CloudResourceTask).where(*conditions).order_by(CloudResourceTask.created_at.desc())
        count_stmt = select(func.count(CloudResourceTask.id)).where(*conditions)
        return _scalar_page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def list_operations(
        db: Session,
        *,
        page: int,
        page_size: int,
        resource_ids: set[int] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        operation: str | None = None,
        observed_at: datetime | None = None,
    ) -> Page[CloudResourceOperation]:
        conditions = []
        if observed_at is not None:
            conditions.append(CloudResourceOperation.created_at.between(*preceding_day(observed_at)))
        if resource_ids is not None:
            conditions.append(CloudResourceOperation.resource_id.in_(resource_ids))
        if status:
            conditions.append(CloudResourceOperation.status == status)
        if operation:
            conditions.append(CloudResourceOperation.operation == operation)
        if keyword:
            like = f"%{_escape_like(keyword)}%"
            conditions.append(or_(CloudResourceOperation.operation.ilike(like, escape="\\"), CloudResourceOperation.error_message.ilike(like, escape="\\"), CloudResourceOperation.request_id.ilike(like, escape="\\")))
        stmt = select(CloudResourceOperation).where(*conditions).order_by(CloudResourceOperation.created_at.desc(), CloudResourceOperation.id.desc())
        count_stmt = select(func.count(CloudResourceOperation.id)).where(*conditions)
        return _scalar_page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def list_providers(db: Session) -> list[dict[str, Any]]:
        configured = {row.provider_type: row for row in db.execute(select(CloudProviderRegistry).where(CloudProviderRegistry.is_deleted.is_(False))).scalars().all()}
        # Fetch all three counters in one query each instead of issuing three
        # COUNT statements per provider (8 providers previously meant 25
        # round-trips for this endpoint).
        account_counts = {
            provider: int(count)
            for provider, count in db.execute(
                select(CloudAccount.cloud_type, func.count(CloudAccount.id)).group_by(CloudAccount.cloud_type)
            ).all()
        }
        resource_counts = {
            provider: int(count)
            for provider, count in db.execute(
                select(CloudResource.cloud_type, func.count(CloudResource.id))
                .where(CloudResource.inventory_state == "active", resource_display_condition())
                .group_by(CloudResource.cloud_type)
            ).all()
        }
        region_counts = {
            provider: int(count)
            for provider, count in db.execute(
                select(CloudRegion.provider_type, func.count(CloudRegion.id))
                .where(CloudRegion.enabled.is_(True), CloudRegion.is_deleted.is_(False))
                .group_by(CloudRegion.provider_type)
            ).all()
        }
        rows: list[dict[str, Any]] = []
        for cloud_type in supported_clouds():
            registry = configured.get(cloud_type)
            rows.append({
                "id": registry.id if registry else None,
                "name": registry.name if registry else cloud_type,
                "provider_type": cloud_type,
                "enabled": registry.enabled if registry else True,
                "status": registry.status if registry else "available",
                "health_message": registry.health_message if registry else None,
                "account_count": account_counts.get(cloud_type, 0),
                "resource_count": resource_counts.get(cloud_type, 0),
                "region_count": region_counts.get(cloud_type, 0),
                "last_checked_at": registry.last_checked_at if registry else None,
                "supported": True,
            })
        return rows

    @staticmethod
    def list_regions(db: Session, *, provider_type: str | None = None) -> list[dict[str, Any]]:
        stmt = select(CloudRegion).where(CloudRegion.is_deleted.is_(False))
        if provider_type:
            stmt = stmt.where(CloudRegion.provider_type == provider_type)
        rows = db.execute(stmt.order_by(CloudRegion.provider_type, CloudRegion.region_id)).scalars().all()
        return [{
            "provider_type": row.provider_type,
            "region_id": row.region_id,
            "region_name": row.region_name,
            "enabled": row.enabled,
            "updated_at": row.updated_at,
        } for row in rows]

    @staticmethod
    def provider_health_check(db: Session, *, account_id: int | None = None, provider_type: str | None = None, user_id: int | None = None) -> dict[str, Any]:
        if account_id:
            accounts = [db.get(CloudAccount, account_id)]
            accounts = [row for row in accounts if row is not None]
        else:
            stmt = select(CloudAccount)
            if provider_type:
                stmt = stmt.where(CloudAccount.cloud_type == provider_type)
            accounts = db.execute(stmt).scalars().all()
        if not accounts:
            raise AppException("没有匹配到云账号", status_code=404)
        provider_types = {account.cloud_type for account in accounts}
        registries = {
            registry.provider_type: registry
            for registry in db.execute(
                select(CloudProviderRegistry).where(
                    CloudProviderRegistry.provider_type.in_(provider_types),
                    CloudProviderRegistry.name == CloudProviderRegistry.provider_type,
                    CloudProviderRegistry.is_deleted.is_(False),
                )
            ).scalars().all()
        }
        results = []
        for account in accounts:
            started = time.monotonic()
            try:
                provider = provider_from_account(account)
                regions = provider.regions
                record_provider_regions(db, account.cloud_type, regions)
                result = provider.test_connection()
                status = "active" if result.success else "invalid"
                message = f"{safe_message(provider, result.message)}，已发现 {len(regions)} 个资源区"
                latency_ms = result.latency_ms
            except Exception as exc:  # noqa: BLE001
                status = "invalid"
                logger.warning("Provider health check failed (%s)", type(exc).__name__)
                message = "云厂商连接检查失败"
                latency_ms = int((time.monotonic() - started) * 1000)
            account.status = status
            registry = registries.get(account.cloud_type)
            if not registry:
                registry = CloudProviderRegistry(name=account.cloud_type, provider_type=account.cloud_type, created_by=user_id, updated_by=user_id)
                db.add(registry)
                registries[account.cloud_type] = registry
            registry.status = status
            registry.health_message = message
            registry.last_checked_at = utcnow()
            registry.updated_by = user_id
            results.append({"account_id": account.id, "name": account.name, "provider_type": account.cloud_type, "status": status, "message": message, "latency_ms": latency_ms})
        db.commit()
        return {"items": results}

    @staticmethod
    def sync_costs(db: Session, *, user_id: int | None = None) -> dict[str, Any]:
        cycle = utcnow().strftime("%Y-%m")
        if db.get_bind().dialect.name == "postgresql":
            db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"product-cost-sync:{cycle}"))))
        accounts = db.execute(select(CloudAccount)).scalars().all()
        account_ids = [account.id for account in accounts]
        existing_costs = defaultdict(dict)
        for row in db.scalars(select(CloudResourceCost).where(
            CloudResourceCost.account_id.in_(account_ids), CloudResourceCost.billing_cycle == cycle,
        )):
            existing_costs[row.account_id][row.product_name] = row
        results = []
        for account in accounts:
            provider = None
            try:
                provider = provider_from_account(account)
                cost = provider.get_monthly_cost()
            except Exception as exc:  # noqa: BLE001
                results.append({"account_id": account.id, "supported": False, "message": safe_error(provider, exc)})
                continue
            if not cost.supported:
                results.append({"account_id": account.id, "supported": False, "message": safe_message(provider, cost.message) if cost.message else cost.message})
                continue
            amounts = defaultdict(Decimal)
            for item in cost.items:
                amounts[item.name] += _decimal_amount(item.amount)
            if not amounts:
                amounts["Total"] = _decimal_amount(cost.total)
            prior = existing_costs[account.id]
            for name, amount in amounts.items():
                row = prior.pop(name, None)
                if not row:
                    row = CloudResourceCost(account_id=account.id, cloud_type=account.cloud_type, billing_cycle=cycle, product_name=name, created_by=user_id, updated_by=user_id)
                    db.add(row)
                row.is_deleted = False
                row.amount = amount
                row.currency = cost.currency
                row.updated_by = user_id
                row.raw_data = {"source": "provider_billing"}
            for row in prior.values():
                if not row.is_deleted and (row.raw_data or {}).get("source") == "provider_billing":
                    row.is_deleted = True
                    row.updated_by = user_id
            results.append({"account_id": account.id, "supported": True, "total": cost.total, "currency": cost.currency})
        db.commit()
        return {"billing_cycle": cycle, "items": results}

    @staticmethod
    def list_costs(db: Session, *, page: int, page_size: int, billing_cycle: str | None = None, account_id: int | None = None) -> Page[CloudCostLineItem]:
        conditions = []
        if billing_cycle:
            conditions.append(CloudCostLineItem.billing_cycle == billing_cycle)
        if account_id:
            conditions.append(CloudCostLineItem.account_id == account_id)
        stmt = select(CloudCostLineItem).where(*conditions).order_by(CloudCostLineItem.billing_cycle.desc(), CloudCostLineItem.amount.desc(), CloudCostLineItem.id.desc())
        count_stmt = select(func.count(CloudCostLineItem.id)).where(*conditions)
        return _scalar_page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def tags(db: Session, *, resource_ids: set[int] | None = None) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        scope_conditions = _resource_view_conditions(resource_ids, False)
        rows = db.execute(select(CloudResource.tags).where(CloudResource.inventory_state == "active", CloudResource.tags.isnot(None), *scope_conditions).limit(100000)).scalars().all()
        for tags in rows:
            if not isinstance(tags, dict):
                continue
            for key in tags:
                counts[str(key)] = counts.get(str(key), 0) + 1
        return [{"key": key, "value": None, "count": count} for key, count in sorted(counts.items())]

    @staticmethod
    def history(
        db: Session,
        *,
        page: int,
        page_size: int,
        resource_ids: set[int] | None = None,
        resource_id: int | None = None,
        event_type: str | None = None,
    ):
        conditions = []
        if resource_ids is not None:
            conditions.append(CloudResourceHistory.resource_id.in_(resource_ids))
        if resource_id:
            conditions.append(CloudResourceHistory.resource_id == resource_id)
        if event_type:
            conditions.append(CloudResourceHistory.event_type == event_type)
        stmt = select(CloudResourceHistory).where(*conditions).order_by(CloudResourceHistory.created_at.desc(), CloudResourceHistory.id.desc())
        count_stmt = select(func.count(CloudResourceHistory.id)).where(*conditions)
        return _scalar_page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def drift_check(
        db: Session,
        *,
        page: int,
        page_size: int,
        resource_ids: set[int] | None = None,
        resource_id: int | None = None,
        cloud_type: str | None = None,
        resource_type: str | None = None,
    ) -> ReconcileResultOut:
        conditions = [resource_display_condition()]
        if resource_ids is not None:
            conditions.append(CloudResource.id.in_(resource_ids))
        if resource_id:
            conditions.append(CloudResource.id == resource_id)
        if cloud_type:
            conditions.append(CloudResource.cloud_type == cloud_type)
        normalized_type = normalize_resource_type(resource_type)
        if normalized_type:
            conditions.append(CloudResource.resource_type == normalized_type)
        rows = db.execute(
            select(CloudResource)
            .where(*conditions)
            .order_by(CloudResource.sync_time.desc(), CloudResource.id.desc())
            .limit(5000)
        ).scalars().all()
        items: list[DriftCheckOut] = []
        scan_id = f"drift-{uuid.uuid4().hex[:20]}"
        observed_at = utcnow()
        resource_ids = [resource.id for resource in rows]
        existing_facts_by_resource = {
            fact.resource_id: fact
            for fact in db.execute(
                select(CloudResourceDriftFact).where(
                    CloudResourceDriftFact.resource_id.in_(resource_ids)
                )
            ).scalars().all()
        } if resource_ids else {}

        def record(
            resource: CloudResource,
            live: NormalizedResource | None,
            error: str | None = None,
        ) -> None:
            item = _drift_item(resource, live, error)
            _persist_drift_fact(
                db,
                resource=resource,
                live=live,
                item=item,
                source="provider_live_scan",
                scan_id=scan_id,
                observed_at=observed_at,
                existing_fact=existing_facts_by_resource.get(resource.id),
                fact_preloaded=True,
            )
            items.append(item)

        grouped: dict[tuple[int, str, str | None], list[CloudResource]] = defaultdict(list)
        for resource in rows:
            grouped[(resource.account_id, resource.resource_type, resource.region)].append(resource)

        account_ids = {account_id for account_id, _, _ in grouped}
        accounts_by_id = {
            account.id: account
            for account in db.execute(
                select(CloudAccount).where(CloudAccount.id.in_(account_ids))
            ).scalars().all()
        } if account_ids else {}

        for (account_id, type_value, region), resources in grouped.items():
            account = accounts_by_id.get(account_id)
            if account is None:
                for resource in resources:
                    record(resource, None, "关联云账号不存在")
                continue
            provider = None
            try:
                rtype = ResourceType(type_value)
                provider = provider_from_account(account, regions=[region] if region else None)
                collector = provider.collectors().get(rtype)
                if collector is None:
                    raise RuntimeError(f"云厂商未提供 {type_value} 采集器")
                provider._region_scan_failures = []
                live_rows = collector() or []
                if provider._region_scan_failures:
                    failures = "; ".join(
                        f"{failed_region}: {message}"
                        for failed_region, message in provider._region_scan_failures[:8]
                    )
                    raise RuntimeError(f"地域采集失败: {failures}")
                live_by_id = {item.instance_id: item for item in live_rows}
            except Exception as exc:  # noqa: BLE001 - surface provider errors per item
                message = f"{type(exc).__name__}: {safe_error(provider, exc)}"
                for resource in resources:
                    record(resource, None, message)
                continue
            for resource in resources:
                record(resource, live_by_id.get(resource.instance_id))

        drifted = sum(item.status == "drifted" for item in items)
        matched = sum(item.status == "matched" for item in items)
        unavailable = sum(item.status == "unavailable" for item in items)
        db.commit()

        page_items = items[(page - 1) * page_size : (page - 1) * page_size + page_size]
        return ReconcileResultOut(
            scanned=len(rows),
            drifted=drifted,
            matched=matched,
            unavailable=unavailable,
            observed_at=observed_at,
            scan_id=scan_id,
            items=page_items,
        )

    @staticmethod
    def reconcile_resource(db: Session, resource_id: int, user_id: int) -> DriftCheckOut:
        resource = db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("资源不存在", status_code=404)
        account = db.get(CloudAccount, resource.account_id)
        if account is None:
            raise AppException("资源关联云账号不存在", status_code=404)
        provider = None
        try:
            rtype = ResourceType(resource.resource_type)
            provider = provider_from_account(
                account, regions=[resource.region] if resource.region else None
            )
            collector = provider.collectors().get(rtype)
            if collector is None:
                raise RuntimeError(f"云厂商未提供 {resource.resource_type} 采集器")
            provider._region_scan_failures = []
            live_rows = collector() or []
            if provider._region_scan_failures:
                failures = "; ".join(
                    f"{region}: {message}"
                    for region, message in provider._region_scan_failures[:8]
                )
                raise RuntimeError(f"地域采集失败: {failures}")
        except Exception as exc:  # noqa: BLE001 - convert SDK errors to API error
            raise AppException(
                f"云资源实时对账失败: {type(exc).__name__}: {safe_error(provider, exc)}",
                status_code=502,
                code="cloud_provider_error",
            ) from exc

        live = next((item for item in live_rows if item.instance_id == resource.instance_id), None)
        item = _drift_item(resource, live)
        before = _resource_history_state(resource)
        now = utcnow()
        scan_id = f"reconcile-{uuid.uuid4().hex[:20]}"
        _persist_drift_fact(
            db,
            resource=resource,
            live=live,
            item=item,
            source="manual_reconcile_pre_apply",
            scan_id=scan_id,
            observed_at=now,
        )
        if live is None:
            resource.inventory_state = "missing"
            resource.missing_since = resource.missing_since or now
            resource.status = ResourceStatus.MISSING.value
        else:
            resource.instance_name = live.instance_name
            resource.region = live.region
            resource.zone = live.zone
            resource.status = live.status
            resource.public_ip = live.public_ip
            resource.private_ip = live.private_ip
            resource.tags = live.tags
            resource.raw_data = redact_secret_fields(live.raw_data)
            resource.created_time = live.created_time
            resource.inventory_state = "active"
            resource.missing_since = None
        resource.sync_time = now
        post_item = _drift_item(resource, live)
        _persist_drift_fact(
            db,
            resource=resource,
            live=live,
            item=post_item,
            source="manual_reconcile_post_apply",
            scan_id=scan_id,
            observed_at=now,
        )
        db.add(
            CloudResourceHistory(
                resource_id=resource.id,
                event_type="reconcile",
                before_data=before,
                after_data=_resource_history_state(resource),
                operator_id=user_id,
                created_by=user_id,
                updated_by=user_id,
            )
        )
        db.commit()
        return item

    @staticmethod
    def topology(db: Session, *, resource_ids: set[int] | None = None) -> dict[str, Any]:
        binding_conditions = [
            ApplicationResourceBinding.environment_id.is_not(None),
            ApplicationResourceBinding.valid_to.is_(None),
        ]
        resource_conditions = [CloudResource.inventory_state == "active", resource_display_condition()]
        if resource_ids is not None:
            binding_conditions.append(ApplicationResourceBinding.cloud_resource_id.in_(resource_ids))
            resource_conditions.append(CloudResource.id.in_(resource_ids))
        binding_conditions.append(ApplicationResourceBinding.cloud_resource_id.in_(
            select(CloudResource.id).where(*resource_conditions)
        ))
        bindings = db.execute(select(
            ApplicationResourceBinding.environment_id,
            ApplicationResourceBinding.cloud_resource_id,
            ApplicationResourceBinding.relation_role,
        ).where(*binding_conditions).limit(5000)).all()
        environment_ids = {environment_id for environment_id, _, _ in bindings if environment_id}
        environments = db.execute(
            select(Environment.id, Environment.name, Environment.application_id, Environment.env_type)
            .where(Environment.id.in_(environment_ids))
            .order_by(Environment.id.asc())
            .limit(5000)
        ).all() if environment_ids else []
        application_ids = {application_id for _, _, application_id, _ in environments if application_id}
        apps = db.execute(
            select(Application.id, Application.name)
            .where(Application.id.in_(application_ids))
            .order_by(Application.id.asc())
            .limit(1000)
        ).all() if application_ids else []
        resources = db.execute(
            select(
                CloudResource.id,
                CloudResource.instance_name,
                CloudResource.instance_id,
                CloudResource.resource_type,
                CloudResource.cloud_type,
                CloudResource.region,
                CloudResource.status,
            ).where(*resource_conditions).order_by(CloudResource.id.asc()).limit(5000)
        ).all()

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        for app_id, name in apps:
            nodes.append({"id": f"app:{app_id}", "type": "application", "label": name, "group": "application"})
        for env_id, name, app_id, env_type in environments:
            nodes.append({"id": f"env:{env_id}", "type": "environment", "label": name, "group": "environment", "env_type": env_type})
            if app_id:
                edges.append({"id": f"edge:app:{app_id}:env:{env_id}", "source": f"app:{app_id}", "target": f"env:{env_id}", "type": "contains"})
        visible_resource_ids = {resource_id for resource_id, *_ in resources}
        for env_id, resource_id, relation_type in bindings:
            if env_id and resource_id and resource_id in visible_resource_ids:
                edges.append(
                    {
                        "id": f"edge:env:{env_id}:res:{resource_id}",
                        "source": f"env:{env_id}",
                        "target": f"res:{resource_id}",
                        "type": relation_type or "cloud_resource",
                    }
                )
        for resource_id, instance_name, instance_id, resource_type, cloud_type, region, status in resources:
            nodes.append(
                {
                    "id": f"res:{resource_id}",
                    "type": "resource",
                    "label": instance_name or instance_id,
                    "group": "resource",
                    "resource_type": resource_type,
                    "cloud_type": cloud_type,
                    "region": region,
                    "status": status,
                }
            )
        return {
            "nodes": nodes,
            "edges": edges,
            "summary": {"nodes": len(nodes), "edges": len(edges)},
        }

    @staticmethod
    def cost_summary(db: Session, billing_cycle: str | None = None) -> dict[str, Any]:
        # A legacy one-currency summary adapts canonical CNY facts for one cycle.
        billing_cycle = billing_cycle or datetime.now(timezone.utc).strftime("%Y-%m")
        conditions = [CloudCostLineItem.billing_cycle == billing_cycle, CloudCostLineItem.currency == "CNY"]
        rows = db.execute(
            select(
                CloudCostLineItem.account_id,
                CloudCostLineItem.cloud_type,
                CloudCostLineItem.product_name,
                func.sum(CloudCostLineItem.amount).label("amount"),
                CloudCostLineItem.currency,
                CloudCostLineItem.billing_cycle,
            )
            .where(*conditions)
            .group_by(CloudCostLineItem.account_id, CloudCostLineItem.cloud_type, CloudCostLineItem.product_name, CloudCostLineItem.currency, CloudCostLineItem.billing_cycle)
        ).all()
        if not rows:
            return {"billing_cycle": billing_cycle, "total_amount": 0.0, "currency": "CNY", "by_cloud": [], "by_product": [], "by_account": []}
        currency = rows[0][4] or "CNY"
        total_amount = sum((_decimal_amount(row[3]) for row in rows), Decimal("0"))
        by_cloud: dict[str, Decimal] = {}
        by_product: dict[str, Decimal] = {}
        by_account: dict[str, Decimal] = {}
        for account_id, cloud_type, product_name, amount, row_currency, cycle in rows:
            exact_amount = _decimal_amount(amount)
            by_cloud[cloud_type or "unknown"] = by_cloud.get(cloud_type or "unknown", Decimal("0")) + exact_amount
            by_product[product_name or "unknown"] = by_product.get(product_name or "unknown", Decimal("0")) + exact_amount
            by_account[str(account_id)] = by_account.get(str(account_id), Decimal("0")) + exact_amount
            if not billing_cycle:
                billing_cycle = cycle
            if row_currency:
                currency = row_currency
        return {
            "billing_cycle": billing_cycle,
            "total_amount": _money_value(total_amount),
            "currency": currency,
            "by_cloud": [{"name": key, "value": _money_value(value)} for key, value in sorted(by_cloud.items(), key=lambda item: item[1], reverse=True)],
            "by_product": [{"name": key, "value": _money_value(value)} for key, value in sorted(by_product.items(), key=lambda item: item[1], reverse=True)[:20]],
            "by_account": [{"name": key, "value": _money_value(value)} for key, value in sorted(by_account.items(), key=lambda item: item[1], reverse=True)[:20]],
        }

    @staticmethod
    def operations_feed(
        db: Session,
        *,
        page: int,
        page_size: int,
        resource_ids: set[int] | None = None,
        keyword: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        resource_id: int | None = None,
        include_command_audit: bool = False,
    ) -> Page[dict[str, Any]]:
        from app.models.application_audit import ApplicationAuditLog
        from app.models.automation import AutomationExecution
        from app.models.log_center import LogArchive
        from app.models.monitoring import MonitorAnnotation, MonitorAlert
        from app.models.operation_log import OperationLog
        from app.models.operations import OpsCommandAuditUnified
        from app.models.release_process import ReleaseProcess
        from app.models.release_history import ReleaseHistory

        events: list[dict[str, Any]] = []

        def normalize_severity(value: str | None) -> str:
            level = (value or "info").lower()
            if level in {"critical", "fatal", "high"}:
                return "critical"
            if level in {"warning", "warn", "medium"}:
                return "warning"
            return "info"

        def push(item: dict[str, Any]) -> None:
            # A scoped caller may only receive events anchored to a resource in
            # that scope.  Application/global events lack a resource identity,
            # so fail closed instead of treating them as globally visible.
            if resource_ids is not None and item.get("resource_id") not in resource_ids:
                return
            if source and item.get("source") != source:
                return
            if severity and item.get("severity") != severity:
                return
            if resource_id and item.get("resource_id") != resource_id:
                return
            if keyword:
                needle = keyword.strip().lower()
                haystack = " ".join(str(item.get(field) or "") for field in ("title", "summary", "source", "event_type", "status", "payload")).lower()
                if needle not in haystack:
                    return
            events.append(item)

        for row in db.execute(select(CloudResourceHistory).order_by(CloudResourceHistory.created_at.desc()).limit(1000)).scalars().all():
            history_data = redact_secret_fields(row.after_data or row.before_data)
            push(
                {
                    "id": f"reschg-{row.id}",
                    "event_type": row.event_type,
                    "severity": "info",
                    "status": None,
                    "title": f"资源变更 #{row.id}",
                    "summary": _short_text(history_data),
                    "source": "resource_change",
                    "actor_id": row.operator_id,
                    "resource_id": row.resource_id,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.created_at,
                    "payload": history_data,
                }
            )
        for row in db.execute(select(MonitorAlert).order_by(MonitorAlert.created_at.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"alert-{row.id}",
                    "event_type": f"monitor.alert.{row.status}",
                    "severity": normalize_severity(row.severity),
                    "status": row.status,
                    "title": row.name,
                    "summary": row.summary or row.description,
                    "source": "monitoring",
                    "actor_id": row.acknowledged_by,
                    "resource_id": row.resource_id,
                    "application_id": row.application_id,
                    "environment_id": None,
                    "created_at": row.starts_at or row.created_at,
                    "payload": row.labels or row.annotations,
                }
            )
        for row in db.execute(select(ReleaseProcess).order_by(ReleaseProcess.created_at.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"release-{row.id}",
                    "event_type": f"release.{row.status}",
                    "severity": "critical" if row.status in {"failed", "cancelled"} else "info",
                    "status": row.status,
                    "title": f"发布 {row.version or row.build_number or row.id}",
                    "summary": row.release_notes,
                    "source": "cicd",
                    "actor_id": row.created_by,
                    "resource_id": None,
                    "application_id": row.application_id,
                    "environment_id": row.environment_id,
                    "created_at": row.completed_at or row.created_at,
                    "payload": {"release_type": row.release_type, "approval_status": row.approval_status, "rollback_status": row.rollback_status},
                }
            )
        for row in db.execute(select(AutomationExecution).order_by(AutomationExecution.created_at.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"auto-{row.id}",
                    "event_type": f"automation.execution.{row.status}",
                    "severity": "critical" if row.status == "failed" and row.approval_status == "pending" else ("warning" if row.status == "failed" else "info"),
                    "status": row.status,
                    "title": f"自动化执行 {row.execution_id}",
                    "summary": row.error_message,
                    "source": "automation",
                    "actor_id": row.triggered_by,
                    "resource_id": None,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.created_at,
                    "payload": row.resolved_targets or row.parameters,
                }
            )
        for row in db.execute(select(LogArchive).order_by(LogArchive.created_at.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"log-archive-{row.id}",
                    "event_type": f"log.archive.{row.status}",
                    "severity": "info" if row.status == "success" else "warning",
                    "status": row.status,
                    "title": row.name,
                    "summary": row.error_message,
                    "source": "log_center",
                    "actor_id": row.created_by,
                    "resource_id": None,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.created_at,
                    "payload": row.scope,
                }
            )
        for row in db.execute(select(OperationLog).order_by(OperationLog.created_at.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"oplog-{row.id}",
                    "event_type": f"operation.{row.operation}",
                    "severity": "warning" if (row.status_code or 500) >= 400 else "info",
                    "status": "failed" if (row.status_code or 500) >= 400 else "success",
                    "title": row.operation or "system operation",
                    "summary": f"{row.method} {row.request_path} -> {row.status_code}",
                    "source": "operation_log",
                    "actor_id": None,
                    "resource_id": None,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.created_at,
                    "payload": {"username": row.username, "method": row.method, "request_path": row.request_path, "status_code": row.status_code},
                }
            )
        for row in db.execute(select(ApplicationAuditLog).order_by(ApplicationAuditLog.created_at.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"appaudit-{row.id}",
                    "event_type": f"application.audit.{row.action}",
                    "severity": "info",
                    "status": row.action,
                    "title": row.summary or row.action,
                    "summary": row.summary,
                    "source": "application_audit",
                    "actor_id": row.operator_id,
                    "resource_id": None,
                    "application_id": row.application_id,
                    "environment_id": row.environment_id,
                    "created_at": row.created_at,
                    "payload": row.detail,
                }
            )
        command_audits = []
        if include_command_audit:
            stmt = select(OpsCommandAuditUnified).order_by(OpsCommandAuditUnified.created_at.desc()).limit(1000)
            if resource_ids is not None:
                stmt = stmt.where(OpsCommandAuditUnified.resource_id.in_(resource_ids))
            command_audits = db.scalars(stmt).all()
        for row in command_audits:
            push(
                {
                    "id": f"opsunified-{row.id}",
                    "event_type": "ops.command",
                    "severity": normalize_severity(row.risk_level),
                    "status": "success" if (row.exit_code or 0) == 0 else "failed",
                    "title": "命令执行",
                    "summary": None,
                    "source": "ops_unified",
                    "actor_id": row.user_id,
                    "resource_id": row.resource_id,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.created_at,
                    "payload": {"session_id": row.session_id, "exit_code": row.exit_code, "client_ip": row.client_ip},
                }
            )
        for row in db.execute(select(ReleaseHistory).order_by(ReleaseHistory.created_at.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"releasehist-{row.id}",
                    "event_type": f"release.history.{row.action}",
                    "severity": "info",
                    "status": row.status,
                    "title": row.action,
                    "summary": row.message,
                    "source": "release_history",
                    "actor_id": row.actor_id,
                    "resource_id": None,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.created_at,
                    "payload": row.details,
                }
            )
        for row in db.execute(select(MonitorAnnotation).order_by(MonitorAnnotation.event_time.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"annotation-{row.id}",
                    "event_type": row.event_type,
                    "severity": "warning" if row.event_type.startswith("alert") else "info",
                    "status": row.event_type,
                    "title": row.title,
                    "summary": row.description,
                    "source": "monitor_annotation",
                    "actor_id": row.created_by,
                    "resource_id": None,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.event_time,
                    "payload": row.payload,
                }
            )

        events.sort(key=lambda item: item.get("created_at") or utcnow(), reverse=True)
        total = len(events)
        page_items = events[(page - 1) * page_size : (page - 1) * page_size + page_size]
        return Page.create(page_items, total=total, page=page, page_size=page_size)
