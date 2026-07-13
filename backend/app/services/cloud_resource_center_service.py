"""Cloud Resource Center service layer."""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.application import Application
from app.models.application_resource import ApplicationResource
from app.models.environment import Environment
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import (
    CloudProviderRegistry,
    CloudRequestLog,
    CloudResourceCost,
    CloudResourceHistory,
    CloudResourceImage,
    CloudResourceOperation,
    CloudResourceSnapshot,
    CloudResourceTask,
)
from app.models.enums import ResourceStatus, ResourceType
from app.schemas.common import Page
from app.schemas.cloud_resource_center import CloudCenterResourceDetail, CloudCenterResourceItem, DriftCheckOut, ReconcileResultOut
from app.services.providers import provider_from_account, supported_clouds


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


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


class CloudResourceCenterService:
    @staticmethod
    def overview(db: Session) -> dict[str, Any]:
        total = int(db.scalar(select(func.count(CloudResource.id))) or 0)
        active_accounts = int(db.scalar(select(func.count(CloudAccount.id)).where(CloudAccount.status == "active")) or 0)
        running = int(db.scalar(select(func.count(CloudResource.id)).where(func.lower(CloudResource.status) == ResourceStatus.RUNNING.value.lower())) or 0)
        stopped = int(db.scalar(select(func.count(CloudResource.id)).where(func.lower(CloudResource.status) == ResourceStatus.STOPPED.value.lower())) or 0)
        healthy = {ResourceStatus.RUNNING.value.lower(), ResourceStatus.AVAILABLE.value.lower(), ResourceStatus.STOPPED.value.lower()}
        abnormal = int(db.scalar(select(func.count(CloudResource.id)).where(or_(CloudResource.status.is_(None), ~func.lower(CloudResource.status).in_(healthy)))) or 0)
        untagged = int(db.scalar(select(func.count(CloudResource.id)).where(or_(CloudResource.tags.is_(None), CloudResource.tags == {}))) or 0)
        snapshots = int(db.scalar(select(func.count(CloudResource.id)).where(CloudResource.resource_type == ResourceType.SNAPSHOT.value)) or 0)
        snapshots += int(db.scalar(select(func.count(CloudResourceSnapshot.id)).where(CloudResourceSnapshot.is_deleted.is_(False))) or 0)
        images = int(db.scalar(select(func.count(CloudResource.id)).where(CloudResource.resource_type == ResourceType.IMAGE.value)) or 0)
        images += int(db.scalar(select(func.count(CloudResourceImage.id)).where(CloudResourceImage.is_deleted.is_(False))) or 0)
        monthly_cost = float(db.scalar(select(func.coalesce(func.sum(CloudResourceCost.amount), 0)).where(CloudResourceCost.is_deleted.is_(False))) or 0)
        return {
            "total_resources": total,
            "active_accounts": active_accounts,
            "running_resources": running,
            "stopped_resources": stopped,
            "abnormal_resources": abnormal,
            "untagged_resources": untagged,
            "expired_soon_resources": 0,
            "snapshots": snapshots,
            "images": images,
            "monthly_cost": monthly_cost,
            "by_cloud": CloudResourceCenterService._group(db, CloudResource.cloud_type),
            "by_type": CloudResourceCenterService._group(db, CloudResource.resource_type),
            "by_region": CloudResourceCenterService._group(db, CloudResource.region),
            "by_status": CloudResourceCenterService._group(db, CloudResource.status),
        }

    @staticmethod
    def _group(db: Session, column) -> list[dict[str, Any]]:
        rows = db.execute(select(column, func.count(CloudResource.id)).group_by(column).order_by(func.count(CloudResource.id).desc()).limit(20)).all()
        return [{"name": key or "Unknown", "value": int(value)} for key, value in rows]

    @staticmethod
    def list_resources(
        db: Session,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        cloud_type: str | None = None,
        resource_type: str | None = None,
        region: str | None = None,
        status: str | None = None,
        account_id: int | None = None,
    ) -> Page[CloudCenterResourceItem]:
        conditions = []
        if keyword:
            like = f"%{keyword.strip()}%"
            conditions.append(or_(CloudResource.instance_name.ilike(like), CloudResource.instance_id.ilike(like), CloudResource.public_ip.ilike(like), CloudResource.private_ip.ilike(like)))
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
            conditions.append(CloudResource.status == status)
        if account_id:
            conditions.append(CloudResource.account_id == account_id)

        base = select(CloudResource).where(*conditions)
        count_stmt = select(func.count()).select_from(base.subquery())
        stmt = (
            select(CloudResource, CloudAccount.name)
            .join(CloudAccount, CloudAccount.id == CloudResource.account_id)
            .where(*conditions)
            .order_by(CloudResource.sync_time.desc(), CloudResource.id.desc())
        )
        rows, total = _page(db, stmt, count_stmt, page, page_size)
        items: list[CloudCenterResourceItem] = []
        for resource, account_name in rows:
            item = CloudCenterResourceItem.model_validate(resource)
            item.account_name = account_name
            item.resource_summary = _resource_summary(resource)
            items.append(item)
        return Page.create(items, total=total, page=page, page_size=page_size)

    @staticmethod
    def get_resource(db: Session, resource_id: int) -> CloudCenterResourceDetail:
        row = db.execute(
            select(CloudResource, CloudAccount.name)
            .join(CloudAccount, CloudAccount.id == CloudResource.account_id)
            .where(CloudResource.id == resource_id)
        ).first()
        if not row:
            raise AppException("资源不存在", status_code=404)
        resource, account_name = row
        detail = CloudCenterResourceDetail.model_validate(resource)
        detail.account_name = account_name
        detail.resource_summary = _resource_summary(resource)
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
            payload={"force": force, "parameters": parameters or {}, "instance_id": resource.instance_id},
            status="queued",
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(task)
        db.flush()
        CloudResourceCenterService._run_task(db, task, resource, user_id=user_id, source_ip=source_ip)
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
        task.retry_count += 1
        task.status = "queued"
        task.error_message = None
        task.updated_by = user_id
        CloudResourceCenterService._run_task(db, task, resource, user_id=user_id, source_ip=source_ip)
        db.commit()
        db.refresh(task)
        return task

    @staticmethod
    def _run_task(db: Session, task: CloudResourceTask, resource: CloudResource, *, user_id: int, source_ip: str | None = None) -> None:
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
            error_message = str(exc)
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
        if action == "start":
            result = provider.start_instance(region=resource.region, instance_id=resource.instance_id)
        elif action == "stop":
            result = provider.stop_instance(region=resource.region, instance_id=resource.instance_id, force=force)
        elif action == "restart":
            result = provider.restart_instance(region=resource.region, instance_id=resource.instance_id, force=force)
        else:
            return {"supported": False, "success": False, "message": f"{ACTION_LABELS.get(action, action)}暂未接入该云厂商真实 OpenAPI，已拒绝执行"}
        return {
            "supported": result.supported,
            "success": result.success,
            "message": result.message,
            "request_id": result.request_id,
            "data": result.data,
        }

    @staticmethod
    def list_tasks(db: Session, *, page: int, page_size: int, status: str | None = None, action: str | None = None) -> Page[CloudResourceTask]:
        conditions = [CloudResourceTask.is_deleted.is_(False)]
        if status:
            conditions.append(CloudResourceTask.status == status)
        if action:
            conditions.append(CloudResourceTask.action == action)
        stmt = select(CloudResourceTask).where(*conditions).order_by(CloudResourceTask.created_at.desc())
        count_stmt = select(func.count(CloudResourceTask.id)).where(*conditions)
        return _scalar_page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def list_operations(db: Session, *, page: int, page_size: int, keyword: str | None = None, status: str | None = None, operation: str | None = None) -> Page[CloudResourceOperation]:
        conditions = []
        if status:
            conditions.append(CloudResourceOperation.status == status)
        if operation:
            conditions.append(CloudResourceOperation.operation == operation)
        if keyword:
            like = f"%{keyword}%"
            conditions.append(or_(CloudResourceOperation.operation.ilike(like), CloudResourceOperation.error_message.ilike(like), CloudResourceOperation.request_id.ilike(like)))
        stmt = select(CloudResourceOperation).where(*conditions).order_by(CloudResourceOperation.created_at.desc())
        count_stmt = select(func.count(CloudResourceOperation.id)).where(*conditions)
        return _scalar_page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def list_providers(db: Session) -> list[dict[str, Any]]:
        configured = {row.provider_type: row for row in db.execute(select(CloudProviderRegistry).where(CloudProviderRegistry.is_deleted.is_(False))).scalars().all()}
        rows: list[dict[str, Any]] = []
        for cloud_type in supported_clouds():
            registry = configured.get(cloud_type)
            account_count = int(db.scalar(select(func.count(CloudAccount.id)).where(CloudAccount.cloud_type == cloud_type)) or 0)
            resource_count = int(db.scalar(select(func.count(CloudResource.id)).where(CloudResource.cloud_type == cloud_type)) or 0)
            rows.append({
                "id": registry.id if registry else None,
                "name": registry.name if registry else cloud_type,
                "provider_type": cloud_type,
                "enabled": registry.enabled if registry else True,
                "status": registry.status if registry else "available",
                "health_message": registry.health_message if registry else None,
                "account_count": account_count,
                "resource_count": resource_count,
                "last_checked_at": registry.last_checked_at if registry else None,
                "supported": True,
            })
        return rows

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
        results = []
        for account in accounts:
            started = time.monotonic()
            try:
                result = provider_from_account(account).test_connection()
                status = "active" if result.success else "invalid"
                message = result.message
                latency_ms = result.latency_ms
            except Exception as exc:  # noqa: BLE001
                status = "invalid"
                message = str(exc)
                latency_ms = int((time.monotonic() - started) * 1000)
            account.status = status
            registry = db.scalar(select(CloudProviderRegistry).where(CloudProviderRegistry.provider_type == account.cloud_type, CloudProviderRegistry.name == account.cloud_type, CloudProviderRegistry.is_deleted.is_(False)))
            if not registry:
                registry = CloudProviderRegistry(name=account.cloud_type, provider_type=account.cloud_type, created_by=user_id, updated_by=user_id)
                db.add(registry)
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
        accounts = db.execute(select(CloudAccount)).scalars().all()
        results = []
        for account in accounts:
            try:
                cost = provider_from_account(account).get_monthly_cost()
            except Exception as exc:  # noqa: BLE001
                results.append({"account_id": account.id, "supported": False, "message": str(exc)})
                continue
            if not cost.supported:
                results.append({"account_id": account.id, "supported": False, "message": cost.message})
                continue
            product_items = cost.items or []
            if not product_items and cost.total:
                from app.services.providers.base import CostItem

                product_items = [CostItem(name="Total", amount=cost.total)]
            for item in product_items:
                row = db.scalar(select(CloudResourceCost).where(CloudResourceCost.account_id == account.id, CloudResourceCost.billing_cycle == cycle, CloudResourceCost.product_name == item.name, CloudResourceCost.is_deleted.is_(False)))
                if not row:
                    row = CloudResourceCost(account_id=account.id, cloud_type=account.cloud_type, billing_cycle=cycle, product_name=item.name, created_by=user_id, updated_by=user_id)
                    db.add(row)
                row.amount = float(item.amount)
                row.currency = cost.currency
                row.updated_by = user_id
                row.raw_data = {"source": "provider_billing"}
            results.append({"account_id": account.id, "supported": True, "total": cost.total, "currency": cost.currency})
        db.commit()
        return {"billing_cycle": cycle, "items": results}

    @staticmethod
    def list_costs(db: Session, *, page: int, page_size: int, billing_cycle: str | None = None, account_id: int | None = None) -> Page[CloudResourceCost]:
        conditions = [CloudResourceCost.is_deleted.is_(False)]
        if billing_cycle:
            conditions.append(CloudResourceCost.billing_cycle == billing_cycle)
        if account_id:
            conditions.append(CloudResourceCost.account_id == account_id)
        stmt = select(CloudResourceCost).where(*conditions).order_by(CloudResourceCost.billing_cycle.desc(), CloudResourceCost.amount.desc())
        count_stmt = select(func.count(CloudResourceCost.id)).where(*conditions)
        return _scalar_page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def tags(db: Session) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        rows = db.execute(select(CloudResource.tags).where(CloudResource.tags.isnot(None)).limit(100000)).scalars().all()
        for tags in rows:
            if not isinstance(tags, dict):
                continue
            for key in tags:
                counts[str(key)] = counts.get(str(key), 0) + 1
        return [{"key": key, "value": None, "count": count} for key, count in sorted(counts.items())]

    @staticmethod
    def history(db: Session, *, page: int, page_size: int, resource_id: int | None = None, event_type: str | None = None):
        conditions = []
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
        resource_id: int | None = None,
        cloud_type: str | None = None,
        resource_type: str | None = None,
    ) -> ReconcileResultOut:
        conditions = []
        if resource_id:
            conditions.append(CloudResource.id == resource_id)
        if cloud_type:
            conditions.append(CloudResource.cloud_type == cloud_type)
        normalized_type = normalize_resource_type(resource_type)
        if normalized_type:
            conditions.append(CloudResource.resource_type == normalized_type)
        rows = db.execute(select(CloudResource).where(*conditions).order_by(CloudResource.sync_time.desc(), CloudResource.id.desc()).limit(5000)).scalars().all()
        items: list[DriftCheckOut] = []
        drifted = 0
        matched = 0
        for resource in rows:
            raw = resource.raw_data or {}
            details: dict[str, Any] = {}
            drift_count = 0

            expected_name = _raw_lookup(raw, "InstanceName", "Name", "instance_name", "name")
            if expected_name and resource.instance_name and str(expected_name) != str(resource.instance_name):
                details["instance_name"] = {"expected": expected_name, "actual": resource.instance_name}
                drift_count += 1

            expected_status = _raw_lookup(raw, "Status", "status")
            if expected_status and resource.status and str(expected_status).lower() != str(resource.status).lower():
                details["status"] = {"expected": expected_status, "actual": resource.status}
                drift_count += 1

            expected_region = _raw_lookup(raw, "RegionId", "region")
            if expected_region and resource.region and str(expected_region) != str(resource.region):
                details["region"] = {"expected": expected_region, "actual": resource.region}
                drift_count += 1

            expected_zone = _raw_lookup(raw, "ZoneId", "zone")
            if expected_zone and resource.zone and str(expected_zone) != str(resource.zone):
                details["zone"] = {"expected": expected_zone, "actual": resource.zone}
                drift_count += 1

            expected_private_ip = _raw_lookup(raw, "PrivateIpAddress", "private_ip", "private_ips")
            if expected_private_ip:
                expected_private = expected_private_ip if isinstance(expected_private_ip, str) else ",".join(expected_private_ip if isinstance(expected_private_ip, list) else [str(expected_private_ip)])
                if resource.private_ip and expected_private and expected_private not in str(resource.private_ip):
                    details["private_ip"] = {"expected": expected_private, "actual": resource.private_ip}
                    drift_count += 1

            expected_public_ip = _raw_lookup(raw, "PublicIpAddress", "public_ip", "public_ips")
            if expected_public_ip:
                expected_public = expected_public_ip if isinstance(expected_public_ip, str) else ",".join(expected_public_ip if isinstance(expected_public_ip, list) else [str(expected_public_ip)])
                if resource.public_ip and expected_public and expected_public not in str(resource.public_ip):
                    details["public_ip"] = {"expected": expected_public, "actual": resource.public_ip}
                    drift_count += 1

            raw_tags = raw.get("Tags") or raw.get("tags") or {}
            normalized_tags = resource.tags or {}
            tag_diffs: dict[str, Any] = {}
            if isinstance(raw_tags, dict):
                for key, value in raw_tags.items():
                    current = normalized_tags.get(key)
                    if str(current) != str(value):
                        tag_diffs[str(key)] = {"expected": value, "actual": current}
            elif isinstance(raw_tags, list):
                for entry in raw_tags:
                    if not isinstance(entry, dict):
                        continue
                    key = entry.get("Key")
                    value = entry.get("Value")
                    if key is not None and str(normalized_tags.get(key)) != str(value):
                        tag_diffs[str(key)] = {"expected": value, "actual": normalized_tags.get(key)}
            if tag_diffs:
                details["tags"] = tag_diffs
                drift_count += len(tag_diffs)

            items.append(
                DriftCheckOut(
                    resource_id=resource.id,
                    instance_id=resource.instance_id,
                    resource_type=resource.resource_type,
                    cloud_type=resource.cloud_type,
                    status="drifted" if drift_count else "matched",
                    drift_count=drift_count,
                    details=details or None,
                )
            )
            if drift_count:
                drifted += 1
            else:
                matched += 1

        page_items = items[(page - 1) * page_size : (page - 1) * page_size + page_size]
        return ReconcileResultOut(scanned=len(rows), drifted=drifted, matched=matched, items=page_items)

    @staticmethod
    def reconcile_resource(db: Session, resource_id: int, user_id: int) -> DriftCheckOut:
        resource = db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("资源不存在", status_code=404)
        result = CloudResourceCenterService.drift_check(db, page=1, page_size=1, resource_id=resource_id)
        item = result.items[0] if result.items else DriftCheckOut(
            resource_id=resource.id,
            instance_id=resource.instance_id,
            resource_type=resource.resource_type,
            cloud_type=resource.cloud_type,
            status="matched",
            drift_count=0,
            details=None,
        )
        db.add(
            CloudResourceHistory(
                resource_id=resource.id,
                event_type="reconcile",
                before_data=resource.raw_data,
                after_data={
                    "instance_name": resource.instance_name,
                    "resource_type": resource.resource_type,
                    "status": resource.status,
                    "region": resource.region,
                    "zone": resource.zone,
                    "public_ip": resource.public_ip,
                    "private_ip": resource.private_ip,
                    "tags": resource.tags,
                },
                operator_id=user_id,
                created_by=user_id,
                updated_by=user_id,
            )
        )
        db.commit()
        return item

    @staticmethod
    def topology(db: Session) -> dict[str, Any]:
        apps = db.execute(select(Application.id, Application.name).order_by(Application.id.asc()).limit(1000)).all()
        environments = db.execute(select(Environment.id, Environment.name, Environment.application_id, Environment.env_type).order_by(Environment.id.asc()).limit(5000)).all()
        bindings = db.execute(select(ApplicationResource.environment_id, ApplicationResource.resource_id, ApplicationResource.target_type, ApplicationResource.relation_type).limit(5000)).all()
        resources = db.execute(
            select(
                CloudResource.id,
                CloudResource.instance_name,
                CloudResource.instance_id,
                CloudResource.resource_type,
                CloudResource.cloud_type,
                CloudResource.region,
                CloudResource.status,
            ).order_by(CloudResource.id.asc()).limit(5000)
        ).all()

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        for app_id, name in apps:
            nodes.append({"id": f"app:{app_id}", "type": "application", "label": name, "group": "application"})
        for env_id, name, app_id, env_type in environments:
            nodes.append({"id": f"env:{env_id}", "type": "environment", "label": name, "group": "environment", "env_type": env_type})
            if app_id:
                edges.append({"id": f"edge:app:{app_id}:env:{env_id}", "source": f"app:{app_id}", "target": f"env:{env_id}", "type": "contains"})
        for env_id, resource_id, target_type, relation_type in bindings:
            if env_id and resource_id:
                edges.append(
                    {
                        "id": f"edge:env:{env_id}:res:{resource_id}",
                        "source": f"env:{env_id}",
                        "target": f"res:{resource_id}",
                        "type": relation_type or target_type or "binds",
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
        conditions = [CloudResourceCost.is_deleted.is_(False)]
        if billing_cycle:
            conditions.append(CloudResourceCost.billing_cycle == billing_cycle)
        rows = db.execute(
            select(
                CloudResourceCost.account_id,
                CloudResourceCost.cloud_type,
                CloudResourceCost.product_name,
                CloudResourceCost.amount,
                CloudResourceCost.currency,
                CloudResourceCost.billing_cycle,
            )
            .where(*conditions)
            .order_by(CloudResourceCost.billing_cycle.desc(), CloudResourceCost.amount.desc())
        ).all()
        if not rows:
            return {"billing_cycle": billing_cycle, "total_amount": 0.0, "currency": "CNY", "by_cloud": [], "by_product": [], "by_account": []}
        currency = rows[0][4] or "CNY"
        total_amount = float(sum(float(row[3] or 0) for row in rows))
        by_cloud: dict[str, float] = {}
        by_product: dict[str, float] = {}
        by_account: dict[str, float] = {}
        for account_id, cloud_type, product_name, amount, row_currency, cycle in rows:
            by_cloud[cloud_type or "unknown"] = by_cloud.get(cloud_type or "unknown", 0.0) + float(amount or 0)
            by_product[product_name or "unknown"] = by_product.get(product_name or "unknown", 0.0) + float(amount or 0)
            by_account[str(account_id)] = by_account.get(str(account_id), 0.0) + float(amount or 0)
            if not billing_cycle:
                billing_cycle = cycle
            if row_currency:
                currency = row_currency
        return {
            "billing_cycle": billing_cycle,
            "total_amount": round(total_amount, 2),
            "currency": currency,
            "by_cloud": [{"name": key, "value": round(value, 2)} for key, value in sorted(by_cloud.items(), key=lambda item: item[1], reverse=True)],
            "by_product": [{"name": key, "value": round(value, 2)} for key, value in sorted(by_product.items(), key=lambda item: item[1], reverse=True)[:20]],
            "by_account": [{"name": key, "value": round(value, 2)} for key, value in sorted(by_account.items(), key=lambda item: item[1], reverse=True)[:20]],
        }

    @staticmethod
    def operations_feed(
        db: Session,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        resource_id: int | None = None,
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
            push(
                {
                    "id": f"reschg-{row.id}",
                    "event_type": row.event_type,
                    "severity": "info",
                    "status": None,
                    "title": f"资源变更 #{row.id}",
                    "summary": _short_text(row.after_data or row.before_data),
                    "source": "resource_change",
                    "actor_id": row.operator_id,
                    "resource_id": row.resource_id,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.created_at,
                    "payload": row.after_data or row.before_data,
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
        for row in db.execute(select(OpsCommandAuditUnified).order_by(OpsCommandAuditUnified.created_at.desc()).limit(1000)).scalars().all():
            push(
                {
                    "id": f"opsunified-{row.id}",
                    "event_type": "ops.command",
                    "severity": normalize_severity(row.risk_level),
                    "status": "success" if (row.exit_code or 0) == 0 else "failed",
                    "title": row.command[:120] if row.command else "command",
                    "summary": row.result,
                    "source": "ops_unified",
                    "actor_id": row.user_id,
                    "resource_id": row.resource_id,
                    "application_id": None,
                    "environment_id": None,
                    "created_at": row.created_at,
                    "payload": {"session_id": row.session_id, "exit_code": row.exit_code, "client_ip": row.client_ip, "risk_reason": row.risk_reason},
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
