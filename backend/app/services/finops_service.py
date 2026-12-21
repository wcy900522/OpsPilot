"""Service layer for the Cloud Cost Governance module."""
from __future__ import annotations

from collections import defaultdict
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
import re
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, load_only, selectinload

from app.core.config import settings
from app.core.site_viewer import SITE_VIEWER
from app.core.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from app.models.application import Application
from app.models.application_audit import ApplicationAuditLog
from app.models.app_topology import ApplicationTopology, ApplicationTopologyEdge
from app.models.cloud_resource import CloudResource
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource_center import CloudResourceCost
from app.models.cloud_resource_center import CloudResourceMonitor
from app.models.environment import Environment
from app.models.finops import (
    ApplicationComponent,
    ApplicationResourceBinding,
    ApplicationResourceRequirement,
    BusinessSystem,
    CloudBillSnapshot,
    CostAllocationRule,
    CloudCostLineItem,
    FinOpsAllocationRun,
    FinOpsAllocationResult,
    FinOpsBudget,
    FinOpsBusinessMetric,
    FinOpsAuditLog,
    FinOpsRecommendation,
)
from app.models.monitoring import MonitorAnnotation, MonitorDatasource, MonitorNotification, MonitorTarget
from app.services.notification_sender import send_notification
from app.services.cloud_resource_center_service import CloudResourceCenterService
from app.services.monitoring_service import MonitoringService
from app.services.providers.base import ResourceMetricSample
from app.services.providers import provider_from_account
from app.services.providers.aliyun import instance_bill_id
from app.services.providers.inventory_api import safe_error, safe_message
from app.services.providers.sdk_utils import json_value
from app.utils.name_matching import NameMatchResult, PreparedNameMatcher


# Which ownership matcher wins when both are available. "name" (default) lets
# per-application ``name_patterns`` beat ``ops:*`` tags so clouds that cannot tag
# resources (京东/百度) are still covered; "tag" flips the order for shops that
# treat Ali/Tencent tags as the source of truth.
MAPPING_PRIORITY = settings.finops_mapping_priority
_AUTO_MATCH_ADVISORY_LOCK_ID = 1129137218

# Sentinel returned by _match_by_name when a resource name matches >1 application.
_AMBIGUOUS = object()


def _match_by_name(instance_name: str | None, apps: list["Application"]) -> tuple[Any, str | None]:
    """Match a resource's ``instance_name`` against per-application name rules.

    Patterns live in ``Application.tags['name_patterns']`` (a list of strings) and
    are matched case-insensitively: a ``re:`` prefix is a regular expression
    (``re.search``); anything else is a glob (``fnmatch``), so ``AI-Tools`` is an
    exact match, ``AI-Tools*`` a prefix and ``*payment*`` a contains match.

    Returns ``(application, matched_pattern)`` on a unique hit, ``(None, None)``
    when nothing matches, or ``(_AMBIGUOUS, None)`` when more than one application
    matches (caller should treat it as ambiguous and skip).
    """
    result = PreparedNameMatcher(apps).match(instance_name)
    if result.is_ambiguous:
        return _AMBIGUOUS, None
    if not result.is_unique:
        return None, None
    return result.application, result.matched_pattern


def _normalized_tags(tags: Any) -> dict[str, str]:
    if not isinstance(tags, dict):
        return {}
    return {
        str(key).casefold(): str(value).strip()
        for key, value in tags.items()
        if value is not None and str(value).strip()
    }


def _tag_match(
    tags: dict[str, str],
    apps_by_code: dict[str, "Application"],
    apps_by_system_code: dict[str, list["Application"]],
    *,
    require_complete: bool = False,
) -> NameMatchResult:
    if require_complete and not (
        all(tags.get(key) for key in ("ops:environment", "ops:owner", "ops:cost-center"))
        and (tags.get("ops:application") or tags.get("ops:system"))
    ):
        return NameMatchResult()
    application = apps_by_code.get(tags.get("ops:application", "").casefold())
    if application is not None:
        return NameMatchResult(application=application)
    system_matches = apps_by_system_code.get(tags.get("ops:system", "").casefold(), [])
    if len(system_matches) == 1:
        return NameMatchResult(application=system_matches[0])
    if len(system_matches) > 1:
        return NameMatchResult(
            ambiguous_application_ids=tuple(sorted(item.id for item in system_matches))
        )
    return NameMatchResult()


def _name_or_tag_match(
    instance_name: str | None,
    tags: Any,
    matcher: PreparedNameMatcher,
    apps_by_code: dict[str, "Application"],
    apps_by_system_code: dict[str, list["Application"]],
    *,
    require_complete_tags: bool = False,
) -> NameMatchResult:
    """Resolve the two authoritative tiers using the configured precedence."""
    normalized = _normalized_tags(tags)
    name_result = matcher.match(instance_name)
    tag_result = _tag_match(
        normalized,
        apps_by_code,
        apps_by_system_code,
        require_complete=require_complete_tags,
    )
    ordered = (
        (name_result, tag_result)
        if MAPPING_PRIORITY == "name"
        else (tag_result, name_result)
    )
    for result in ordered:
        if result.is_ambiguous or result.is_unique:
            return result
    return NameMatchResult()


_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_ZERO = Decimal("0")
_ONE = Decimal("1")
_DISPLAY_MONEY = Decimal("0.01")
_DISPLAY_RATIO = Decimal("0.0001")
_RATIO_TOLERANCE = Decimal("0.000001")


def _decimal(value: Any, default: Decimal = _ZERO) -> Decimal:
    if value is None or value == "":
        return default
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


def _money_output(value: Any) -> float:
    """Convert an exact Decimal total only at the JSON/display boundary."""
    return float(_decimal(value).quantize(_DISPLAY_MONEY, rounding=ROUND_HALF_UP))


def _billing_date(value: Any) -> date | None:
    """Normalize common provider bill-date formats without inventing a day."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    match = _ISO_DATE.match(text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    if text.isdigit() and len(text) in {10, 13}:
        try:
            seconds = int(text) / (1000 if len(text) == 13 else 1)
            return datetime.fromtimestamp(seconds, timezone.utc).date()
        except (OverflowError, OSError, ValueError):
            return None
    return None


def _cost_amount(line: CloudCostLineItem, basis: str) -> tuple[Decimal | None, bool]:
    """Return amount and whether the requested basis fell back to normalized amount."""
    if basis == "amount":
        return _decimal(line.amount), False
    field = {
        "payable": "payable_amount",
        "paid": "paid_amount",
        "original": "original_amount",
    }[basis]
    value = getattr(line, field)
    if value is None:
        if basis == "payable":
            return _decimal(line.amount), True
        return None, False
    return _decimal(value), False


class FinOpsService:
    @staticmethod
    def current_cycle() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    @staticmethod
    def data_scope(db: Session, *, user_id: int, role: str) -> tuple[set[int] | None, set[int] | None]:
        """Return allowed business systems and applications; ``None`` means global."""
        if role in {"admin", "operator", SITE_VIEWER}:
            return None, None
        owned_systems = set(db.execute(
            select(BusinessSystem.id).where(BusinessSystem.owner_id == user_id)
        ).scalars().all())
        owned_apps = set(db.execute(
            select(Application.id).where(Application.owner_id == user_id)
        ).scalars().all())
        owned_systems.update(db.execute(
            select(Application.business_system_id).where(
                Application.id.in_(owned_apps), Application.business_system_id.is_not(None)
            )
        ).scalars().all())
        owned_apps.update(db.execute(
            select(Application.id).where(Application.business_system_id.in_(owned_systems))
        ).scalars().all())
        return owned_systems, owned_apps

    @staticmethod
    def ensure_application_scope(application_id: int, application_ids: set[int] | None) -> None:
        if application_ids is not None and application_id not in application_ids:
            raise PermissionDeniedError("无权访问该应用的成本治理数据")

    @staticmethod
    def _audit_finops(
        db: Session,
        *,
        operator_id: int | None,
        action: str,
        summary: str,
        target_type: str | None = None,
        target_id: int | str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        db.add(FinOpsAuditLog(
            operator_id=operator_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            summary=summary,
            detail=json_value(detail),
        ))

    @staticmethod
    def _audit_application(
        db: Session,
        *,
        application_id: int | None,
        operator_id: int | None,
        action: str,
        summary: str,
        target_type: str,
        target_id: int | str,
        detail: dict[str, Any] | None = None,
    ) -> None:
        db.add(ApplicationAuditLog(
            application_id=application_id,
            operator_id=operator_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            summary=summary,
            detail=json_value(detail),
        ))

    @staticmethod
    def _business_item(item: BusinessSystem) -> dict[str, Any]:
        return {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "department": item.department,
            "business_line": item.business_line,
            "cost_center_code": item.cost_center_code,
            "owner_id": item.owner_id,
            "owner_name": item.owner.username if item.owner else None,
            "criticality": item.criticality,
            "status": item.status,
            "description": item.description,
            "tags": item.tags,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
        }

    @staticmethod
    def list_business_systems(db: Session, *, keyword: str | None = None, system_ids: set[int] | None = None) -> list[dict[str, Any]]:
        stmt = select(BusinessSystem).order_by(BusinessSystem.status, BusinessSystem.name)
        if system_ids is not None:
            stmt = stmt.where(BusinessSystem.id.in_(system_ids))
        if keyword:
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(
                BusinessSystem.name.ilike(like)
                | BusinessSystem.code.ilike(like)
                | BusinessSystem.department.ilike(like)
            )
        return [FinOpsService._business_item(item) for item in db.execute(stmt).scalars().all()]

    @staticmethod
    def create_business_system(db: Session, *, payload, user_id: int) -> BusinessSystem:
        exists = db.scalar(
            select(BusinessSystem.id).where(
                (BusinessSystem.code == payload.code) | (BusinessSystem.name == payload.name)
            )
        )
        if exists:
            raise ValidationError("业务系统编码或名称已存在")
        # ``model_dump`` always includes ``owner_id`` (including ``None``), so
        # passing it alongside the fallback actor used to raise ``TypeError``
        # for every create request instead of creating the business system.
        item = BusinessSystem(
            **payload.model_dump(exclude={"owner_id"}),
            owner_id=payload.owner_id or user_id,
        )
        db.add(item)
        db.flush()
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="business_system.create", summary=f"创建业务系统 {item.name}",
            target_type="business_system", target_id=item.id,
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def update_business_system(db: Session, *, system_id: int, payload, user_id: int) -> BusinessSystem:
        item = db.get(BusinessSystem, system_id)
        if not item:
            raise NotFoundError("业务系统不存在")
        changes = payload.model_dump(exclude_unset=True)
        for key, value in changes.items():
            setattr(item, key, value)
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="business_system.update", summary=f"更新业务系统 {item.name}",
            target_type="business_system", target_id=item.id, detail={"changes": changes},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def _get_application(db: Session, application_id: int) -> Application:
        item = db.get(Application, application_id)
        if not item:
            raise NotFoundError("应用不存在")
        return item

    @staticmethod
    def list_components(db: Session, application_id: int) -> list[dict[str, Any]]:
        FinOpsService._get_application(db, application_id)
        rows = db.execute(
            select(ApplicationComponent)
            .where(ApplicationComponent.application_id == application_id)
            .order_by(ApplicationComponent.name)
        ).scalars().all()
        return [
            {
                "id": row.id,
                "application_id": row.application_id,
                "code": row.code,
                "name": row.name,
                "component_type": row.component_type,
                "owner_id": row.owner_id,
                "status": row.status,
                "description": row.description,
                "tags": row.tags,
            }
            for row in rows
        ]

    @staticmethod
    def create_component(db: Session, *, application_id: int, payload, user_id: int) -> ApplicationComponent:
        FinOpsService._get_application(db, application_id)
        exists = db.scalar(
            select(ApplicationComponent.id).where(
                ApplicationComponent.application_id == application_id,
                ApplicationComponent.code == payload.code,
            )
        )
        if exists:
            raise ValidationError("应用服务编码已存在")
        item = ApplicationComponent(
            application_id=application_id,
            # See business-system creation above: Pydantic includes
            # ``owner_id=None`` by default, so it must not be supplied twice.
            **payload.model_dump(exclude={"owner_id"}),
            owner_id=payload.owner_id or user_id,
        )
        db.add(item)
        # Allocate the primary key before recording the immutable application
        # audit event. Calling ``refresh`` before ``add`` made every component
        # creation fail because the instance was not yet persistent.
        db.flush()
        FinOpsService._audit_application(
            db, application_id=application_id, operator_id=user_id,
            action="finops_component_create", summary=f"创建服务组件 {item.name}",
            target_type="application_service", target_id=item.id,
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def delete_component(db: Session, *, application_id: int, component_id: int, user_id: int) -> None:
        item = db.get(ApplicationComponent, component_id)
        if not item or item.application_id != application_id:
            raise NotFoundError("应用服务组件不存在")
        name = item.name
        db.delete(item)
        FinOpsService._audit_application(
            db, application_id=application_id, operator_id=user_id,
            action="finops_component_delete", summary=f"删除服务组件 {name}",
            target_type="application_service", target_id=component_id,
        )
        db.commit()

    @staticmethod
    def _validate_component_and_environment(db: Session, application_id: int, component_id: int | None, environment_id: int | None) -> None:
        if component_id:
            component = db.get(ApplicationComponent, component_id)
            if not component or component.application_id != application_id:
                raise ValidationError("服务组件不属于当前应用")
        if environment_id:
            environment = db.get(Environment, environment_id)
            if not environment or environment.application_id != application_id:
                raise ValidationError("环境不属于当前应用")

    @staticmethod
    def list_requirements(db: Session, application_id: int) -> list[dict[str, Any]]:
        FinOpsService._get_application(db, application_id)
        rows = db.execute(
            select(ApplicationResourceRequirement)
            .where(ApplicationResourceRequirement.application_id == application_id)
            .order_by(ApplicationResourceRequirement.environment_id, ApplicationResourceRequirement.resource_type)
        ).scalars().all()
        return [
            {
                "id": row.id,
                "application_id": row.application_id,
                "application_service_id": row.application_service_id,
                "environment_id": row.environment_id,
                "resource_type": row.resource_type,
                "role": row.role,
                "quantity": row.quantity,
                "required": row.required,
                "shared_allowed": row.shared_allowed,
                "desired_spec": row.desired_spec,
                "capacity_baseline": row.capacity_baseline,
                "status": row.status,
                "description": row.description,
            }
            for row in rows
        ]

    @staticmethod
    def create_requirement(db: Session, *, application_id: int, payload, user_id: int) -> ApplicationResourceRequirement:
        FinOpsService._get_application(db, application_id)
        FinOpsService._validate_component_and_environment(
            db, application_id, payload.application_service_id, payload.environment_id
        )
        item = ApplicationResourceRequirement(application_id=application_id, **payload.model_dump())
        db.add(item)
        db.flush()
        FinOpsService._audit_application(
            db, application_id=application_id, operator_id=user_id,
            action="finops_requirement_create", summary=f"创建 {item.resource_type} 资源需求",
            target_type="application_resource_requirement", target_id=item.id,
            detail={"quantity": item.quantity, "role": item.role, "environment_id": item.environment_id},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def update_requirement(db: Session, *, application_id: int, requirement_id: int, payload, user_id: int) -> ApplicationResourceRequirement:
        item = db.get(ApplicationResourceRequirement, requirement_id)
        if not item or item.application_id != application_id:
            raise NotFoundError("应用资源需求不存在")
        changes = payload.model_dump(exclude_unset=True)
        FinOpsService._validate_component_and_environment(
            db, application_id, changes.get("application_service_id"), changes.get("environment_id")
        )
        for key, value in changes.items():
            setattr(item, key, value)
        FinOpsService._audit_application(
            db, application_id=application_id, operator_id=user_id,
            action="finops_requirement_update", summary=f"更新 {item.resource_type} 资源需求",
            target_type="application_resource_requirement", target_id=item.id, detail={"changes": changes},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def delete_requirement(db: Session, *, application_id: int, requirement_id: int, user_id: int) -> None:
        item = db.get(ApplicationResourceRequirement, requirement_id)
        if not item or item.application_id != application_id:
            raise NotFoundError("应用资源需求不存在")
        resource_type = item.resource_type
        db.delete(item)
        FinOpsService._audit_application(
            db, application_id=application_id, operator_id=user_id,
            action="finops_requirement_delete", summary=f"删除 {resource_type} 资源需求",
            target_type="application_resource_requirement", target_id=requirement_id,
        )
        db.commit()

    @staticmethod
    def list_bindings(db: Session, application_id: int) -> list[dict[str, Any]]:
        FinOpsService._get_application(db, application_id)
        rows = db.execute(
            select(ApplicationResourceBinding)
            .where(ApplicationResourceBinding.application_id == application_id)
            .order_by(ApplicationResourceBinding.valid_to.is_not(None), ApplicationResourceBinding.id.desc())
        ).scalars().all()
        return [
            {
                "id": row.id,
                "application_id": row.application_id,
                "application_service_id": row.application_service_id,
                "environment_id": row.environment_id,
                "cloud_resource_id": row.cloud_resource_id,
                "resource_name": row.cloud_resource.instance_name or row.cloud_resource.instance_id,
                "resource_type": row.cloud_resource.resource_type,
                "cloud_type": row.cloud_resource.cloud_type,
                "region": row.cloud_resource.region,
                "status": row.cloud_resource.status,
                "relation_role": row.relation_role,
                "ownership_type": row.ownership_type,
                "mapping_source": row.mapping_source,
                "confidence": row.confidence,
                "allocation_ratio": row.allocation_ratio,
                "valid_from": row.valid_from,
                "valid_to": row.valid_to,
                "note": row.note,
            }
            for row in rows
        ]

    @staticmethod
    def _lock_resource(db: Session, resource_id: int) -> CloudResource | None:
        """Lock a resource row so ownership checks and writes are atomic."""
        return db.execute(
            select(CloudResource)
            .where(CloudResource.id == resource_id)
            .with_for_update()
        ).scalar_one_or_none()

    @staticmethod
    def create_binding(db: Session, *, application_id: int, payload, user_id: int) -> ApplicationResourceBinding:
        FinOpsService._get_application(db, application_id)
        FinOpsService._validate_component_and_environment(
            db, application_id, payload.application_service_id, payload.environment_id
        )
        resource = FinOpsService._lock_resource(db, payload.cloud_resource_id)
        if not resource:
            raise NotFoundError("云资源不存在")
        active_bindings = db.execute(
            select(ApplicationResourceBinding).where(
                ApplicationResourceBinding.cloud_resource_id == resource.id,
                ApplicationResourceBinding.valid_to.is_(None),
            )
        ).scalars().all()
        payload_ratio = _decimal(payload.allocation_ratio)
        if payload.ownership_type == "dedicated" and abs(payload_ratio - _ONE) > _RATIO_TOLERANCE:
            raise ValidationError("专属资源的分摊比例必须为 100%")
        if payload.ownership_type == "dedicated" and active_bindings:
            raise ValidationError("该资源已存在有效归属；专属资源不能绑定到多个应用")
        if any(item.ownership_type == "dedicated" for item in active_bindings):
            raise ValidationError("该资源已作为专属资源归属，不能再创建共享或平台绑定")
        ratio_total = sum((
            _decimal(item.allocation_ratio)
            for item in active_bindings
            if item.ownership_type != "platform"
        ), _ZERO)
        if payload.ownership_type != "platform" and ratio_total + payload_ratio > _ONE + _RATIO_TOLERANCE:
            raise ValidationError("同一资源的有效分摊比例之和不能超过 100%")
        item = ApplicationResourceBinding(
            application_id=application_id,
            **payload.model_dump(),
            mapping_source="manual",
            confidence="confirmed",
            confirmed_by=user_id,
            confirmed_at=datetime.now(timezone.utc),
            valid_from=FinOpsService.current_cycle(),
        )
        db.add(item)
        db.flush()
        FinOpsService._audit_application(
            db, application_id=application_id, operator_id=user_id,
            action="finops_resource_binding_create", summary=f"确认云资源归属 {resource.instance_name or resource.instance_id}",
            target_type="application_resource_binding", target_id=item.id,
            detail={"cloud_resource_id": resource.id, "ownership_type": item.ownership_type, "allocation_ratio": item.allocation_ratio},
        )
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="resource_binding.create", summary="人工绑定应用云资源",
            target_type="resource_binding", target_id=item.id,
            detail={"application_id": application_id, "cloud_resource_id": item.cloud_resource_id},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def update_binding(db: Session, *, application_id: int, binding_id: int, payload, user_id: int) -> ApplicationResourceBinding:
        item = db.get(ApplicationResourceBinding, binding_id)
        if not item or item.application_id != application_id or item.valid_to is not None:
            raise NotFoundError("有效资源绑定不存在")
        if FinOpsService._lock_resource(db, item.cloud_resource_id) is None:
            raise NotFoundError("云资源不存在")
        changes = payload.model_dump(exclude_unset=True)
        FinOpsService._validate_component_and_environment(
            db, application_id, changes.get("application_service_id"), changes.get("environment_id")
        )
        next_ownership = changes.get("ownership_type", item.ownership_type)
        next_ratio = _decimal(changes.get("allocation_ratio", item.allocation_ratio))
        if next_ownership == "dedicated" and abs(next_ratio - _ONE) > _RATIO_TOLERANCE:
            raise ValidationError("专属资源的分摊比例必须为 100%")
        peers = db.execute(select(ApplicationResourceBinding).where(
            ApplicationResourceBinding.cloud_resource_id == item.cloud_resource_id,
            ApplicationResourceBinding.valid_to.is_(None),
            ApplicationResourceBinding.id != item.id,
        )).scalars().all()
        if next_ownership == "dedicated" and peers:
            raise ValidationError("专属资源不能同时存在其他有效绑定")
        peer_ratio = sum(
            (_decimal(peer.allocation_ratio) for peer in peers if peer.ownership_type != "platform"),
            _ZERO,
        )
        if next_ownership != "platform" and peer_ratio + next_ratio > _ONE + _RATIO_TOLERANCE:
            raise ValidationError("同一资源的有效分摊比例之和不能超过 100%")
        for key, value in changes.items():
            setattr(item, key, value)
        FinOpsService._audit_application(
            db, application_id=application_id, operator_id=user_id,
            action="finops_resource_binding_update", summary="更新云资源归属关系",
            target_type="application_resource_binding", target_id=item.id, detail={"changes": changes},
        )
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="resource_binding.update", summary="更新资源归属映射",
            target_type="resource_binding", target_id=item.id, detail={"changes": changes},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def auto_match_resource_bindings(
        db: Session,
        *,
        user_id: int,
        application_id: int | None = None,
        allowed_application_ids: set[int] | None = None,
    ) -> dict[str, int]:
        """Create pending ownership suggestions with global conflict detection."""
        if application_id is not None:
            requested_app = db.get(Application, application_id)
            if requested_app is None:
                raise NotFoundError("应用不存在")
            if requested_app.status != "active" or requested_app.lifecycle_status != "active":
                raise ValidationError("停用或归档应用不能执行资源自动发现")
            if allowed_application_ids is not None and application_id not in allowed_application_ids:
                raise PermissionDeniedError("无权操作该应用的资源归属")

        # PostgreSQL advisory locking serializes matcher batches across workers.
        # Per-resource row locks below also coordinate with manual binding writes.
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(select(func.pg_advisory_xact_lock(_AUTO_MATCH_ADVISORY_LOCK_ID)))

        app_rows = db.execute(select(Application).where(
            Application.status == "active",
            Application.lifecycle_status == "active",
        )).scalars().all()
        target_scope = (
            {application_id}
            if application_id is not None
            else allowed_application_ids
        )
        matcher = PreparedNameMatcher(app_rows)
        apps_by_code = {item.code.lower(): item for item in app_rows if item.code}
        systems = {item.id: item for item in db.execute(select(BusinessSystem)).scalars().all()}
        apps_by_system_code: dict[str, list[Application]] = defaultdict(list)
        for app in app_rows:
            system = systems.get(app.business_system_id)
            if system:
                apps_by_system_code[system.code.lower()].append(app)
        components_by_app: dict[int, dict[str, ApplicationComponent]] = defaultdict(dict)
        for component in db.execute(select(ApplicationComponent).where(ApplicationComponent.status == "active")).scalars().all():
            components_by_app[component.application_id][component.code.lower()] = component
        environments_by_app: dict[int, dict[str, Environment]] = defaultdict(dict)
        for environment in db.execute(select(Environment).where(Environment.status == "active")).scalars().all():
            environments_by_app[environment.application_id][str(environment.env_type or environment.name).lower()] = environment
        active_resource_ids = {
            item.cloud_resource_id
            for item in db.execute(select(ApplicationResourceBinding.cloud_resource_id).where(ApplicationResourceBinding.valid_to.is_(None))).scalars().all()
        }
        resources = db.execute(select(CloudResource).where(CloudResource.inventory_state == "active")).scalars().all()
        created = skipped = ambiguous = 0
        for resource in resources:
            if resource.id in active_resource_ids:
                skipped += 1
                continue
            tags = {str(key).lower(): str(value).strip() for key, value in (resource.tags or {}).items() if value is not None}
            target = None
            mapping_source = None
            matched_pattern = None

            # Tier: per-application name rules. Primary matcher by default
            # (MAPPING_PRIORITY == "name") because instance_name is settable on
            # every cloud, unlike ops:* tags which 京东/百度 cannot attach.
            if MAPPING_PRIORITY == "name":
                name_result = matcher.match(resource.instance_name)
                if name_result.is_ambiguous:
                    if target_scope is None or target_scope.intersection(name_result.ambiguous_application_ids):
                        ambiguous += 1
                    continue
                if name_result.is_unique:
                    target = name_result.application
                    matched_pattern = name_result.matched_pattern
                    mapping_source = "name"

            # Tier: ops:application / ops:system tags (Ali/Tencent).
            if target is None:
                tag_target = apps_by_code.get(tags.get("ops:application", "").lower())
                if tag_target is not None:
                    target, mapping_source = tag_target, "tag"
            if target is None:
                system_matches = apps_by_system_code.get(tags.get("ops:system", "").lower(), [])
                if len(system_matches) == 1:
                    target, mapping_source = system_matches[0], "tag"
                elif len(system_matches) > 1:
                    if target_scope is None or target_scope.intersection(item.id for item in system_matches):
                        ambiguous += 1
                    continue

            # Tier: when tags are the source of truth, name rules run after them.
            if target is None and MAPPING_PRIORITY == "tag":
                name_result = matcher.match(resource.instance_name)
                if name_result.is_ambiguous:
                    if target_scope is None or target_scope.intersection(name_result.ambiguous_application_ids):
                        ambiguous += 1
                    continue
                if name_result.is_unique:
                    target = name_result.application
                    matched_pattern = name_result.matched_pattern
                    mapping_source = "name"

            if target is None:
                raw = resource.raw_data or {}
                project_id = str(raw.get("ProjectId") or raw.get("project_id") or raw.get("ResourceGroupId") or raw.get("resource_group_id") or "")
                vpc_id = str(raw.get("VpcId") or raw.get("vpc_id") or "")
                namespace = str(raw.get("Namespace") or raw.get("namespace") or "")
                candidates = []
                for app in app_rows:
                    rules = app.tags or {}
                    if resource.account_id in (rules.get("cloud_account_ids") or []):
                        candidates.append(app)
                    elif project_id and project_id in {str(value) for value in (rules.get("project_ids") or rules.get("resource_group_ids") or [])}:
                        candidates.append(app)
                    elif vpc_id and vpc_id in {str(value) for value in (rules.get("vpc_ids") or [])}:
                        candidates.append(app)
                    elif namespace and namespace in {str(value) for value in (rules.get("k8s_namespaces") or [])}:
                        candidates.append(app)
                candidates = list({item.id: item for item in candidates}.values())
                if len(candidates) == 1:
                    target = candidates[0]
                    mapping_source = "rule"
                elif len(candidates) > 1:
                    if target_scope is None or target_scope.intersection(item.id for item in candidates):
                        ambiguous += 1
                    continue
            if target is None:
                resource_name = (resource.instance_name or resource.instance_id or "").lower()
                inferred = [app for app in app_rows if app.code and app.code.lower() in resource_name]
                if len(inferred) == 1:
                    target = inferred[0]
                    mapping_source = "inferred"
                elif len(inferred) > 1:
                    if target_scope is None or target_scope.intersection(item.id for item in inferred):
                        ambiguous += 1
                    continue
            if target is None:
                continue
            if target_scope is not None and target.id not in target_scope:
                continue

            # Recheck under a resource row lock. This closes the race between the
            # initial snapshot and another automatic/manual binding transaction.
            resource = FinOpsService._lock_resource(db, resource.id)
            if resource is None or resource.inventory_state != "active":
                skipped += 1
                continue
            existing = db.scalar(select(ApplicationResourceBinding.id).where(
                ApplicationResourceBinding.cloud_resource_id == resource.id,
                ApplicationResourceBinding.valid_to.is_(None),
            ).limit(1))
            if existing is not None:
                active_resource_ids.add(resource.id)
                skipped += 1
                continue
            component = components_by_app[target.id].get(tags.get("ops:service", "").lower())
            environment = environments_by_app[target.id].get(tags.get("ops:environment", "").lower())
            db.add(ApplicationResourceBinding(
                application_id=target.id,
                application_service_id=component.id if component else None,
                environment_id=environment.id if environment else None,
                cloud_resource_id=resource.id,
                relation_role=tags.get("ops:service"),
                ownership_type="dedicated",
                mapping_source=mapping_source,
                confidence="pending",
                allocation_ratio=1.0,
                valid_from=FinOpsService.current_cycle(),
                note="按治理优先级自动匹配，待人工确认后参与费用分摊",
            ))
            FinOpsService._audit_application(
                db, application_id=target.id, operator_id=user_id,
                action="finops_resource_binding_suggest", summary=f"发现待确认资源归属 {resource.instance_name or resource.instance_id}",
                target_type="cloud_resource", target_id=resource.id,
                detail={"mapping_source": mapping_source, "matched_pattern": matched_pattern, "tags": {key: tags.get(key) for key in ("ops:application", "ops:system", "ops:service", "ops:environment")}},
            )
            active_resource_ids.add(resource.id)
            created += 1
        diagnostics = {
            "created": created,
            "skipped": skipped,
            "ambiguous": ambiguous,
            "invalid_patterns": len(matcher.invalid_patterns),
            "timed_out_patterns": len(matcher.timed_out_patterns),
        }
        FinOpsService._audit_finops(
            db,
            operator_id=user_id,
            action="resource_binding.auto_match",
            summary="执行资源归属自动发现",
            target_type="application" if application_id is not None else "resource_binding",
            target_id=application_id,
            detail={
                **diagnostics,
                "mapping_priority": MAPPING_PRIORITY,
                "invalid_pattern_details": matcher.invalid_patterns[:20],
                "timed_out_pattern_details": matcher.timed_out_patterns[:20],
            },
        )
        db.commit()
        return diagnostics

    @staticmethod
    def confirm_binding(db: Session, *, application_id: int, binding_id: int, user_id: int) -> ApplicationResourceBinding:
        item = db.get(ApplicationResourceBinding, binding_id)
        if not item or item.application_id != application_id or item.valid_to is not None:
            raise NotFoundError("待确认资源绑定不存在")
        if item.confidence == "confirmed":
            return item
        if item.confidence != "pending":
            raise ValidationError("资源绑定状态不允许确认")
        resource = FinOpsService._lock_resource(db, item.cloud_resource_id)
        if resource is None:
            raise NotFoundError("云资源不存在")
        peers = db.execute(select(ApplicationResourceBinding).where(
            ApplicationResourceBinding.cloud_resource_id == item.cloud_resource_id,
            ApplicationResourceBinding.valid_to.is_(None),
            ApplicationResourceBinding.id != item.id,
        )).scalars().all()
        if item.ownership_type == "dedicated" and peers:
            raise ValidationError("该资源已存在其他有效归属，不能确认专属绑定")
        if any(peer.ownership_type == "dedicated" for peer in peers):
            raise ValidationError("该资源已作为专属资源归属，不能确认当前绑定")
        peer_ratio = sum(
            (_decimal(peer.allocation_ratio) for peer in peers if peer.ownership_type != "platform"),
            _ZERO,
        )
        if item.ownership_type != "platform" and peer_ratio + _decimal(item.allocation_ratio) > _ONE + _RATIO_TOLERANCE:
            raise ValidationError("确认后同一资源的有效分摊比例将超过 100%")
        item.confidence = "confirmed"
        item.confirmed_by = user_id
        item.confirmed_at = datetime.now(timezone.utc)
        FinOpsService._audit_application(
            db, application_id=application_id, operator_id=user_id,
            action="finops_resource_binding_confirm", summary="确认云资源归属关系",
            target_type="application_resource_binding", target_id=item.id,
            detail={"cloud_resource_id": item.cloud_resource_id, "mapping_source": item.mapping_source},
        )
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="resource_binding.confirm", summary="确认资源归属映射",
            target_type="resource_binding", target_id=item.id,
            detail={"application_id": application_id, "cloud_resource_id": item.cloud_resource_id},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def close_binding(db: Session, *, application_id: int, binding_id: int, user_id: int) -> ApplicationResourceBinding:
        item = db.get(ApplicationResourceBinding, binding_id)
        if not item or item.application_id != application_id:
            raise NotFoundError("应用资源绑定不存在")
        if item.valid_to is None:
            item.valid_to = FinOpsService.current_cycle()
            FinOpsService._audit_application(
                db, application_id=application_id, operator_id=user_id,
                action="finops_resource_binding_close", summary="关闭云资源归属关系",
                target_type="application_resource_binding", target_id=item.id,
                detail={"cloud_resource_id": item.cloud_resource_id, "valid_to": item.valid_to},
            )
            FinOpsService._audit_finops(
                db, operator_id=user_id, action="resource_binding.close", summary="关闭资源归属映射",
                target_type="resource_binding", target_id=item.id,
                detail={"application_id": application_id, "cloud_resource_id": item.cloud_resource_id},
            )
            db.commit()
            db.refresh(item)
        return item

    @staticmethod
    def reconciliation(db: Session, application_id: int) -> dict[str, Any]:
        requirements = FinOpsService.list_requirements(db, application_id)
        bindings = [
            item for item in FinOpsService.list_bindings(db, application_id)
            if not item["valid_to"] and item["confidence"] == "confirmed"
        ]
        actual_by_type: dict[str, int] = defaultdict(int)
        for binding in bindings:
            actual_by_type[binding["resource_type"]] += 1
        rows = []
        required_types: set[str] = set()
        for requirement in requirements:
            resource_type = requirement["resource_type"]
            required_types.add(resource_type)
            actual = actual_by_type.get(resource_type, 0)
            rows.append(
                {
                    "resource_type": resource_type,
                    "role": requirement["role"],
                    "expected": requirement["quantity"],
                    "actual": actual,
                    "required": requirement["required"],
                    "state": "matched" if actual >= requirement["quantity"] else "missing",
                }
            )
        unexpected = [binding for binding in bindings if binding["resource_type"] not in required_types]
        return {"items": rows, "unexpected_resources": unexpected}

    @staticmethod
    def application_cost_overview(db: Session, *, application_id: int, billing_cycle: str | None = None) -> dict[str, Any]:
        """Resource-level cost evidence for one application; never invents a share."""
        FinOpsService._get_application(db, application_id)
        cycle = billing_cycle or FinOpsService.current_cycle()
        bindings = db.execute(
            select(ApplicationResourceBinding).where(
                ApplicationResourceBinding.application_id == application_id,
                ApplicationResourceBinding.valid_to.is_(None),
                ApplicationResourceBinding.confidence == "confirmed",
            )
        ).scalars().all()
        resource_ids = [binding.cloud_resource_id for binding in bindings]
        if not resource_ids:
            return {"billing_cycle": cycle, "total": 0.0, "resource_count": 0, "items": [], "by_product": [], "by_cloud": [], "by_environment": []}
        rows = db.execute(
            select(CloudCostLineItem).where(
                CloudCostLineItem.billing_cycle == cycle,
                CloudCostLineItem.cloud_resource_id.in_(resource_ids),
            ).order_by(CloudCostLineItem.amount.desc())
        ).scalars().all()
        resources = {
            row.id: row for row in db.execute(select(CloudResource).where(CloudResource.id.in_(resource_ids))).scalars().all()
        }
        by_product: dict[str, Decimal] = defaultdict(Decimal)
        by_cloud: dict[str, Decimal] = defaultdict(Decimal)
        by_environment: dict[str, Decimal] = defaultdict(Decimal)
        binding_by_resource = {binding.cloud_resource_id: binding for binding in bindings}
        environment_names = {row.id: row.name for row in db.execute(select(Environment).where(Environment.application_id == application_id)).scalars().all()}
        items = []
        for row in rows:
            binding = binding_by_resource.get(row.cloud_resource_id)
            ratio = _decimal(binding.allocation_ratio) if binding and binding.ownership_type != "platform" else _ONE
            allocated_amount = _decimal(row.amount) * ratio
            by_product[row.product_name] += allocated_amount
            by_cloud[row.cloud_type] += allocated_amount
            environment_name = environment_names.get(binding.environment_id, "未指定环境") if binding else "未指定环境"
            by_environment[environment_name] += allocated_amount
            resource = resources.get(row.cloud_resource_id)
            items.append({
                "id": row.id, "resource_id": row.cloud_resource_id,
                "resource_name": resource.instance_name if resource else row.resource_identifier,
                "resource_identifier": row.resource_identifier, "resource_type": resource.resource_type if resource else None,
                "cloud_type": row.cloud_type, "product_name": row.product_name, "region": row.region,
                "application_service_id": binding.application_service_id if binding else None,
                "environment_id": binding.environment_id if binding else None,
                "environment": environment_name,
                "allocation_ratio": ratio,
                "billing_date": row.billing_date, "amount": _money_output(allocated_amount), "currency": row.currency,
            })
        return {
            "billing_cycle": cycle, "total": _money_output(sum(by_product.values(), _ZERO)),
            "resource_count": len(set(row.cloud_resource_id for row in rows if row.cloud_resource_id is not None)),
            "items": items,
            "by_product": [{"name": name, "amount": _money_output(amount)} for name, amount in sorted(by_product.items(), key=lambda item: item[1], reverse=True)],
            "by_cloud": [{"cloud_type": cloud_type, "amount": _money_output(amount)} for cloud_type, amount in sorted(by_cloud.items(), key=lambda item: item[1], reverse=True)],
            "by_environment": [{"name": name, "amount": _money_output(amount)} for name, amount in sorted(by_environment.items(), key=lambda item: item[1], reverse=True)],
        }

    @staticmethod
    def business_system_cost_detail(db: Session, *, system_id: int, billing_cycle: str | None = None) -> dict[str, Any]:
        system = db.get(BusinessSystem, system_id)
        if not system:
            raise NotFoundError("业务系统不存在")
        cycle = billing_cycle or FinOpsService.current_cycle()
        applications = db.execute(select(Application).where(
            Application.business_system_id == system_id,
            Application.status == "active",
        ).order_by(Application.name)).scalars().all()
        app_items = []
        total = _ZERO
        for application in applications:
            cost = FinOpsService.application_cost_overview(db, application_id=application.id, billing_cycle=cycle)
            total += _decimal(cost["total"])
            app_items.append({
                "application_id": application.id,
                "application": application.name,
                "owner_id": application.owner_id,
                "department": application.department,
                "cost_center_code": application.cost_center_code,
                "criticality": application.criticality,
                **cost,
            })
        return {
            "billing_cycle": cycle,
            "business_system_id": system.id,
            "business_system": system.name,
            "department": system.department,
            "cost_center_code": system.cost_center_code,
            "total": _money_output(total),
            "applications": sorted(app_items, key=lambda item: item["total"], reverse=True),
        }

    @staticmethod
    def _rule_matches(
        db: Session,
        rule: CostAllocationRule,
        cost: CloudResourceCost | CloudCostLineItem,
        cycle: str,
        resource_tags: dict[int, dict[str, Any]] | None = None,
    ) -> bool:
        if rule.status != "active":
            return False
        if rule.valid_from and cycle < rule.valid_from:
            return False
        if rule.valid_to and cycle > rule.valid_to:
            return False
        matches = (
            (rule.account_id is None or rule.account_id == cost.account_id)
            and (rule.cloud_type is None or rule.cloud_type == cost.cloud_type)
            and (rule.product_name is None or rule.product_name == cost.product_name)
        )
        if not matches:
            return False
        if rule.allocation_method != "tag_ratio":
            return True
        expected = (rule.rule_definition or {}).get("tags") or {}
        raw = getattr(cost, "raw_data", None) or {}
        source_tags = raw.get("tags") or raw.get("Tags") or {}
        if isinstance(source_tags, list):
            source_tags = {
                str(item.get("Key") or item.get("key")): item.get("Value") or item.get("value")
                for item in source_tags
                if isinstance(item, dict) and (item.get("Key") or item.get("key"))
            }
        normalized = {str(key).lower(): str(value) for key, value in source_tags.items()} if isinstance(source_tags, dict) else {}
        resource_id = getattr(cost, "cloud_resource_id", None)
        if resource_id:
            if resource_tags is None:
                resource = db.get(CloudResource, resource_id)
                tags = resource.tags if resource else {}
            else:
                tags = resource_tags.get(resource_id, {})
            normalized.update({str(key).lower(): str(value) for key, value in (tags or {}).items()})
        return bool(expected) and all(normalized.get(str(key).lower()) == str(value) for key, value in expected.items())

    @staticmethod
    def _apply_rules(
        *,
        db: Session,
        rules: list[CostAllocationRule],
        cost: CloudResourceCost | CloudCostLineItem,
        cycle: str,
        apps: dict[int, Application],
        amounts: dict[int, Decimal],
        scope_amounts: dict[str, Decimal],
        resource_tags: dict[int, dict[str, Any]] | None = None,
        usage_ratios: dict[int, Decimal | None] | None = None,
        observed_at: datetime | None = None,
        evidence: list[dict[str, Any]] | None = None,
        source_summary: dict[str, Any] | None = None,
    ) -> Decimal:
        """Allocate a remaining amount through ordered product/account rules."""
        cost_amount = _decimal(cost.amount)
        sign = Decimal("-1") if cost_amount < 0 else Decimal("1")
        remaining_abs = abs(cost_amount)
        for rule in rules:
            if remaining_abs <= 0 or not FinOpsService._rule_matches(
                db, rule, cost, cycle, resource_tags=resource_tags
            ):
                continue
            if rule.allocation_method == "unallocated":
                break
            system_id = rule.business_system_id
            if system_id is None and rule.application_id:
                application = apps.get(rule.application_id)
                system_id = application.business_system_id if application else None
            if system_id is None and rule.allocation_method != "platform":
                continue
            ratio = _decimal(rule.allocation_ratio)
            if rule.allocation_method == "usage_ratio":
                definition = rule.rule_definition or {}
                usage_value = definition.get("usage_value")
                total_usage = definition.get("total_usage")
                if usage_value is not None and total_usage:
                    usage = _decimal(usage_value)
                    total = _decimal(total_usage)
                    ratio = min(max(usage / total, _ZERO), _ONE)
                else:
                    metric_name = definition.get("metric_name")
                    resource_ids = definition.get("resource_ids") or []
                    total_resource_ids = definition.get("total_resource_ids") or []
                    if not metric_name or not resource_ids or not total_resource_ids:
                        continue
                    if usage_ratios is None:
                        usage_ratios = {}
                    if rule.id not in usage_ratios:
                        cutoff = (observed_at or datetime.now(timezone.utc)) - timedelta(
                            days=int(definition.get("window_days") or 30)
                        )
                        # Read both populations in one query. Keep separate
                        # conditions: numerator IDs need not be a denominator subset.
                        usage, total = db.execute(select(
                            func.coalesce(func.sum(case((
                                CloudResourceMonitor.resource_id.in_(resource_ids),
                                CloudResourceMonitor.metric_value,
                            ), else_=0)), 0),
                            func.coalesce(func.sum(case((
                                CloudResourceMonitor.resource_id.in_(total_resource_ids),
                                CloudResourceMonitor.metric_value,
                            ), else_=0)), 0),
                        ).where(
                            CloudResourceMonitor.resource_id.in_(set(resource_ids) | set(total_resource_ids)),
                            CloudResourceMonitor.metric_name == metric_name,
                            CloudResourceMonitor.collected_at >= cutoff,
                        )).one()
                        usage, total = _decimal(usage), _decimal(total)
                        usage_ratios[rule.id] = min(max(usage / total, _ZERO), _ONE) if total > 0 else None
                    ratio = usage_ratios[rule.id]
                    if ratio is None:
                        continue
            allocated_abs = min(remaining_abs, abs(cost_amount) * ratio)
            allocated = sign * allocated_abs
            allocation_scope = "platform" if rule.allocation_method == "platform" else "business_system"
            if allocation_scope == "platform":
                scope_amounts["platform"] += allocated
            else:
                amounts[system_id] += allocated
            if evidence is not None:
                evidence.append({
                    "business_system_id": system_id,
                    "amount": allocated,
                    "allocation_scope": allocation_scope,
                    "source_summary": {**(source_summary or {}), "allocation_method": rule.allocation_method, "rule_id": rule.id},
                })
            remaining_abs -= allocated_abs
        return sign * remaining_abs

    @staticmethod
    def cost_breakdown(
        db: Session,
        *,
        billing_cycle: str | None = None,
        include_evidence: bool = False,
        system_ids: set[int] | None = None,
        application_ids: set[int] | None = None,
        environment_ids: set[int] | None = None,
        cloud_types: set[str] | None = None,
        currency: str | None = None,
    ) -> dict[str, Any]:
        cycle = billing_cycle or FinOpsService.current_cycle()
        system_stmt = select(BusinessSystem).where(BusinessSystem.status == "active")
        # Request-local only: a subsequent allocation observes new samples.
        usage_ratios: dict[int, Decimal | None] = {}
        observed_at = datetime.now(timezone.utc)
        app_stmt = select(Application)
        rule_stmt = select(CostAllocationRule).where(CostAllocationRule.status == "active")
        if system_ids is not None:
            system_stmt = system_stmt.where(BusinessSystem.id.in_(system_ids))
            app_stmt = app_stmt.where(Application.business_system_id.in_(system_ids))
            rule_stmt = rule_stmt.where(
                (CostAllocationRule.business_system_id.in_(system_ids))
                | CostAllocationRule.application_id.in_(select(Application.id).where(Application.business_system_id.in_(system_ids)))
            )
        if application_ids is not None:
            app_stmt = app_stmt.where(Application.id.in_(application_ids))
            rule_stmt = rule_stmt.where(
                CostAllocationRule.application_id.in_(application_ids)
                | CostAllocationRule.business_system_id.in_(select(Application.business_system_id).where(Application.id.in_(application_ids)))
            )
        systems = db.execute(system_stmt).scalars().all()
        apps = {item.id: item for item in db.execute(app_stmt).scalars().all()}
        rules = db.execute(rule_stmt.order_by(CostAllocationRule.priority, CostAllocationRule.id)).scalars().all()
        names = {item.id: item.name for item in systems}
        amounts: dict[int, Decimal] = defaultdict(lambda: _ZERO)
        scope_amounts: dict[str, Decimal] = defaultdict(lambda: _ZERO)
        unallocated = _ZERO
        allocation_evidence: list[dict[str, Any]] | None = [] if include_evidence else None
        active_bindings = db.execute(
            select(ApplicationResourceBinding)
            .where(ApplicationResourceBinding.valid_to.is_(None), ApplicationResourceBinding.confidence == "confirmed")
            .order_by(ApplicationResourceBinding.id)
        ).scalars().all()
        if system_ids is not None:
            active_bindings = [binding for binding in active_bindings if binding.application_id in apps]
        if application_ids is not None:
            active_bindings = [binding for binding in active_bindings if binding.application_id in application_ids]
        if environment_ids is not None:
            active_bindings = [binding for binding in active_bindings if binding.environment_id in environment_ids]
        bindings_by_resource: dict[int, list[ApplicationResourceBinding]] = defaultdict(list)
        for binding in active_bindings:
            bindings_by_resource[binding.cloud_resource_id].append(binding)

        line_stmt = select(CloudCostLineItem).where(CloudCostLineItem.billing_cycle == cycle)
        product_stmt = select(CloudResourceCost).where(
            CloudResourceCost.billing_cycle == cycle,
            CloudResourceCost.is_deleted.is_(False),
        )
        if currency:
            line_stmt = line_stmt.where(CloudCostLineItem.currency == currency)
            product_stmt = product_stmt.where(CloudResourceCost.currency == currency)
        if system_ids is not None:
            resource_ids = set(bindings_by_resource)
            line_stmt = line_stmt.where(CloudCostLineItem.cloud_resource_id.in_(resource_ids))
            # Product-level summaries cannot be safely attributed to a scoped user.
            product_stmt = product_stmt.where(CloudResourceCost.id < 0)
        if application_ids is not None or environment_ids is not None:
            resource_ids = set(bindings_by_resource)
            line_stmt = line_stmt.where(CloudCostLineItem.cloud_resource_id.in_(resource_ids))
            product_stmt = product_stmt.where(CloudResourceCost.id < 0)
        if cloud_types:
            line_stmt = line_stmt.where(CloudCostLineItem.cloud_type.in_(cloud_types))
            product_stmt = product_stmt.where(CloudResourceCost.cloud_type.in_(cloud_types))
        line_items = db.execute(line_stmt).scalars().all()
        product_costs = db.execute(product_stmt).scalars().all()
        line_account_currencies = {(item.account_id, item.currency) for item in line_items}
        effective_product_costs = [
            item for item in product_costs
            if (item.account_id, item.currency) not in line_account_currencies
        ]
        currencies = {item.currency for item in (*line_items, *effective_product_costs)}
        if len(currencies) > 1:
            raise ValidationError("账期包含多个币种，请指定 currency 分别查询")
        result_currency = currency or (next(iter(currencies)) if currencies else "CNY")
        tagged_resource_ids = {
            resource_id
            for item in line_items
            if (resource_id := item.cloud_resource_id) is not None
        } if any(rule.allocation_method == "tag_ratio" for rule in rules) else set()
        resource_tags = {
            resource_id: tags or {}
            for resource_id, tags in db.execute(
                select(CloudResource.id, CloudResource.tags).where(
                    CloudResource.id.in_(tagged_resource_ids)
                )
            ).all()
        } if tagged_resource_ids else {}

        # An account with any persisted resource bill is represented by those
        # lines only. This prevents product summaries and resource bills from
        # being counted twice during the transition to resource-level billing.
        direct_allocated = _ZERO
        for line in line_items:
            line_amount = _decimal(line.amount)
            sign = Decimal("-1") if line_amount < 0 else Decimal("1")
            remaining_abs = abs(line_amount)
            for binding in bindings_by_resource.get(line.cloud_resource_id or -1, []):
                if binding.ownership_type == "platform":
                    allocated_abs = min(remaining_abs, abs(line_amount) * _decimal(binding.allocation_ratio))
                    allocated = sign * allocated_abs
                    scope_amounts["platform"] += allocated
                    if allocation_evidence is not None:
                        allocation_evidence.append({
                            "business_system_id": None,
                            "amount": allocated,
                            "allocation_scope": "platform",
                            "source_summary": {
                                "allocation_method": "resource_binding",
                                "binding_id": binding.id,
                                "line_item_id": line.id,
                                "cloud_resource_id": line.cloud_resource_id,
                            },
                        })
                    remaining_abs -= allocated_abs
                    continue
                application = apps.get(binding.application_id)
                system_id = application.business_system_id if application else None
                if system_id is None or remaining_abs <= 0:
                    continue
                allocated_abs = min(remaining_abs, abs(line_amount) * _decimal(binding.allocation_ratio))
                allocated = sign * allocated_abs
                amounts[system_id] += allocated
                direct_allocated += allocated
                if allocation_evidence is not None:
                    allocation_evidence.append({
                        "business_system_id": system_id,
                        "amount": allocated,
                        "allocation_scope": "business_system",
                        "source_summary": {
                            "allocation_method": "resource_binding",
                            "binding_id": binding.id,
                            "line_item_id": line.id,
                            "cloud_resource_id": line.cloud_resource_id,
                            "resource_identifier": line.resource_identifier,
                        },
                    })
                remaining_abs -= allocated_abs
            remaining = sign * remaining_abs
            if remaining:
                # Reuse ordered governance rules for the unbound part of a
                # resource bill, never overwrite the direct ownership mapping.
                proxy = CloudCostLineItem(
                    account_id=line.account_id,
                    cloud_type=line.cloud_type,
                    billing_cycle=line.billing_cycle,
                    provider_bill_id=line.provider_bill_id,
                    cloud_resource_id=line.cloud_resource_id,
                    resource_identifier=line.resource_identifier,
                    product_name=line.product_name,
                    amount=remaining,
                    raw_data=line.raw_data,
                )
                rule_remaining = FinOpsService._apply_rules(
                    db=db, rules=rules, cost=proxy, cycle=cycle, apps=apps, amounts=amounts, scope_amounts=scope_amounts,
                    resource_tags=resource_tags,
                    usage_ratios=usage_ratios, observed_at=observed_at,
                    evidence=allocation_evidence,
                    source_summary={"line_item_id": line.id, "cloud_resource_id": line.cloud_resource_id, "resource_identifier": line.resource_identifier},
                )
                unallocated += rule_remaining
                if allocation_evidence is not None and rule_remaining:
                    allocation_evidence.append({"business_system_id": None, "amount": rule_remaining, "allocation_scope": "unallocated", "source_summary": {"line_item_id": line.id, "reason": "未确认资源归属或未命中规则"}})

        for cost in effective_product_costs:
            rule_remaining = FinOpsService._apply_rules(
                db=db, rules=rules, cost=cost, cycle=cycle, apps=apps, amounts=amounts, scope_amounts=scope_amounts,
                resource_tags=resource_tags,
                usage_ratios=usage_ratios, observed_at=observed_at,
                evidence=allocation_evidence,
                source_summary={"product_cost_id": cost.id, "account_id": cost.account_id, "product_name": cost.product_name},
            )
            unallocated += rule_remaining
            if allocation_evidence is not None and rule_remaining:
                allocation_evidence.append({"business_system_id": None, "amount": rule_remaining, "allocation_scope": "unallocated", "source_summary": {"product_cost_id": cost.id, "reason": "未命中分摊规则"}})
        items = [
            {"business_system_id": item.id, "business_system": item.name, "amount": _money_output(amounts[item.id])}
            for item in systems
        ]
        items.sort(key=lambda row: row["amount"], reverse=True)
        resource_total = sum((_decimal(item.amount) for item in line_items), _ZERO)
        product_total = sum((_decimal(item.amount) for item in effective_product_costs), _ZERO)
        total = resource_total + product_total
        business_allocated = sum(amounts.values())
        platform_allocated = scope_amounts["platform"]
        allocated_total = business_allocated + platform_allocated
        if total != allocated_total + unallocated:
            raise RuntimeError("FinOps allocation does not balance with source bills")
        result = {
            "billing_cycle": cycle,
            "currency": result_currency,
            "total": _money_output(total),
            "allocated": _money_output(allocated_total),
            "business_allocated": _money_output(business_allocated),
            "platform": _money_output(platform_allocated),
            "unallocated": _money_output(unallocated),
            "allocation_coverage": float(((allocated_total / total * 100) if total else _ZERO).quantize(_DISPLAY_MONEY, rounding=ROUND_HALF_UP)),
            "resource_billed": _money_output(resource_total),
            "product_billed": _money_output(product_total),
            "direct_resource_allocated": _money_output(direct_allocated),
            "resource_line_count": len(line_items),
            "items": items,
        }
        if allocation_evidence is not None:
            for item in allocation_evidence:
                item["currency"] = result_currency
            result["allocation_evidence"] = allocation_evidence
        return result

    @staticmethod
    def executive_summary(
        db: Session,
        *,
        billing_cycle: str | None = None,
        system_ids: set[int] | None = None,
        application_ids: set[int] | None = None,
        environment_ids: set[int] | None = None,
        cloud_types: set[str] | None = None,
        currency: str | None = None,
    ) -> dict[str, Any]:
        breakdown = FinOpsService.cost_breakdown(
            db, billing_cycle=billing_cycle, include_evidence=True, system_ids=system_ids,
            application_ids=application_ids, environment_ids=environment_ids, cloud_types=cloud_types,
            currency=currency,
        )
        cycle = breakdown["billing_cycle"]
        line_stmt = select(CloudCostLineItem).where(CloudCostLineItem.billing_cycle == cycle)
        if system_ids is not None or application_ids is not None or environment_ids is not None:
            binding_filters = [
                ApplicationResourceBinding.valid_to.is_(None),
                ApplicationResourceBinding.confidence == "confirmed",
            ]
            if system_ids is not None:
                binding_filters.append(Application.business_system_id.in_(system_ids))
            if application_ids is not None:
                binding_filters.append(Application.id.in_(application_ids))
            if environment_ids is not None:
                binding_filters.append(ApplicationResourceBinding.environment_id.in_(environment_ids))
            allowed_resources = select(ApplicationResourceBinding.cloud_resource_id).join(
                Application, Application.id == ApplicationResourceBinding.application_id
            ).where(*binding_filters)
            line_stmt = line_stmt.where(CloudCostLineItem.cloud_resource_id.in_(allowed_resources))
        if cloud_types:
            line_stmt = line_stmt.where(CloudCostLineItem.cloud_type.in_(cloud_types))
        line_items = db.execute(line_stmt).scalars().all()
        line_accounts = {item.account_id for item in line_items}
        cloud_amounts: dict[str, Decimal] = defaultdict(lambda: _ZERO)
        for item in line_items:
            cloud_amounts[item.cloud_type] += _decimal(item.amount)
        resource_ids = {item.cloud_resource_id for item in line_items if item.cloud_resource_id is not None}
        environment_amounts: dict[str, Decimal] = defaultdict(lambda: _ZERO)
        if resource_ids:
            binding_stmt = select(ApplicationResourceBinding).where(
                ApplicationResourceBinding.cloud_resource_id.in_(resource_ids),
                ApplicationResourceBinding.valid_to.is_(None),
                ApplicationResourceBinding.confidence == "confirmed",
                ApplicationResourceBinding.environment_id.is_not(None),
            )
            if system_ids is not None:
                binding_stmt = binding_stmt.join(
                    Application, Application.id == ApplicationResourceBinding.application_id
                ).where(Application.business_system_id.in_(system_ids))
            if application_ids is not None:
                binding_stmt = binding_stmt.where(ApplicationResourceBinding.application_id.in_(application_ids))
            if environment_ids is not None:
                binding_stmt = binding_stmt.where(ApplicationResourceBinding.environment_id.in_(environment_ids))
            environment_bindings: dict[int, list[ApplicationResourceBinding]] = defaultdict(list)
            for binding in db.execute(binding_stmt).scalars().all():
                environment_bindings[binding.cloud_resource_id].append(binding)
            environment_names = {
                row.id: row.name
                for row in db.execute(select(Environment).where(Environment.id.in_({
                    binding.environment_id
                    for bindings in environment_bindings.values()
                    for binding in bindings
                    if binding.environment_id is not None
                }))).scalars().all()
            }
            for item in line_items:
                bindings = environment_bindings.get(item.cloud_resource_id, [])
                ratio_total = sum(
                    (max(_decimal(binding.allocation_ratio), _ZERO) for binding in bindings),
                    _ZERO,
                )
                normalizer = max(ratio_total, _ONE)
                for binding in bindings:
                    name = environment_names.get(binding.environment_id)
                    if name:
                        environment_amounts[name] += (
                            _decimal(item.amount)
                            * max(_decimal(binding.allocation_ratio), _ZERO)
                            / normalizer
                        )
        product_stmt = select(CloudResourceCost).where(
                CloudResourceCost.billing_cycle == cycle,
                CloudResourceCost.is_deleted.is_(False),
            )
        if system_ids is not None or application_ids is not None or environment_ids is not None:
            product_stmt = product_stmt.where(CloudResourceCost.id < 0)
        if cloud_types:
            product_stmt = product_stmt.where(CloudResourceCost.cloud_type.in_(cloud_types))
        for item in db.execute(product_stmt).scalars().all():
            if item.account_id not in line_accounts:
                cloud_amounts[item.cloud_type] += _decimal(item.amount)
        by_cloud = [
            {"cloud_type": cloud_type, "amount": _money_output(amount)}
            for cloud_type, amount in sorted(cloud_amounts.items(), key=lambda item: item[1], reverse=True)
        ]
        environment_total = sum(environment_amounts.values())
        by_environment = [
            {
                "environment": environment,
                "amount": _money_output(amount),
                "share": float((amount / environment_total * 100).quantize(_DISPLAY_MONEY, rounding=ROUND_HALF_UP)) if environment_total else 0.0,
            }
            for environment, amount in sorted(environment_amounts.items(), key=lambda item: item[1], reverse=True)
        ]
        resource_count_stmt = select(func.count(CloudResource.id)).where(CloudResource.inventory_state == "active")
        if system_ids is not None or application_ids is not None or environment_ids is not None:
            resource_count_stmt = resource_count_stmt.where(CloudResource.id.in_(allowed_resources))
        active_resources = int(db.scalar(resource_count_stmt) or 0)
        bound_resources = int(
            db.scalar(
                select(func.count(func.distinct(ApplicationResourceBinding.cloud_resource_id))).where(
                    ApplicationResourceBinding.valid_to.is_(None),
                    ApplicationResourceBinding.confidence == "confirmed",
                    *([ApplicationResourceBinding.cloud_resource_id.in_(allowed_resources)] if (system_ids is not None or application_ids is not None or environment_ids is not None) else []),
                )
            )
            or 0
        )
        recommendation_stmt = select(FinOpsRecommendation.status, func.count(FinOpsRecommendation.id))
        budget_stmt = select(FinOpsBudget).where(FinOpsBudget.billing_cycle == cycle, FinOpsBudget.status == "active")
        if system_ids is not None:
            recommendation_stmt = recommendation_stmt.join(Application, Application.id == FinOpsRecommendation.application_id).where(Application.business_system_id.in_(system_ids))
            budget_stmt = budget_stmt.where(or_(
                (FinOpsBudget.scope_type == "business_system") & FinOpsBudget.scope_id.in_(system_ids),
                (FinOpsBudget.scope_type == "department") & FinOpsBudget.scope_id.in_(system_ids),
                (FinOpsBudget.scope_type == "application") & FinOpsBudget.scope_id.in_(
                    select(Application.id).where(Application.business_system_id.in_(system_ids))
                ),
            ))
        recommendation_stats = dict(db.execute(recommendation_stmt.group_by(FinOpsRecommendation.status)).all())
        budgets = db.execute(budget_stmt).scalars().all()
        amount_by_system = {item["business_system_id"]: _decimal(item["amount"]) for item in breakdown["items"]}
        name_by_system = {item["business_system_id"]: item["business_system"] for item in breakdown["items"]}
        systems_by_id = {row.id: row for row in db.execute(select(BusinessSystem)).scalars().all()}
        department_amounts: dict[str, Decimal] = defaultdict(lambda: _ZERO)
        for system_id, amount in amount_by_system.items():
            system = systems_by_id.get(system_id)
            if system and system.department:
                department_amounts[system.department] += amount
        applications_by_id = {
            row.id: row
            for row in db.execute(select(Application).where(Application.id.in_({
                budget.scope_id for budget in budgets if budget.scope_type == "application"
            }))).scalars().all()
        }
        budget_alerts = []
        for budget in budgets:
            if budget.scope_type == "business_system":
                actual = amount_by_system.get(budget.scope_id, _ZERO)
                scope_name = name_by_system.get(budget.scope_id) or f"业务系统 {budget.scope_id}"
            elif budget.scope_type == "application":
                application = applications_by_id.get(budget.scope_id)
                actual = _decimal(FinOpsService.application_cost_overview(
                    db, application_id=budget.scope_id, billing_cycle=cycle
                )["total"]) if application else _ZERO
                scope_name = application.name if application else f"应用 {budget.scope_id}"
            elif budget.scope_type == "department":
                anchor = systems_by_id.get(budget.scope_id)
                department = anchor.department if anchor else None
                actual = department_amounts.get(department, _ZERO) if department else _ZERO
                scope_name = department or f"部门范围 {budget.scope_id}"
            else:
                continue
            budget_amount = _decimal(budget.amount)
            threshold = _decimal(budget.alert_threshold)
            ratio = actual / budget_amount if budget_amount else _ZERO
            budget_alerts.append({
                "budget_id": budget.id, "scope_type": budget.scope_type, "scope_id": budget.scope_id, "budget": budget.amount,
                "actual": _money_output(actual), "ratio": float(ratio.quantize(_DISPLAY_RATIO, rounding=ROUND_HALF_UP)),
                "scope_name": scope_name,
                "threshold": budget.alert_threshold, "status": "exceeded" if ratio >= _ONE else "warning" if ratio >= threshold else "normal",
            })
        today = datetime.now(timezone.utc).date()
        try:
            cycle_year, cycle_month = (int(part) for part in cycle.split("-", 1))
            days_in_cycle = monthrange(cycle_year, cycle_month)[1]
            elapsed_days = min(days_in_cycle, today.day) if (today.year, today.month) == (cycle_year, cycle_month) else days_in_cycle
        except ValueError:
            days_in_cycle = elapsed_days = 1
        current_total = _decimal(breakdown["total"])
        forecast = current_total / Decimal(elapsed_days) * Decimal(days_in_cycle) if elapsed_days else current_total
        cycle_start = datetime.strptime(f"{cycle}-01", "%Y-%m-%d").replace(tzinfo=timezone.utc)
        previous_cycle = (cycle_start - timedelta(days=1)).strftime("%Y-%m")
        previous = FinOpsService.cost_breakdown(
            db, billing_cycle=previous_cycle, system_ids=system_ids,
            application_ids=application_ids, environment_ids=environment_ids, cloud_types=cloud_types,
        )
        previous_total = _decimal(previous["total"])
        month_over_month = (
            (current_total - previous_total) / previous_total * 100
            if previous_total else _ZERO
        )
        recommendation_rows_stmt = select(FinOpsRecommendation)
        if system_ids is not None:
            recommendation_rows_stmt = recommendation_rows_stmt.join(
                Application, Application.id == FinOpsRecommendation.application_id
            ).where(Application.business_system_id.in_(system_ids))
        recommendation_rows = db.execute(recommendation_rows_stmt).scalars().all()
        estimated_saving = sum(
            (_decimal(item.estimated_monthly_saving) for item in recommendation_rows if item.status in {"open", "approved"}),
            _ZERO,
        )
        verified_saving = sum(
            (_decimal(item.verified_saving) for item in recommendation_rows if item.status == "verified"),
            _ZERO,
        )
        now = datetime.now(timezone.utc)
        overdue_count = sum(1 for item in recommendation_rows if item.due_at and item.due_at < now and item.status != "verified")
        budget_total = sum((_decimal(item.amount) for item in budgets), _ZERO)
        budget_variance = forecast - budget_total if budget_total else _ZERO
        cost_anomalies = []
        if previous["total"] and abs(month_over_month) >= 20:
            cost_anomalies.append({
                "type": "month_over_month",
                "severity": "high" if abs(month_over_month) >= 50 else "medium",
                "change_percent": float(month_over_month.quantize(_DISPLAY_MONEY, rounding=ROUND_HALF_UP)),
                "current": breakdown["total"],
                "baseline": previous["total"],
            })
        return {
            **breakdown,
            "by_cloud": by_cloud,
            "by_environment": by_environment,
            "top_business_systems": breakdown["items"][:10],
            "business_system_count": len(breakdown["items"]),
            "active_resource_count": active_resources,
            "bound_resource_count": bound_resources,
            "unbound_resource_count": max(active_resources - bound_resources, 0),
            "recommendations": recommendation_stats,
            "budget_total": _money_output(budget_total),
            "budget_variance": _money_output(budget_variance),
            "budget_alerts": sorted(budget_alerts, key=lambda item: item["ratio"], reverse=True),
            "budget_warning_count": sum(1 for item in budget_alerts if item["status"] in {"warning", "exceeded"}),
            "month_end_forecast": _money_output(forecast),
            "forecast_basis_days": elapsed_days,
            "previous_cycle": previous_cycle,
            "previous_total": previous["total"],
            "month_over_month": float(month_over_month.quantize(_DISPLAY_MONEY, rounding=ROUND_HALF_UP)),
            "cost_anomalies": cost_anomalies,
            "estimated_saving": _money_output(estimated_saving),
            "verified_saving": _money_output(verified_saving),
            "overdue_recommendation_count": overdue_count,
            "recommendation_progress": round(
                sum(1 for item in recommendation_rows if item.status in {"executed", "verified"}) / len(recommendation_rows) * 100, 2
            ) if recommendation_rows else 0.0,
        }

    @staticmethod
    def dispatch_budget_alerts(
        db: Session,
        *,
        billing_cycle: str | None = None,
        user_id: int,
    ) -> dict[str, Any]:
        """Deliver opted-in budget warnings once per channel and budget each UTC day."""
        summary = FinOpsService.executive_summary(db, billing_cycle=billing_cycle)
        alerts = [item for item in summary["budget_alerts"] if item["status"] in {"warning", "exceeded"}]
        channels = db.execute(select(MonitorNotification).where(
            MonitorNotification.is_deleted.is_(False),
            MonitorNotification.enabled.is_(True),
        )).scalars().all()
        channels = [channel for channel in channels if bool((channel.policy or {}).get("finops_budget"))]
        day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        annotations = db.execute(select(MonitorAnnotation).where(
            MonitorAnnotation.event_type == "finops.budget.notification",
            MonitorAnnotation.event_time >= day_start,
        )).scalars().all()
        delivered_pairs = {
            (row.scope_id, int((row.payload or {}).get("budget_id")))
            for row in annotations
            if (row.payload or {}).get("delivered") and (row.payload or {}).get("budget_id") is not None
        }
        results: list[dict[str, Any]] = []
        for channel in channels:
            for alert in alerts:
                pair = (channel.id, int(alert["budget_id"]))
                if pair in delivered_pairs:
                    results.append({"channel_id": channel.id, "budget_id": alert["budget_id"], "status": "deduplicated"})
                    continue
                ratio_percent = float(alert["ratio"]) * 100
                payload = {
                    "subject": f"[FinOps] {alert['scope_name']} 预算{('超支' if alert['status'] == 'exceeded' else '预警')}",
                    "message": (
                        f"账期: {summary['billing_cycle']}\n"
                        f"对象: {alert['scope_name']}\n"
                        f"预算: {float(alert['budget']):.2f} CNY\n"
                        f"实际: {float(alert['actual']):.2f} CNY\n"
                        f"使用率: {ratio_percent:.1f}%\n"
                        f"预警阈值: {float(alert['threshold']) * 100:.1f}%"
                    ),
                }
                delivered = False
                error = None
                try:
                    send_notification(channel, payload)
                    channel.last_error = None
                    delivered = True
                    delivered_pairs.add(pair)
                except Exception as exc:  # noqa: BLE001
                    error = str(exc)
                    channel.last_error = error
                db.add(MonitorAnnotation(
                    event_time=datetime.now(timezone.utc),
                    event_type="finops.budget.notification",
                    title=payload["subject"],
                    description=payload["message"],
                    scope_type="notification",
                    scope_id=channel.id,
                    payload={
                        "budget_id": alert["budget_id"], "billing_cycle": summary["billing_cycle"],
                        "status": alert["status"], "delivered": delivered, "error": error,
                    },
                    created_by=user_id,
                    updated_by=user_id,
                ))
                results.append({
                    "channel_id": channel.id, "budget_id": alert["budget_id"],
                    "status": "delivered" if delivered else "failed", "error": error,
                })
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="budget.notify", summary=f"发送 {summary['billing_cycle']} 预算预警",
            target_type="budget", detail={"alerts": len(alerts), "channels": len(channels), "results": results},
        )
        db.commit()
        return {
            "billing_cycle": summary["billing_cycle"], "alert_count": len(alerts),
            "channel_count": len(channels), "items": results,
        }

    @staticmethod
    def list_allocation_rules(db: Session) -> list[dict[str, Any]]:
        rows = db.execute(select(CostAllocationRule).order_by(CostAllocationRule.status, CostAllocationRule.priority, CostAllocationRule.id)).scalars().all()
        return [
            {
                "id": row.id,
                "name": row.name,
                "status": row.status,
                "priority": row.priority,
                "allocation_method": row.allocation_method,
                "business_system_id": row.business_system_id,
                "application_id": row.application_id,
                "account_id": row.account_id,
                "cloud_type": row.cloud_type,
                "product_name": row.product_name,
                "allocation_ratio": row.allocation_ratio,
                "valid_from": row.valid_from,
                "valid_to": row.valid_to,
            }
            for row in rows
        ]

    @staticmethod
    def recalculate_allocations(db: Session, *, billing_cycle: str, user_id: int, note: str | None = None) -> dict[str, Any]:
        """Persist a versioned allocation snapshot without changing historical runs."""
        breakdown = FinOpsService.cost_breakdown(db, billing_cycle=billing_cycle, include_evidence=True)
        evidence = breakdown["allocation_evidence"]
        exact_total = sum((_decimal(item["amount"]) for item in evidence), _ZERO)
        exact_unallocated = sum(
            (_decimal(item["amount"]) for item in evidence if item["allocation_scope"] == "unallocated"),
            _ZERO,
        )
        exact_allocated = exact_total - exact_unallocated
        current_version = db.scalar(
            select(func.max(FinOpsAllocationRun.calculation_version)).where(
                FinOpsAllocationRun.billing_cycle == billing_cycle
            )
        ) or 0
        run = FinOpsAllocationRun(
            billing_cycle=billing_cycle,
            currency=breakdown["currency"],
            calculation_version=int(current_version) + 1,
            source_line_count=int(breakdown["resource_line_count"]),
            source_product_count=int(sum(1 for _ in db.execute(
                select(CloudResourceCost.id).where(
                    CloudResourceCost.billing_cycle == billing_cycle,
                    CloudResourceCost.is_deleted.is_(False),
                )
            ).scalars())),
            total_amount=exact_total,
            allocated_amount=exact_allocated,
            unallocated_amount=exact_unallocated,
            calculation_note=note,
            created_by=user_id,
        )
        db.add(run)
        db.flush()
        for item in evidence:
            if not item["amount"]:
                continue
            db.add(FinOpsAllocationResult(
                allocation_run_id=run.id,
                business_system_id=item["business_system_id"],
                amount=_decimal(item["amount"]),
                currency=breakdown["currency"],
                allocation_scope=item["allocation_scope"],
                source_summary=item["source_summary"],
            ))
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="allocation.recalculate",
            summary=f"重算 {billing_cycle} 费用分摊",
            target_type="allocation_run", target_id=run.id,
            detail={"version": run.calculation_version, "total": run.total_amount, "allocated": run.allocated_amount, "unallocated": run.unallocated_amount},
        )
        db.commit()
        return {
            "run_id": run.id,
            "billing_cycle": run.billing_cycle,
            "currency": run.currency,
            "calculation_version": run.calculation_version,
            "total": run.total_amount,
            "allocated": run.allocated_amount,
            "unallocated": run.unallocated_amount,
        }

    @staticmethod
    def list_allocation_runs(db: Session, *, billing_cycle: str | None = None, page: int | None = None, page_size: int = 10) -> list[dict[str, Any]] | dict[str, Any]:
        stmt = select(FinOpsAllocationRun).order_by(FinOpsAllocationRun.billing_cycle.desc(), FinOpsAllocationRun.calculation_version.desc())
        if billing_cycle:
            stmt = stmt.where(FinOpsAllocationRun.billing_cycle == billing_cycle)
        total = None
        if page is not None:
            total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
            stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        else:
            stmt = stmt.limit(100)
        items = [
            {
                "id": run.id, "billing_cycle": run.billing_cycle, "currency": run.currency, "calculation_version": run.calculation_version,
                "source_line_count": run.source_line_count, "source_product_count": run.source_product_count,
                "total_amount": run.total_amount, "allocated_amount": run.allocated_amount,
                "unallocated_amount": run.unallocated_amount, "calculation_note": run.calculation_note,
                "created_at": run.created_at,
            }
            for run in db.execute(stmt).scalars().all()
        ]

        return {"items": items, "total": total, "page": page, "page_size": page_size} if page is not None else items

    @staticmethod
    def list_audit_logs(db: Session, *, limit: int = 200) -> list[dict[str, Any]]:
        rows = db.execute(
            select(FinOpsAuditLog).order_by(FinOpsAuditLog.id.desc()).limit(limit)
        ).scalars().all()
        return [
            {
                "id": row.id,
                "operator_id": row.operator_id,
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "summary": row.summary,
                "detail": row.detail,
                "created_at": row.created_at,
            }
            for row in rows
        ]

    @staticmethod
    def allocation_run_results(db: Session, *, run_id: int) -> list[dict[str, Any]]:
        if not db.get(FinOpsAllocationRun, run_id):
            raise NotFoundError("分摊快照不存在")
        names = {item.id: item.name for item in db.execute(select(BusinessSystem)).scalars().all()}
        return [
            {
                "id": item.id, "business_system_id": item.business_system_id,
                "business_system": names.get(item.business_system_id) if item.business_system_id else "待归属",
                "allocation_scope": item.allocation_scope, "amount": item.amount,
                "currency": item.currency, "source_summary": item.source_summary,
            }
            for item in db.execute(
                select(FinOpsAllocationResult)
                .where(FinOpsAllocationResult.allocation_run_id == run_id)
                .order_by(FinOpsAllocationResult.amount.desc(), FinOpsAllocationResult.id)
            ).scalars().all()
        ]

    @staticmethod
    def create_allocation_rule(db: Session, *, payload, user_id: int) -> CostAllocationRule:
        if payload.allocation_method not in {"platform", "unallocated"} and not payload.business_system_id and not payload.application_id:
            raise ValidationError("分摊规则必须指定业务系统或应用")
        item = CostAllocationRule(**payload.model_dump(), created_by=user_id)
        db.add(item)
        db.flush()
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="allocation_rule.create", summary=f"创建分摊规则 {item.name}",
            target_type="allocation_rule", target_id=item.id, detail=payload.model_dump(),
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def update_allocation_rule(db: Session, *, rule_id: int, payload, user_id: int) -> CostAllocationRule:
        item = db.get(CostAllocationRule, rule_id)
        if not item:
            raise NotFoundError("分摊规则不存在")
        changes = payload.model_dump(exclude_unset=True)
        for key, value in changes.items():
            setattr(item, key, value)
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="allocation_rule.update", summary=f"更新分摊规则 {item.name}",
            target_type="allocation_rule", target_id=item.id, detail={"changes": changes},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def list_budgets(db: Session, *, billing_cycle: str | None = None) -> list[dict[str, Any]]:
        stmt = select(FinOpsBudget).order_by(FinOpsBudget.billing_cycle.desc(), FinOpsBudget.scope_type, FinOpsBudget.scope_id)
        if billing_cycle:
            stmt = stmt.where(FinOpsBudget.billing_cycle == billing_cycle)
        rows = db.execute(stmt).scalars().all()
        systems = {row.id: row for row in db.execute(select(BusinessSystem)).scalars().all()}
        applications = {row.id: row for row in db.execute(select(Application)).scalars().all()}
        return [
            {
                "id": row.id,
                "scope_type": row.scope_type,
                "scope_id": row.scope_id,
                "scope_name": (
                    applications[row.scope_id].name
                    if row.scope_type == "application" and row.scope_id in applications
                    else systems[row.scope_id].department
                    if row.scope_type == "department" and row.scope_id in systems
                    else systems[row.scope_id].name
                    if row.scope_id in systems
                    else str(row.scope_id)
                ),
                "billing_cycle": row.billing_cycle,
                "amount": row.amount,
                "currency": row.currency,
                "alert_threshold": row.alert_threshold,
                "owner_id": row.owner_id,
                "status": row.status,
                "note": row.note,
            }
            for row in rows
        ]

    @staticmethod
    def create_budget(db: Session, *, payload, user_id: int) -> FinOpsBudget:
        if payload.scope_type == "application" and not db.get(Application, payload.scope_id):
            raise ValidationError("预算应用不存在")
        if payload.scope_type in {"business_system", "department"}:
            system = db.get(BusinessSystem, payload.scope_id)
            if not system:
                raise ValidationError("预算业务系统不存在")
            if payload.scope_type == "department" and not system.department:
                raise ValidationError("部门预算需要选择已维护部门的业务系统")
        item = FinOpsBudget(**payload.model_dump())
        db.add(item)
        db.flush()
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="budget.create", summary=f"创建 {item.billing_cycle} 预算",
            target_type="budget", target_id=item.id, detail=payload.model_dump(),
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def update_budget(db: Session, *, budget_id: int, payload, user_id: int) -> FinOpsBudget:
        item = db.get(FinOpsBudget, budget_id)
        if not item:
            raise NotFoundError("预算不存在")
        changes = payload.model_dump(exclude_unset=True)
        for key, value in changes.items():
            setattr(item, key, value)
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="budget.update", summary=f"更新 {item.billing_cycle} 预算",
            target_type="budget", target_id=item.id, detail={"changes": changes},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def upsert_business_metric(db: Session, *, payload, user_id: int) -> FinOpsBusinessMetric:
        if not db.get(BusinessSystem, payload.business_system_id):
            raise NotFoundError("业务系统不存在")
        item = db.scalar(select(FinOpsBusinessMetric).where(
            FinOpsBusinessMetric.business_system_id == payload.business_system_id,
            FinOpsBusinessMetric.billing_cycle == payload.billing_cycle,
            FinOpsBusinessMetric.metric_name == payload.metric_name,
        ))
        if item is None:
            item = FinOpsBusinessMetric(**payload.model_dump())
            db.add(item)
        else:
            for key, value in payload.model_dump().items():
                setattr(item, key, value)
        db.flush()
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="business_metric.upsert", summary=f"维护单位成本指标 {item.metric_name}",
            target_type="business_metric", target_id=item.id, detail=payload.model_dump(),
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def unit_costs(db: Session, *, billing_cycle: str | None = None, system_ids: set[int] | None = None) -> list[dict[str, Any]]:
        cycle = billing_cycle or FinOpsService.current_cycle()
        stmt = select(FinOpsBusinessMetric).where(FinOpsBusinessMetric.billing_cycle == cycle)
        if system_ids is not None:
            stmt = stmt.where(FinOpsBusinessMetric.business_system_id.in_(system_ids))
        names = {row.id: row.name for row in db.execute(select(BusinessSystem)).scalars().all()}
        cost_cache: dict[int, float] = {}
        items = []
        for metric in db.execute(stmt.order_by(FinOpsBusinessMetric.business_system_id, FinOpsBusinessMetric.metric_name)).scalars().all():
            if metric.business_system_id not in cost_cache:
                cost_cache[metric.business_system_id] = FinOpsService.business_system_cost_detail(
                    db, system_id=metric.business_system_id, billing_cycle=cycle
                )["total"]
            cost = cost_cache[metric.business_system_id]
            items.append({
                "business_system_id": metric.business_system_id,
                "business_system": names.get(metric.business_system_id),
                "billing_cycle": cycle,
                "metric_name": metric.metric_name,
                "metric_value": metric.metric_value,
                "unit": metric.unit,
                "cost": cost,
                "unit_cost": round(cost / metric.metric_value, 6) if metric.metric_value else None,
                "source": metric.source,
            })
        return items

    @staticmethod
    def cloud_cost_comparison(db: Session, *, billing_cycle: str | None = None, system_ids: set[int] | None = None) -> list[dict[str, Any]]:
        cycle = billing_cycle or FinOpsService.current_cycle()
        stmt = select(
            CloudCostLineItem.cloud_type,
            CloudResource.resource_type,
            func.sum(CloudCostLineItem.amount),
            func.count(func.distinct(CloudCostLineItem.cloud_resource_id)),
        ).join(CloudResource, CloudResource.id == CloudCostLineItem.cloud_resource_id).where(
            CloudCostLineItem.billing_cycle == cycle,
        )
        if system_ids is not None:
            stmt = stmt.where(CloudCostLineItem.cloud_resource_id.in_(
                select(ApplicationResourceBinding.cloud_resource_id).join(
                    Application, Application.id == ApplicationResourceBinding.application_id
                ).where(Application.business_system_id.in_(system_ids))
            ))
        rows = db.execute(stmt.group_by(CloudCostLineItem.cloud_type, CloudResource.resource_type)).all()
        result = []
        for cloud_type, resource_type, total, count in rows:
            exact_total = _decimal(total)
            resource_count = int(count or 0)
            result.append({
                "billing_cycle": cycle,
                "cloud_type": cloud_type,
                "resource_type": resource_type,
                "total_cost": _money_output(exact_total),
                "resource_count": resource_count,
                "average_cost": _money_output(exact_total / Decimal(resource_count)) if resource_count else 0.0,
            })
        return result

    @staticmethod
    def efficiency_findings(db: Session, *, application_ids: set[int] | None = None) -> list[dict[str, Any]]:
        """Return only evidence-backed, non-destructive efficiency findings."""
        resource_stmt = select(CloudResource).where(CloudResource.inventory_state == "active")
        if application_ids is not None:
            resource_stmt = resource_stmt.where(CloudResource.id.in_(
                select(ApplicationResourceBinding.cloud_resource_id).where(
                    ApplicationResourceBinding.application_id.in_(application_ids),
                    ApplicationResourceBinding.valid_to.is_(None),
                    ApplicationResourceBinding.confidence == "confirmed",
                )
            ))
        rows = db.execute(resource_stmt.order_by(CloudResource.sync_time.desc()).limit(2000)).scalars().all()
        billable_types = {"ECS", "RDS", "REDIS", "LB", "EIP", "DISK", "OSS", "K8S"}
        binding_rows = db.execute(select(ApplicationResourceBinding).where(
            ApplicationResourceBinding.valid_to.is_(None),
            ApplicationResourceBinding.confidence == "confirmed",
        )).scalars().all()
        active_bindings = {row.cloud_resource_id for row in binding_rows}
        binding_by_resource = {row.cloud_resource_id: row for row in binding_rows}
        applications = {row.id: row for row in db.execute(select(Application)).scalars().all()}
        matchable_applications = [
            row for row in applications.values()
            if row.status == "active" and row.lifecycle_status == "active"
        ]
        ownership_matcher = PreparedNameMatcher(matchable_applications)
        matchable_apps_by_code = {
            row.code.casefold(): row for row in matchable_applications if row.code
        }
        business_systems = {
            row.id: row for row in db.execute(select(BusinessSystem)).scalars().all()
        }
        matchable_apps_by_system_code: dict[str, list[Application]] = defaultdict(list)
        for matchable_app in matchable_applications:
            business_system = business_systems.get(matchable_app.business_system_id)
            if business_system is not None:
                matchable_apps_by_system_code[business_system.code.casefold()].append(matchable_app)
        environments = {row.id: row for row in db.execute(select(Environment)).scalars().all()}
        topology_edge_counts = dict(db.execute(
            select(ApplicationTopology.application_id, func.count(ApplicationTopologyEdge.id))
            .outerjoin(ApplicationTopologyEdge, ApplicationTopologyEdge.topology_id == ApplicationTopology.id)
            .where(ApplicationTopology.status == "active")
            .group_by(ApplicationTopology.application_id)
        ).all())
        roles_by_scope: dict[tuple[int, int | None, int | None], set[str]] = defaultdict(set)
        for binding in binding_rows:
            if binding.relation_role:
                roles_by_scope[(binding.application_id, binding.environment_id, binding.application_service_id)].add(
                    binding.relation_role.strip().lower()
                )

        standby_tokens = ("standby", "secondary", "replica", "slave", "备", "从")
        primary_tokens = ("primary", "master", "主")

        def dependency_evidence(binding: ApplicationResourceBinding | None) -> dict[str, Any]:
            if binding is None:
                return {
                    "topology_complete": False,
                    "topology_edge_count": 0,
                    "relation_role": None,
                    "standby_protected": None,
                }
            role = (binding.relation_role or "").strip().lower()
            sibling_roles = roles_by_scope.get(
                (binding.application_id, binding.environment_id, binding.application_service_id), set()
            )
            is_primary = any(token in role for token in primary_tokens)
            has_standby = any(any(token in sibling for token in standby_tokens) for sibling in sibling_roles)
            edge_count = int(topology_edge_counts.get(binding.application_id, 0) or 0)
            return {
                "topology_complete": edge_count > 0,
                "topology_edge_count": edge_count,
                "relation_role": binding.relation_role,
                "standby_protected": has_standby if is_primary else None,
            }
        cycle = FinOpsService.current_cycle()
        cycle_start = datetime.strptime(f"{cycle}-01", "%Y-%m-%d").replace(tzinfo=timezone.utc)
        previous_cycle = (cycle_start - timedelta(days=1)).strftime("%Y-%m")
        current_costs = dict(db.execute(select(
            CloudCostLineItem.cloud_resource_id, func.coalesce(func.sum(CloudCostLineItem.amount), 0)
        ).where(
            CloudCostLineItem.billing_cycle == cycle, CloudCostLineItem.cloud_resource_id.is_not(None)
        ).group_by(CloudCostLineItem.cloud_resource_id)).all())
        previous_costs = dict(db.execute(select(
            CloudCostLineItem.cloud_resource_id, func.coalesce(func.sum(CloudCostLineItem.amount), 0)
        ).where(
            CloudCostLineItem.billing_cycle == previous_cycle, CloudCostLineItem.cloud_resource_id.is_not(None)
        ).group_by(CloudCostLineItem.cloud_resource_id)).all())
        findings: list[dict[str, Any]] = []
        for row in rows:
            binding = binding_by_resource.get(row.id)
            application = applications.get(binding.application_id) if binding else None
            environment = environments.get(binding.environment_id) if binding else None
            dependency = dependency_evidence(binding)
            protected = bool(
                (application and application.criticality in {"high", "critical"})
                or (environment and environment.env_type in {"prod", "dr"})
                or (binding is not None and not dependency["topology_complete"])
                or dependency["standby_protected"] is False
            )
            base = {
                "resource_id": row.id,
                "name": row.instance_name or row.instance_id,
                "resource_type": row.resource_type,
                "cloud_type": row.cloud_type,
                "region": row.region,
                "status": row.status,
                "application_id": application.id if application else None,
                "application_criticality": application.criticality if application else None,
                "environment": environment.env_type if environment else None,
                "risk_level": "high" if protected else "medium",
                "dependency": dependency,
            }
            status = (row.status or "").lower()
            current_cost = _decimal(current_costs.get(row.id))
            if status in {"stopped", "shutdown", "stopped_no_charge"} and current_cost > 0:
                findings.append({**base, "type": "stopped_but_retained", "priority": "high", "evidence": f"资源已停止但本账期仍产生 ¥{current_cost:.2f} 费用"})
            if row.resource_type in billable_types and row.id not in active_bindings:
                findings.append({**base, "type": "unowned_resource", "priority": "low", "risk_level": "low", "evidence": "该可计费资源没有有效的应用归属绑定"})
            ownership_result = _name_or_tag_match(
                row.instance_name,
                row.tags,
                ownership_matcher,
                matchable_apps_by_code,
                matchable_apps_by_system_code,
            )
            if (
                row.resource_type in billable_types
                and row.id not in active_bindings
                and not ownership_result.is_unique
            ):
                evidence = (
                    "资源名称同时命中多个应用，无法自动归属，请细化名称规则"
                    if ownership_result.is_ambiguous
                    else "资源名称未唯一命中应用，且无有效 ops 归属标签，无法自动归属"
                )
                findings.append({**base, "type": "missing_ownership_mapping", "priority": "low", "risk_level": "low", "evidence": evidence})
            raw = row.raw_data or {}
            if FinOpsService._is_orphan_resource(row.resource_type, raw):
                findings.append({**base, "type": f"orphan_{row.resource_type.lower()}", "priority": "medium", "risk_level": "low", "evidence": "云厂商返回的关联字段明确为空，资源可能未被使用"})
            previous_cost = _decimal(previous_costs.get(row.id))
            if previous_cost >= Decimal("10") and current_cost > previous_cost * Decimal("1.5"):
                change = (current_cost - previous_cost) / previous_cost * 100
                findings.append({**base, "type": "cost_anomaly", "priority": "high", "evidence": f"本账期费用较上账期增长 {change:.1f}%（¥{previous_cost:.2f} → ¥{current_cost:.2f}）"})

        cutoff = datetime.now(timezone.utc) - timedelta(days=14)
        metric_rows = db.execute(
            select(CloudResourceMonitor).where(
                CloudResourceMonitor.collected_at >= cutoff,
                func.lower(CloudResourceMonitor.metric_name).in_((
                    "cpu_utilization", "cpuusage", "cpu_usage", "memory_utilization", "memoryusage", "memory_usage",
                    "connection_count", "connections", "disk_utilization", "iops",
                )),
            )
        ).scalars().all()
        values_by_resource: dict[tuple[int, str], list[float]] = defaultdict(list)
        sample_times_by_resource: dict[int, list[datetime]] = defaultdict(list)
        for metric in metric_rows:
            if metric.resource_id is not None and metric.metric_value is not None:
                name = metric.metric_name.lower()
                family = "cpu" if "cpu" in name else "memory" if "memory" in name else "connections" if "connection" in name else "disk"
                values_by_resource[(metric.resource_id, family)].append(float(metric.metric_value))
                sample_times_by_resource[metric.resource_id].append(metric.collected_at)
        for row in rows:
            cpu_values = values_by_resource.get((row.id, "cpu"), [])
            memory_values = values_by_resource.get((row.id, "memory"), [])
            connection_values = values_by_resource.get((row.id, "connections"), [])
            binding = binding_by_resource.get(row.id)
            application = applications.get(binding.application_id) if binding else None
            environment = environments.get(binding.environment_id) if binding else None
            dependency = dependency_evidence(binding)
            risk = "high" if (
                (application and application.criticality in {"high", "critical"})
                or (environment and environment.env_type in {"prod", "dr"})
                or (binding is not None and not dependency["topology_complete"])
                or dependency["standby_protected"] is False
            ) else "medium"
            status = (row.status or "").lower()
            if environment and environment.env_type not in {"prod", "dr"} and status in {"running", "active", "available"}:
                local_samples = [
                    (timestamp if timestamp.tzinfo is not None else timestamp.replace(tzinfo=timezone.utc)).astimezone(ZoneInfo("Asia/Shanghai"))
                    for timestamp in sample_times_by_resource.get(row.id, [])
                ]
                night_samples = [item for item in local_samples if item.hour >= 22 or item.hour < 6]
                night_dates = {item.date() if item.hour >= 22 else (item - timedelta(days=1)).date() for item in night_samples}
                if len(night_samples) >= 12 and len(night_dates) >= 3:
                    findings.append({
                        "resource_id": row.id, "name": row.instance_name or row.instance_id,
                        "resource_type": row.resource_type, "cloud_type": row.cloud_type,
                        "region": row.region, "status": row.status, "application_id": application.id if application else None,
                        "application_criticality": application.criticality if application else None,
                        "environment": environment.env_type, "type": "nonprod_night_running",
                        "priority": "low", "risk_level": risk, "dependency": dependency,
                        "evidence": f"过去 14 天在 22:00-06:00 检测到 {len(night_samples)} 个运行指标样本，覆盖 {len(night_dates)} 个夜间",
                        "metric": {"name": "night_activity", "sample_count": len(night_samples), "night_count": len(night_dates)},
                    })
            if row.resource_type == "ECS" and len(cpu_values) >= 24:
                cpu_p95 = FinOpsService._percentile(cpu_values, 0.95)
                cpu_p99 = FinOpsService._percentile(cpu_values, 0.99)
                memory_p95 = FinOpsService._percentile(memory_values, 0.95) if memory_values else None
                memory_p99 = FinOpsService._percentile(memory_values, 0.99) if memory_values else None
                if cpu_p95 >= 10 or (memory_p95 is not None and memory_p95 >= 20):
                    continue
                findings.append({
                    "resource_id": row.id, "name": row.instance_name or row.instance_id,
                    "resource_type": row.resource_type, "cloud_type": row.cloud_type,
                    "region": row.region, "status": row.status, "type": "low_cpu_utilization",
                    "priority": "medium", "risk_level": risk,
                    "application_id": application.id if application else None,
                    "application_criticality": application.criticality if application else None,
                    "environment": environment.env_type if environment else None, "dependency": dependency,
                    "evidence": f"过去 14 天 CPU P95/P99 为 {cpu_p95:.2f}%/{cpu_p99:.2f}%" + (f"，内存 P95/P99 为 {memory_p95:.2f}%/{memory_p99:.2f}%" if memory_p95 is not None else "，尚无内存指标"),
                    "metric": {"name": "compute_utilization", "sample_count": len(cpu_values), "p95": round(cpu_p95, 2), "p99": round(cpu_p99, 2), "memory_p95": round(memory_p95, 2) if memory_p95 is not None else None, "memory_p99": round(memory_p99, 2) if memory_p99 is not None else None},
                })
            if row.resource_type in {"RDS", "REDIS"} and len(cpu_values) >= 24:
                cpu_p95 = FinOpsService._percentile(cpu_values, 0.95)
                cpu_p99 = FinOpsService._percentile(cpu_values, 0.99)
                connection_p95 = FinOpsService._percentile(connection_values, 0.95) if connection_values else None
                connection_p99 = FinOpsService._percentile(connection_values, 0.99) if connection_values else None
                if cpu_p95 < 15 and (connection_p95 is None or connection_p95 < 20):
                    findings.append({
                        "resource_id": row.id, "name": row.instance_name or row.instance_id,
                        "resource_type": row.resource_type, "cloud_type": row.cloud_type,
                        "region": row.region, "status": row.status, "type": "low_database_utilization",
                        "priority": "medium", "risk_level": risk,
                        "application_id": application.id if application else None,
                        "application_criticality": application.criticality if application else None,
                        "environment": environment.env_type if environment else None, "dependency": dependency,
                        "evidence": f"过去 14 天 CPU P95/P99 为 {cpu_p95:.2f}%/{cpu_p99:.2f}%" + (f"，连接数 P95/P99 为 {connection_p95:.0f}/{connection_p99:.0f}" if connection_p95 is not None else ""),
                        "metric": {"name": "database_utilization", "sample_count": len(cpu_values), "p95": round(cpu_p95, 2), "p99": round(cpu_p99, 2), "connection_p95": round(connection_p95, 2) if connection_p95 is not None else None, "connection_p99": round(connection_p99, 2) if connection_p99 is not None else None},
                    })
        return findings[:1000]

    @staticmethod
    def _percentile(values: list[float], ratio: float) -> float:
        ordered = sorted(values)
        if not ordered:
            return 0.0
        index = min(len(ordered) - 1, max(0, int((len(ordered) - 1) * ratio + 0.999999)))
        return ordered[index]

    @staticmethod
    def _is_orphan_resource(resource_type: str, raw: dict[str, Any]) -> bool:
        fields = {
            "DISK": ("InstanceId", "instance_id", "AttachedInstances", "attached_instances", "attachments"),
            "EIP": ("InstanceId", "instance_id", "AssociationId", "association_id", "BindedInstanceId"),
            "LB": ("ListenerCount", "listener_count", "Listeners", "listeners"),
        }.get(resource_type)
        if not fields:
            return False
        present = [raw.get(field) for field in fields if field in raw]
        if not present:
            return False
        return all(value in (None, "", [], {}, 0, "0") for value in present)

    @staticmethod
    def sync_resource_metrics(
        db: Session,
        *,
        cloud_types: set[str] | None = None,
        hours: int = 24,
        user_id: int | None = None,
    ) -> dict[str, Any]:
        """Collect official provider metrics and persist normalized samples."""
        def as_utc(value: datetime) -> datetime:
            # SQLite drops tzinfo on read; persisted naive values represent UTC.
            if value.tzinfo is None or value.utcoffset() is None:
                return value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)

        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(hours=max(1, min(hours, 168)))
        account_stmt = select(CloudAccount)
        if cloud_types:
            account_stmt = account_stmt.where(CloudAccount.cloud_type.in_(cloud_types))
        accounts = db.execute(account_stmt).scalars().all()
        existing_by_account: dict[int, set[tuple[int | None, str, datetime]]] = defaultdict(set)
        if accounts:
            for account_id, resource_id, metric_name, collected_at in db.execute(
                select(
                    CloudResourceMonitor.account_id,
                    CloudResourceMonitor.resource_id,
                    CloudResourceMonitor.metric_name,
                    CloudResourceMonitor.collected_at,
                ).where(
                    CloudResourceMonitor.account_id.in_([account.id for account in accounts]),
                    CloudResourceMonitor.collected_at >= start_time,
                )
            ).all():
                existing_by_account[account_id].add((resource_id, metric_name, as_utc(collected_at)))
        results = []
        for account in accounts:
            resources = db.execute(
                select(CloudResource).where(
                    CloudResource.account_id == account.id,
                    CloudResource.inventory_state == "active",
                    CloudResource.resource_type == "ECS",
                ).limit(500)
            ).scalars().all()
            provider_message = None
            provider = None
            try:
                provider = provider_from_account(account)
                result = provider.get_resource_metrics(
                    resources=[{"id": row.id, "instance_id": row.instance_id, "resource_type": row.resource_type, "region": row.region} for row in resources],
                    start_time=start_time,
                    end_time=end_time,
                )
            except Exception as exc:  # noqa: BLE001
                result = None
                provider_message = f"监控读取初始化失败: {safe_error(provider, exc)}"
            samples = list(result.items) if result and result.supported else []
            source = "provider"
            if not samples:
                provider_message = provider_message or (safe_message(provider, result.message) if result and result.message else None)
                samples = FinOpsService._prometheus_resource_metrics(
                    db, resources=resources, start_time=start_time, end_time=end_time
                )
                if samples:
                    source = "prometheus"
            if not samples and not (result and result.supported):
                results.append({
                    "account_id": account.id, "cloud_type": account.cloud_type, "supported": False,
                    "message": f"{provider_message or 'Provider 不支持监控'}；未找到可用的 Prometheus 资源目标",
                })
                continue
            resource_map = {row.instance_id: row.id for row in resources}
            existing = existing_by_account[account.id]
            written = 0
            for sample in samples:
                resource_id = resource_map.get(sample.resource_identifier)
                collected_at = as_utc(sample.collected_at)
                key = (resource_id, sample.metric_name, collected_at)
                if resource_id is None or key in existing:
                    continue
                db.add(CloudResourceMonitor(
                    resource_id=resource_id, account_id=account.id, cloud_type=account.cloud_type,
                    metric_name=sample.metric_name, metric_value=sample.value, unit=sample.unit,
                    dimensions=sample.dimensions, collected_at=collected_at,
                ))
                existing.add(key)
                written += 1
            results.append({
                "account_id": account.id, "cloud_type": account.cloud_type, "supported": True,
                "source": source, "written": written, "provider_message": provider_message,
            })
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="metrics.sync", summary=f"同步最近 {hours} 小时资源指标",
            target_type="resource_metrics", detail={"accounts": results},
        )
        db.commit()
        return {"start_time": start_time, "end_time": end_time, "items": results}

    @staticmethod
    def _prometheus_resource_metrics(
        db: Session,
        *,
        resources: list[CloudResource],
        start_time: datetime,
        end_time: datetime,
    ) -> list[ResourceMetricSample]:
        resource_by_id = {resource.id: resource for resource in resources}
        if not resource_by_id:
            return []
        targets = db.execute(select(MonitorTarget).where(
            MonitorTarget.resource_id.in_(resource_by_id.keys()),
            MonitorTarget.is_deleted.is_(False),
        )).scalars().all()
        datasource_ids = {target.datasource_id for target in targets if target.datasource_id is not None}
        datasources = {
            row.id: row
            for row in db.execute(select(MonitorDatasource).where(
                MonitorDatasource.id.in_(datasource_ids),
                MonitorDatasource.datasource_type == "prometheus",
                MonitorDatasource.enabled.is_(True),
                MonitorDatasource.is_deleted.is_(False),
            )).scalars().all()
        }
        default_queries = {
            "cpu_utilization": '100 - (avg(rate(node_cpu_seconds_total{mode="idle",instance="{target}"}[5m])) * 100)',
            "memory_utilization": '100 * (1 - node_memory_MemAvailable_bytes{instance="{target}"} / node_memory_MemTotal_bytes{instance="{target}"})',
        }
        samples: list[ResourceMetricSample] = []
        for target in targets:
            datasource = datasources.get(target.datasource_id)
            resource = resource_by_id.get(target.resource_id)
            if not datasource or not resource:
                continue
            configured_queries = (datasource.labels or {}).get("finops_metric_queries") or {}
            queries = {**default_queries, **configured_queries}
            labels = target.labels or {}
            target_value = str(labels.get("instance") or target.address or target.external_id).replace('"', '\\"')
            for metric_name, template in queries.items():
                query = str(template)
                for placeholder, value in {
                    "{target}": target_value,
                    "{resource_id}": str(resource.id),
                    "{instance_id}": resource.instance_id,
                }.items():
                    query = query.replace(placeholder, value)
                try:
                    payload = MonitoringService.prometheus_range_query(
                        db, datasource.id, query, start_time, end_time, "5m"
                    )
                except Exception:  # noqa: BLE001
                    continue
                for series in ((payload.get("data") or {}).get("result") or []):
                    for timestamp, value in series.get("values") or []:
                        try:
                            samples.append(ResourceMetricSample(
                                resource_identifier=resource.instance_id,
                                metric_name=str(metric_name), value=float(value),
                                collected_at=datetime.fromtimestamp(float(timestamp), tz=timezone.utc),
                                unit="percent",
                                dimensions={
                                    "source": "prometheus", "datasource_id": datasource.id,
                                    "target_id": target.id, "series": series.get("metric") or {},
                                },
                            ))
                        except (TypeError, ValueError):
                            continue
        return samples

    @staticmethod
    def list_recommendations(db: Session, *, application_ids: set[int] | None = None) -> list[dict[str, Any]]:
        stmt = select(FinOpsRecommendation)
        if application_ids is not None:
            stmt = stmt.where(FinOpsRecommendation.application_id.in_(application_ids))
        rows = db.execute(stmt.order_by(FinOpsRecommendation.updated_at.desc(), FinOpsRecommendation.id.desc())).scalars().all()
        return [
            {
                "id": row.id, "recommendation_type": row.recommendation_type, "title": row.title,
                "status": row.status, "priority": row.priority, "risk_level": row.risk_level,
                "application_id": row.application_id, "cloud_resource_id": row.cloud_resource_id,
                "estimated_monthly_saving": row.estimated_monthly_saving, "verified_saving": row.verified_saving,
                "currency": row.currency, "evidence": row.evidence, "recommended_action": row.recommended_action,
                "assignee_id": row.assignee_id, "approved_by": row.approved_by, "executed_by": row.executed_by,
                "due_at": row.due_at, "approved_at": row.approved_at, "executed_at": row.executed_at,
                "verified_at": row.verified_at, "execution_reference": row.execution_reference,
                "rollback_plan": row.rollback_plan, "note": row.note, "updated_at": row.updated_at,
            }
            for row in rows
        ]

    @staticmethod
    def generate_recommendations(db: Session, *, user_id: int) -> dict[str, int]:
        """Create only evidence-backed recommendations; no resource mutation occurs here."""
        cycle = FinOpsService.current_cycle()
        bindings = {
            row.cloud_resource_id: row
            for row in db.execute(
                select(ApplicationResourceBinding)
                .options(selectinload(ApplicationResourceBinding.application))
                .where(
                    ApplicationResourceBinding.valid_to.is_(None),
                    ApplicationResourceBinding.confidence == "confirmed",
                )
            ).scalars().all()
        }
        costs = dict(db.execute(
            select(CloudCostLineItem.cloud_resource_id, func.coalesce(func.sum(CloudCostLineItem.amount), 0))
            .where(CloudCostLineItem.billing_cycle == cycle, CloudCostLineItem.cloud_resource_id.is_not(None))
            .group_by(CloudCostLineItem.cloud_resource_id)
        ).all())
        created = existing = 0
        action_text = {
            "stopped_but_retained": "确认保留原因；无保留需求时按变更流程释放或关停计费项。",
            "low_cpu_utilization": "结合业务峰值、容量和依赖关系评估降配、合并或定时启停。",
            "unowned_resource": "确认资源所属应用、业务负责人和成本中心，或按变更流程释放。",
            "missing_ownership_mapping": "为应用配置资源名称匹配规则（或补齐 ops 治理标签）后再确认资源归属和费用分摊。",
            "low_database_utilization": "结合连接峰值、容量和主备关系评估数据库或缓存规格调整。",
            "nonprod_night_running": "确认工作时段后配置非生产环境定时启停，并保留人工例外窗口。",
            "cost_anomaly": "复核近期扩容、流量和账单调整，确认增长是否符合业务预期。",
            "orphan_disk": "确认没有挂载依赖和快照保留要求后，按变更流程释放磁盘。",
            "orphan_eip": "确认没有 DNS 或白名单依赖后，按变更流程释放 EIP。",
            "orphan_lb": "确认没有监听器和流量依赖后，按变更流程释放负载均衡。",
        }
        saving_factor = {
            "low_cpu_utilization": Decimal("0.3"),
            "low_database_utilization": Decimal("0.25"),
            "nonprod_night_running": Decimal("0.45"),
            "missing_ownership_mapping": _ZERO,
            "unowned_resource": _ZERO,
            "cost_anomaly": _ZERO,
        }
        findings = list(FinOpsService.efficiency_findings(db))
        finding_types = {str(finding["type"]) for finding in findings}
        resource_ids = {int(finding["resource_id"]) for finding in findings if finding.get("resource_id") is not None}
        active_recommendations = {
            (recommendation_type, resource_id)
            for recommendation_type, resource_id in db.execute(
                select(
                    FinOpsRecommendation.recommendation_type,
                    FinOpsRecommendation.cloud_resource_id,
                ).where(
                    FinOpsRecommendation.recommendation_type.in_(finding_types),
                    FinOpsRecommendation.cloud_resource_id.in_(resource_ids),
                    FinOpsRecommendation.status.in_(("open", "approved", "executed")),
                )
            ).all()
        } if finding_types and resource_ids else set()
        for finding in findings:
            resource_id = finding["resource_id"]
            if (finding["type"], resource_id) in active_recommendations:
                existing += 1
                continue
            binding = bindings.get(resource_id)
            app_id = binding.application_id if binding else None
            title = f"复核 {finding['name']}：{finding['type']}"
            item = FinOpsRecommendation(
                recommendation_type=finding["type"],
                title=title,
                priority=finding.get("priority", "medium"),
                risk_level="medium" if app_id and finding.get("risk_level") == "low" else finding.get("risk_level", "medium"),
                application_id=app_id,
                cloud_resource_id=resource_id,
                estimated_monthly_saving=(
                    _decimal(costs.get(resource_id))
                    * saving_factor.get(finding["type"], _ONE)
                ),
                evidence={
                    "billing_cycle": cycle,
                    "finding": finding,
                    "application_criticality": binding.application.criticality if binding and binding.application else None,
                    "environment_id": binding.environment_id if binding else None,
                },
                recommended_action=action_text.get(finding["type"], "确认资源状态、依赖和业务归属后，按既有变更流程处理。"),
                assignee_id=binding.application.owner_id if binding and binding.application else None,
                due_at=datetime.now(timezone.utc) + timedelta(days=14),
            )
            db.add(item)
            db.flush()
            active_recommendations.add((finding["type"], resource_id))
            FinOpsService._audit_application(
                db, application_id=app_id, operator_id=user_id,
                action="finops_recommendation_generate", summary=item.title,
                target_type="finops_recommendation", target_id=item.id,
            )
            FinOpsService._audit_finops(
                db, operator_id=user_id, action="recommendation.generate", summary=item.title,
                target_type="recommendation", target_id=item.id,
            )
            created += 1
        db.commit()
        return {"created": created, "existing": existing}

    @staticmethod
    def transition_recommendation(
        db: Session,
        *,
        recommendation_id: int,
        target_status: str,
        user_id: int,
        note: str | None = None,
        verified_saving: float | None = None,
        assignee_id: int | None = None,
        due_at: datetime | None = None,
        execution_reference: str | None = None,
        rollback_plan: str | None = None,
    ) -> FinOpsRecommendation:
        item = db.get(FinOpsRecommendation, recommendation_id)
        if not item:
            raise NotFoundError("优化建议不存在")
        allowed = {"approved": {"open"}, "executed": {"approved"}, "verified": {"executed"}}
        if item.status not in allowed[target_status]:
            raise ValidationError(f"当前状态 {item.status} 不能变更为 {target_status}")
        if target_status == "approved":
            item.approved_by = user_id
            item.approved_at = datetime.now(timezone.utc)
        elif target_status == "executed":
            item.executed_by = user_id
            item.executed_at = datetime.now(timezone.utc)
            item.execution_reference = execution_reference
            item.rollback_plan = rollback_plan
        elif target_status == "verified":
            item.verified_saving = verified_saving if verified_saving is not None else FinOpsService._verify_saving_from_bills(db, item)
            item.verified_at = datetime.now(timezone.utc)
        item.status = target_status
        if assignee_id is not None:
            item.assignee_id = assignee_id
        if due_at is not None:
            item.due_at = due_at
        if note:
            item.note = note
        FinOpsService._audit_application(
            db, application_id=item.application_id, operator_id=user_id,
            action=f"finops_recommendation_{target_status}", summary=f"优化建议状态变更为 {target_status}",
            target_type="finops_recommendation", target_id=item.id,
            detail={"note": note, "verified_saving": verified_saving},
        )
        FinOpsService._audit_finops(
            db, operator_id=user_id, action=f"recommendation.{target_status}",
            summary=f"优化建议状态变更为 {target_status}", target_type="recommendation", target_id=item.id,
            detail={"note": note, "verified_saving": item.verified_saving, "execution_reference": execution_reference, "rollback_plan": rollback_plan},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def auto_execute_recommendation(
        db: Session,
        *,
        recommendation_id: int,
        user_id: int,
    ) -> FinOpsRecommendation:
        """Execute the narrowly approved non-production stop rule through the existing cloud task audit path."""
        item = db.get(FinOpsRecommendation, recommendation_id)
        if not item:
            raise NotFoundError("优化建议不存在")
        if item.status != "approved":
            raise ValidationError("只有已审批建议可以自动执行")
        if item.risk_level != "low" or item.recommendation_type != "nonprod_night_running":
            raise ValidationError("自动执行仅支持已批准的低风险非生产夜间启停建议")
        resource = db.get(CloudResource, item.cloud_resource_id) if item.cloud_resource_id else None
        if not resource or resource.resource_type != "ECS":
            raise ValidationError("自动执行目标必须是有效的 ECS/CVM 资源")
        binding = db.scalar(select(ApplicationResourceBinding).where(
            ApplicationResourceBinding.cloud_resource_id == resource.id,
            ApplicationResourceBinding.valid_to.is_(None),
            ApplicationResourceBinding.confidence == "confirmed",
        ))
        environment = db.get(Environment, binding.environment_id) if binding and binding.environment_id else None
        if not environment or environment.env_type in {"prod", "dr"}:
            raise ValidationError("生产或未确认环境禁止自动执行")
        dependency = (((item.evidence or {}).get("finding") or {}).get("dependency") or {})
        if not dependency.get("topology_complete") or dependency.get("standby_protected") is False:
            raise ValidationError("依赖拓扑不完整或主备保护不足，禁止自动执行")
        account = db.get(CloudAccount, resource.account_id)
        policy = ((account.provider_config or {}).get("finops_automation") or {}) if account else {}
        allowed_actions = {str(value).lower() for value in (policy.get("allowed_actions") or [])}
        if not policy.get("enabled") or not {"stop", "start"}.issubset(allowed_actions):
            raise ValidationError("云账号未启用 FinOps stop/start 自动化白名单")
        timezone_name = str(policy.get("timezone") or "Asia/Shanghai")
        try:
            local_now = datetime.now(timezone.utc).astimezone(ZoneInfo(timezone_name))
        except Exception as exc:  # noqa: BLE001
            raise ValidationError(f"自动化时区配置无效: {timezone_name}") from exc
        start_hour = int(policy.get("start_hour", 22))
        end_hour = int(policy.get("end_hour", 6))
        in_window = start_hour <= local_now.hour < end_hour if start_hour < end_hour else local_now.hour >= start_hour or local_now.hour < end_hour
        if not in_window:
            raise ValidationError(f"当前不在允许执行窗口 {start_hour:02d}:00-{end_hour:02d}:00 ({timezone_name})")

        task = CloudResourceCenterService.create_lifecycle_task(
            db, resource_id=resource.id, action="stop", user_id=user_id,
            parameters={"source": "finops", "recommendation_id": item.id},
        )
        CloudResourceCenterService._run_task(db, task, resource, user_id=user_id)
        db.commit()
        if task.status != "success":
            raise ValidationError(f"云资源自动停止失败: {task.error_message or '未知错误'}")
        item = FinOpsService.transition_recommendation(
            db, recommendation_id=item.id, target_status="executed", user_id=user_id,
            execution_reference=f"AUTO:CLOUD-TASK:{task.id}", rollback_plan="自动回滚动作：启动原 ECS/CVM 实例",
            note="在账号白名单和夜间窗口内自动停止非生产实例",
        )
        item.evidence = {
            **(item.evidence or {}),
            "automation_execution": {
                "task_id": task.id, "action": "stop", "executed_at": datetime.now(timezone.utc).isoformat(),
                "policy": {"timezone": timezone_name, "start_hour": start_hour, "end_hour": end_hour},
            },
        }
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def rollback_recommendation(
        db: Session,
        *,
        recommendation_id: int,
        user_id: int,
    ) -> FinOpsRecommendation:
        item = db.get(FinOpsRecommendation, recommendation_id)
        if not item:
            raise NotFoundError("优化建议不存在")
        automation = (item.evidence or {}).get("automation_execution") or {}
        if item.status not in {"executed", "verified"} or automation.get("action") != "stop":
            raise ValidationError("只有平台自动停止的已执行建议可以自动回滚")
        resource = db.get(CloudResource, item.cloud_resource_id) if item.cloud_resource_id else None
        if not resource:
            raise ValidationError("回滚目标资源不存在")
        account = db.get(CloudAccount, resource.account_id)
        policy = ((account.provider_config or {}).get("finops_automation") or {}) if account else {}
        allowed_actions = {str(value).lower() for value in (policy.get("allowed_actions") or [])}
        if not policy.get("enabled") or "start" not in allowed_actions:
            raise ValidationError("云账号未启用 start 自动回滚白名单")
        task = CloudResourceCenterService.create_lifecycle_task(
            db, resource_id=resource.id, action="start", user_id=user_id,
            parameters={"source": "finops_rollback", "recommendation_id": item.id},
        )
        CloudResourceCenterService._run_task(db, task, resource, user_id=user_id)
        db.commit()
        if task.status != "success":
            raise ValidationError(f"云资源自动回滚失败: {task.error_message or '未知错误'}")
        item.status = "rolled_back"
        item.note = "自动优化已回滚，实例恢复启动"
        item.evidence = {
            **(item.evidence or {}),
            "automation_rollback": {
                "task_id": task.id, "action": "start", "rolled_back_at": datetime.now(timezone.utc).isoformat(),
            },
        }
        FinOpsService._audit_application(
            db, application_id=item.application_id, operator_id=user_id,
            action="finops_recommendation_rolled_back", summary="FinOps 自动优化已回滚",
            target_type="finops_recommendation", target_id=item.id,
        )
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="recommendation.rolled_back", summary="FinOps 自动优化已回滚",
            target_type="recommendation", target_id=item.id, detail={"task_id": task.id, "action": "start"},
        )
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def _verify_saving_from_bills(db: Session, item: FinOpsRecommendation) -> Decimal:
        if item.cloud_resource_id is None or item.executed_at is None:
            raise ValidationError("缺少执行时间或资源账单，无法自动验证收益")
        # Compare the month before execution with the first whole month after it.
        execution_month = item.executed_at.date().replace(day=1)
        before_cycle = (execution_month - timedelta(days=1)).strftime("%Y-%m")
        after_cycle = (execution_month + timedelta(days=32)).strftime("%Y-%m")
        if after_cycle >= FinOpsService.current_cycle():
            raise ValidationError("执行后的首个完整自然月尚未结束，无法自动验证收益")
        rows = db.execute(
            select(CloudCostLineItem.billing_cycle, CloudCostLineItem.currency, func.sum(CloudCostLineItem.amount))
            .where(CloudCostLineItem.cloud_resource_id == item.cloud_resource_id,
                   CloudCostLineItem.billing_cycle.in_([before_cycle, after_cycle]))
            .group_by(CloudCostLineItem.billing_cycle, CloudCostLineItem.currency)
        ).all()
        if any(currency != item.currency for _, currency, _ in rows):
            raise ValidationError("账单与优化建议币种不一致，无法自动验证收益")
        amounts = {cycle: _decimal(amount) for cycle, _, amount in rows}
        if amounts.get(before_cycle, _ZERO) <= 0 or after_cycle not in amounts:
            raise ValidationError("执行前后缺少可比较的资源账单，无法自动验证收益")
        return max(amounts[before_cycle] - amounts[after_cycle], _ZERO).quantize(_DISPLAY_MONEY, rounding=ROUND_HALF_UP)

    @staticmethod
    def sync_cost_line_items(
        db: Session,
        *,
        billing_cycle: str,
        cloud_types: set[str] | None = None,
        user_id: int | None = None,
    ) -> dict[str, Any]:
        """Persist documented resource-level bill details without losing misses."""
        accounts = db.execute(select(CloudAccount)).scalars().all()
        results = []
        for account in accounts:
            if cloud_types and account.cloud_type not in cloud_types:
                continue
            batch_no = f"bill-{uuid.uuid4().hex[:20]}"
            synced_at = datetime.now(timezone.utc)
            provider = None
            try:
                if db.get_bind().dialect.name == "postgresql":
                    lock_key = f"bill-sync:{account.id}:{billing_cycle}"
                    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(lock_key))))
                provider = provider_from_account(account)
                result = provider.get_cost_line_items(billing_cycle)
                deduped = {}
                for item in result.items:
                    if result.complete:
                        if not item.provider_bill_id:
                            raise ValueError("厂商账单缺少明细标识")
                        previous = deduped.get(item.provider_bill_id)
                        if previous is not None and previous != item:
                            raise ValueError("不同账单明细使用了同一标识，请核对厂商数据")
                    if item.provider_bill_id:
                        deduped[item.provider_bill_id] = item
                if result.complete and len({item.currency for item in deduped.values()}) > 1:
                    raise ValueError("账单包含多个币种，无法写入单币种快照")
            except Exception as exc:  # noqa: BLE001 - one credential must not abort all accounts
                message = f"账单读取失败: {safe_error(provider, exc)}"
                db.add(CloudBillSnapshot(
                    account_id=account.id, cloud_type=account.cloud_type, billing_cycle=billing_cycle,
                    sync_batch_no=batch_no, status="failed", error_message=message,
                ))
                db.commit()
                results.append({"account_id": account.id, "cloud_type": account.cloud_type, "supported": False, "status": "failed", "message": message})
                continue
            if not result.supported:
                message = safe_message(provider, result.message) if result.message else result.message
                status = "failed" if result.failed else "unsupported"
                db.add(CloudBillSnapshot(
                    account_id=account.id, cloud_type=account.cloud_type, billing_cycle=billing_cycle,
                    sync_batch_no=batch_no, status=status, error_message=message,
                ))
                db.commit()
                results.append({"account_id": account.id, "cloud_type": account.cloud_type, "supported": False, "status": status, "message": message})
                continue
            identifiers = sorted({item.resource_identifier for item in deduped.values() if item.resource_identifier})
            resource_ids = {
                instance_id: resource_id
                for start in range(0, len(identifiers), 500)
                for instance_id, resource_id in db.execute(
                    select(CloudResource.instance_id, CloudResource.id).where(
                        CloudResource.account_id == account.id,
                        CloudResource.instance_id.in_(identifiers[start:start + 500]),
                    )
                ).all()
            }
            existing_rows = {
                row.provider_bill_id: row
                for row in db.execute(
                    select(CloudCostLineItem).where(
                        CloudCostLineItem.account_id == account.id,
                        CloudCostLineItem.billing_cycle == billing_cycle,
                    )
                ).scalars().all()
            }
            if account.cloud_type == "aliyun" and result.complete:
                # Match historical QueryInstanceBill rows using their saved vendor
                # dimensions so the retained line keeps its original database ID.
                for old_key, row in list(existing_rows.items()):
                    raw = row.raw_data
                    if not isinstance(raw, dict) or old_key.startswith("ali-bss:"):
                        continue
                    legacy_key = "-".join(str(raw.get(k) or "") for k in ("BillAccountName", "InstanceID", "BillingDate", "BillingItem"))
                    if old_key == legacy_key:
                        key = instance_bill_id(raw)
                        if key in deduped and key not in existing_rows:
                            row.provider_bill_id = key
                            existing_rows[key] = existing_rows.pop(old_key)
            written = matched = 0
            total_amount = _ZERO
            for provider_bill_id, item in deduped.items():
                raw = json_value(item.raw_data) if item.raw_data is not None else {}
                def raw_value(*keys: str):
                    return next((raw.get(key) for key in keys if isinstance(raw, dict) and raw.get(key) is not None), None)
                def amount_value(current, *keys: str):
                    if current is not None:
                        return _decimal(current)
                    value = raw_value(*keys)
                    try:
                        return Decimal(str(value)) if value is not None else None
                    except (InvalidOperation, TypeError, ValueError):
                        return None
                resource_id = resource_ids.get(item.resource_identifier) if item.resource_identifier else None
                row = existing_rows.pop(provider_bill_id, None)
                if not row:
                    row = CloudCostLineItem(account_id=account.id, cloud_type=account.cloud_type, billing_cycle=billing_cycle, provider_bill_id=provider_bill_id, product_name=item.product_name)
                    db.add(row)
                row.cloud_resource_id = resource_id
                row.resource_identifier = item.resource_identifier
                row.product_name = item.product_name
                row.region = item.region
                row.billing_date = _billing_date(item.billing_date)
                row.amount = _decimal(item.amount)
                row.payable_amount = amount_value(item.payable_amount, "PayableAmount", "payable_amount", "PretaxAmount", "Amount")
                row.paid_amount = amount_value(item.paid_amount, "PaidAmount", "paid_amount", "PaymentAmount", "AmountReal", "CashPayAmount")
                row.discount_amount = amount_value(item.discount_amount, "DiscountAmount", "discount_amount", "InvoiceDiscount", "Discount")
                row.original_amount = amount_value(item.original_amount, "OriginalAmount", "original_amount", "PretaxGrossAmount", "Cost")
                row.coupon_amount = amount_value(item.coupon_amount, "CouponAmount", "coupon_amount", "VoucherPayAmount", "AmountCoupon")
                row.refund_amount = amount_value(item.refund_amount, "RefundAmount", "refund_amount", "Refund")
                row.arrears_amount = amount_value(item.arrears_amount, "ArrearsAmount", "arrears_amount", "DebtAmount")
                row.billing_status = item.billing_status or raw_value("BillingStatus", "billing_status", "PayStatus", "PaidState")
                row.source_synced_at = synced_at
                row.currency = item.currency
                row.raw_data = raw
                written += 1
                matched += int(resource_id is not None)
                total_amount += _decimal(item.amount)
            if result.complete:
                for stale in existing_rows.values():
                    if stale.source_synced_at is not None:
                        db.delete(stale)
            db.add(CloudBillSnapshot(
                account_id=account.id, cloud_type=account.cloud_type, billing_cycle=billing_cycle,
                sync_batch_no=batch_no, status="success", item_count=written,
                total_amount=total_amount,
                currency=(result.items[0].currency if result.items else "CNY"),
                raw_payload={"items": [json_value(item.raw_data) for item in deduped.values()]},
            ))
            # Commit each account independently so a single huge transaction
            # cannot lock the bill tables for the whole fleet, and one account's
            # failure never discards another account's persisted bills.
            db.commit()
            results.append({"account_id": account.id, "cloud_type": account.cloud_type, "supported": True, "written": written, "matched": matched, "sync_batch_no": batch_no})
        FinOpsService._audit_finops(
            db, operator_id=user_id, action="cost.sync", summary=f"同步 {billing_cycle} 资源级账单",
            target_type="billing_cycle", target_id=billing_cycle, detail={"accounts": results},
        )
        db.commit()
        return {"billing_cycle": billing_cycle, "items": results}

    @staticmethod
    def _analytics_conditions(
        *,
        start_date: date,
        end_date: date,
        system_ids: set[int] | None = None,
        cloud_types: set[str] | None = None,
        account_id: int | None = None,
        product_name: str | None = None,
        currency: str = "CNY",
    ) -> list[Any]:
        """Shared WHERE filters for cost-analytics reads (row list and aggregates)."""
        conditions: list[Any] = [
            CloudCostLineItem.billing_cycle >= start_date.strftime("%Y-%m"),
            CloudCostLineItem.billing_cycle <= end_date.strftime("%Y-%m"),
            func.upper(CloudCostLineItem.currency) == currency.upper(),
        ]
        if system_ids is not None:
            conditions.append(CloudCostLineItem.cloud_resource_id.in_(
                select(ApplicationResourceBinding.cloud_resource_id).join(
                    Application, Application.id == ApplicationResourceBinding.application_id
                ).where(
                    Application.business_system_id.in_(system_ids),
                    ApplicationResourceBinding.valid_to.is_(None),
                    ApplicationResourceBinding.confidence == "confirmed",
                )
            ))
        if cloud_types:
            conditions.append(CloudCostLineItem.cloud_type.in_(cloud_types))
        if account_id is not None:
            conditions.append(CloudCostLineItem.account_id == account_id)
        if product_name:
            conditions.append(CloudCostLineItem.product_name.ilike(f"%{product_name.strip()}%"))
        return conditions

    @staticmethod
    def _analytics_lines(
        db: Session,
        *,
        start_date: date,
        end_date: date,
        system_ids: set[int] | None = None,
        cloud_types: set[str] | None = None,
        account_id: int | None = None,
        product_name: str | None = None,
        currency: str = "CNY",
    ) -> list[CloudCostLineItem]:
        conditions = FinOpsService._analytics_conditions(
            start_date=start_date, end_date=end_date, system_ids=system_ids,
            cloud_types=cloud_types, account_id=account_id, product_name=product_name, currency=currency,
        )
        return list(db.execute(
            select(CloudCostLineItem).options(load_only(
                CloudCostLineItem.cloud_type, CloudCostLineItem.billing_cycle, CloudCostLineItem.billing_date,
                CloudCostLineItem.amount, CloudCostLineItem.payable_amount, CloudCostLineItem.paid_amount,
                CloudCostLineItem.original_amount,
            )).where(*conditions).order_by(CloudCostLineItem.id)
        ).scalars().all())

    @staticmethod
    def cost_analytics_summary(
        db: Session,
        *,
        start_date: date,
        end_date: date,
        granularity: str,
        amount_basis: str = "amount",
        system_ids: set[int] | None = None,
        cloud_types: set[str] | None = None,
        account_id: int | None = None,
        product_name: str | None = None,
        currency: str = "CNY",
    ) -> dict[str, Any]:
        if end_date < start_date:
            raise ValidationError("end_date不能早于start_date")
        if (end_date - start_date).days > 1826:
            raise ValidationError("费用分析时间范围不能超过5年")
        if granularity not in {"day", "month", "quarter", "year"}:
            raise ValidationError("不支持的费用统计粒度")
        if amount_basis not in {"amount", "payable", "paid", "original"}:
            raise ValidationError("amount_basis不受支持")
        conditions = FinOpsService._analytics_conditions(
            start_date=start_date, end_date=end_date, system_ids=system_ids,
            cloud_types=cloud_types, account_id=account_id, product_name=product_name, currency=currency,
        )
        # Aggregate in the database (GROUP BY bucket/cloud/product) rather than
        # streaming up to five years of every account's line items into memory.
        basis_column = {
            "amount": CloudCostLineItem.amount,
            "payable": func.coalesce(CloudCostLineItem.payable_amount, CloudCostLineItem.amount),
            "paid": CloudCostLineItem.paid_amount,
            "original": CloudCostLineItem.original_amount,
        }[amount_basis]
        # ``paid``/``original`` rows with no value are excluded (missing basis);
        # ``payable`` falls back to ``amount`` and is flagged instead.
        missing_field = {
            "paid": CloudCostLineItem.paid_amount,
            "original": CloudCostLineItem.original_amount,
        }.get(amount_basis)
        if granularity == "day":
            bucket_column = CloudCostLineItem.billing_date
            in_bucket = [
                *conditions,
                CloudCostLineItem.billing_date >= start_date,
                CloudCostLineItem.billing_date <= end_date,
            ]
        elif granularity in {"month", "quarter"}:
            bucket_column = func.substr(CloudCostLineItem.billing_cycle, 1, 7)
            in_bucket = list(conditions)
        else:
            bucket_column = func.substr(CloudCostLineItem.billing_cycle, 1, 4)
            in_bucket = list(conditions)
        included_conditions = [*in_bucket, missing_field.is_not(None)] if missing_field is not None else list(in_bucket)

        trend: dict[str, Decimal] = {}
        for bucket_value, amount in db.execute(
            select(bucket_column, func.sum(basis_column)).where(*included_conditions).group_by(bucket_column)
        ).all():
            if granularity == "day":
                bucket_date = _billing_date(bucket_value)
                key = bucket_date.isoformat() if bucket_date else None
            elif granularity == "quarter":
                year, month = str(bucket_value).split("-")
                key = f"{year}-Q{(int(month) - 1) // 3 + 1}"
            else:
                key = str(bucket_value) if bucket_value is not None else None
            if key is None:
                continue
            trend[key] = trend.get(key, _ZERO) + _decimal(amount)
        by_cloud: dict[str, Decimal] = {}
        for cloud_type, amount in db.execute(
            select(CloudCostLineItem.cloud_type, func.sum(basis_column)).where(*included_conditions).group_by(CloudCostLineItem.cloud_type)
        ).all():
            by_cloud[cloud_type] = by_cloud.get(cloud_type, _ZERO) + _decimal(amount)
        by_product: dict[str, Decimal] = {}
        for product, amount in db.execute(
            select(CloudCostLineItem.product_name, func.sum(basis_column)).where(*included_conditions).group_by(CloudCostLineItem.product_name)
        ).all():
            name = product or "未分类产品"
            by_product[name] = by_product.get(name, _ZERO) + _decimal(amount)
        total = _decimal(db.scalar(select(func.sum(basis_column)).where(*included_conditions)))

        source_line_count, dated_count, latest_raw = db.execute(
            select(func.count(CloudCostLineItem.id), func.count(CloudCostLineItem.billing_date),
                   func.max(CloudCostLineItem.billing_date)).where(*conditions)
        ).one()
        latest_date = _billing_date(latest_raw)
        included = int(db.scalar(select(func.count(CloudCostLineItem.id)).where(*included_conditions)) or 0)
        undated = source_line_count - dated_count
        missing_basis = int(db.scalar(
            select(func.count(CloudCostLineItem.id)).where(*in_bucket, missing_field.is_(None))
        ) or 0) if missing_field is not None else 0
        fallback_basis = int(db.scalar(
            select(func.count(CloudCostLineItem.id)).where(*in_bucket, CloudCostLineItem.payable_amount.is_(None))
        ) or 0) if amount_basis == "payable" else 0
        return {
            "period": {
                "granularity": granularity,
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "timezone": "Asia/Shanghai",
            },
            "amount_basis": amount_basis,
            "currency": currency.upper(),
            "total": _money_output(total),
            "trend": [{"bucket": key, "amount": _money_output(value)} for key, value in sorted(trend.items())],
            "by_cloud": [
                {"cloud_type": key, "amount": _money_output(value), "share": float((value / total * 100).quantize(_DISPLAY_MONEY, rounding=ROUND_HALF_UP)) if total else 0.0}
                for key, value in sorted(by_cloud.items(), key=lambda item: item[1], reverse=True)
            ],
            "by_product": [
                {"product_name": key, "amount": _money_output(value)}
                for key, value in sorted(by_product.items(), key=lambda item: item[1], reverse=True)[:20]
            ],
            "data_quality": {
                "source_line_count": int(source_line_count or 0),
                "included_line_count": included,
                "undated_line_count": undated,
                "missing_basis_line_count": missing_basis,
                "fallback_basis_line_count": fallback_basis,
                "latest_billing_date": latest_date.isoformat() if latest_date else None,
                "daily_available": included > 0 if granularity == "day" else latest_date is not None,
            },
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def provider_cost_matrix(
        db: Session,
        *,
        anchor_date: date,
        amount_basis: str = "amount",
        system_ids: set[int] | None = None,
        currency: str = "CNY",
    ) -> dict[str, Any]:
        if amount_basis not in {"amount", "payable", "paid", "original"}:
            raise ValidationError("amount_basis不受支持")
        lines = FinOpsService._analytics_lines(
            db,
            start_date=date(anchor_date.year, 1, 1),
            end_date=anchor_date,
            system_ids=system_ids,
            currency=currency,
        )
        accounts = [] if system_ids is not None else db.execute(
            select(CloudAccount).order_by(CloudAccount.cloud_type, CloudAccount.id)
        ).scalars().all()
        configured = {account.cloud_type for account in accounts}
        configured.update(line.cloud_type for line in lines)
        cycle = anchor_date.strftime("%Y-%m")
        quarter_start = f"{anchor_date.year}-{((anchor_date.month - 1) // 3 * 3 + 1):02d}"
        empty_accounts = set()
        if accounts:
            newest = select(func.max(CloudBillSnapshot.id)).where(
                CloudBillSnapshot.billing_cycle == cycle
            ).group_by(CloudBillSnapshot.account_id)
            empty_accounts = set(db.scalars(select(CloudBillSnapshot.account_id).where(
                CloudBillSnapshot.id.in_(newest), CloudBillSnapshot.status == "success",
                CloudBillSnapshot.item_count == 0, CloudBillSnapshot.currency == currency.upper(),
            )))
        grouped: dict[str, list[CloudCostLineItem]] = defaultdict(list)
        for line in lines:
            grouped[line.cloud_type].append(line)
        items = []
        for cloud in sorted(configured):
            rows = grouped.get(cloud, [])
            ids = {account.id for account in accounts if account.cloud_type == cloud}
            empty_month = bool(ids) and ids <= empty_accounts
            daily_supported = empty_month
            month_available = empty_month
            quarter_available = year_available = False
            day_amount = month_amount = quarter_amount = year_amount = _ZERO
            basis_lines = dated_lines = 0
            latest_date: date | None = None
            for row in rows:
                value, _ = _cost_amount(row, amount_basis)
                if value is None:
                    continue
                basis_lines += 1
                row_date = _billing_date(row.billing_date)
                if row_date:
                    dated_lines += 1
                    latest_date = max(latest_date, row_date) if latest_date else row_date
                    if row_date == anchor_date:
                        day_amount += value
                        daily_supported = True
                if row.billing_cycle == cycle:
                    month_amount += value
                    month_available = True
                if quarter_start <= row.billing_cycle <= cycle:
                    quarter_amount += value
                    quarter_available = True
                if row.billing_cycle[:4] == str(anchor_date.year):
                    year_amount += value
                    year_available = True
            items.append({
                "cloud_type": cloud,
                "currency": currency.upper(),
                "day": {"amount": _money_output(day_amount), "available": daily_supported},
                "month": {"amount": _money_output(month_amount), "available": month_available},
                "quarter": {"amount": _money_output(quarter_amount), "available": quarter_available},
                "year": {"amount": _money_output(year_amount), "available": year_available},
                "line_count": len(rows),
                "latest_billing_date": latest_date.isoformat() if latest_date else None,
                "completeness": round(dated_lines / basis_lines * 100, 2) if basis_lines else None,
                "status": "empty" if empty_month else ("complete" if daily_supported else ("partial" if rows else "not_synced")),
            })
        return {
            "anchor_date": anchor_date.isoformat(),
            "amount_basis": amount_basis,
            "currency": currency.upper(),
            "items": items,
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def list_cost_line_items(
        db: Session,
        *,
        billing_cycle: str | None = None,
        unmatched_only: bool = False,
        limit: int = 200,
        system_ids: set[int] | None = None,
        account_id: int | None = None,
        cloud_type: str | None = None,
        product_name: str | None = None,
        billing_status: str | None = None,
        offset: int = 0,
        cloud_types: list[str] | None = None,
        currency: str | None = None,
    ) -> dict[str, Any]:
        """Safe bill-line view for allocation remediation; raw vendor payload stays private."""
        cycle = billing_cycle or FinOpsService.current_cycle()
        stmt = select(CloudCostLineItem).where(CloudCostLineItem.billing_cycle == cycle)
        if system_ids is not None:
            stmt = stmt.where(CloudCostLineItem.cloud_resource_id.in_(
                select(ApplicationResourceBinding.cloud_resource_id).join(
                    Application, Application.id == ApplicationResourceBinding.application_id
                ).where(
                    Application.business_system_id.in_(system_ids),
                    ApplicationResourceBinding.valid_to.is_(None),
                    ApplicationResourceBinding.confidence == "confirmed",
                )
            ))
        if unmatched_only:
            stmt = stmt.where(CloudCostLineItem.cloud_resource_id.is_(None))
        if account_id is not None:
            stmt = stmt.where(CloudCostLineItem.account_id == account_id)
        if cloud_type:
            stmt = stmt.where(CloudCostLineItem.cloud_type == cloud_type)
        if cloud_types:
            stmt = stmt.where(CloudCostLineItem.cloud_type.in_(cloud_types))
        if currency:
            stmt = stmt.where(func.upper(CloudCostLineItem.currency) == currency.upper())
        if product_name:
            stmt = stmt.where(CloudCostLineItem.product_name.ilike(f"%{product_name.strip()}%"))
        if billing_status:
            stmt = stmt.where(CloudCostLineItem.billing_status == billing_status)
        total = int(db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)
        rows = db.execute(
            stmt.order_by(CloudCostLineItem.amount.desc(), CloudCostLineItem.id.desc()).offset(offset).limit(limit)
        ).scalars().all()
        return {
            "billing_cycle": cycle,
            "unmatched_only": unmatched_only,
            "total": total,
            "offset": offset,
            "limit": limit,
            "items": [
                {
                    "id": row.id,
                    "account_id": row.account_id,
                    "cloud_type": row.cloud_type,
                    "cloud_resource_id": row.cloud_resource_id,
                    "resource_identifier": row.resource_identifier,
                    "product_name": row.product_name,
                    "region": row.region,
                    "billing_date": row.billing_date,
                    "amount": row.amount,
                    "payable_amount": row.payable_amount,
                    "paid_amount": row.paid_amount,
                    "discount_amount": row.discount_amount,
                    "original_amount": row.original_amount,
                    "coupon_amount": row.coupon_amount,
                    "refund_amount": row.refund_amount,
                    "arrears_amount": row.arrears_amount,
                    "billing_status": row.billing_status,
                    "source_synced_at": row.source_synced_at,
                    "currency": row.currency,
                }
                for row in rows
            ],
        }

    @staticmethod
    def billing_reconciliation(db: Session, *, billing_cycle: str | None = None) -> dict[str, Any]:
        cycle = billing_cycle or FinOpsService.current_cycle()
        accounts = db.execute(select(CloudAccount).order_by(CloudAccount.cloud_type, CloudAccount.name)).scalars().all()
        account_ids = [account.id for account in accounts]
        product_stats = {
            int(account_id): (int(row_count), _decimal(total), currency_min, currency_max)
            for account_id, row_count, total, currency_min, currency_max in db.execute(
                select(
                    CloudResourceCost.account_id,
                    func.count(CloudResourceCost.id),
                    func.coalesce(func.sum(CloudResourceCost.amount), 0),
                    func.min(CloudResourceCost.currency), func.max(CloudResourceCost.currency),
                )
                .where(
                    CloudResourceCost.account_id.in_(account_ids),
                    CloudResourceCost.billing_cycle == cycle,
                    CloudResourceCost.is_deleted.is_(False),
                )
                .group_by(CloudResourceCost.account_id)
            ).all()
        } if account_ids else {}
        resource_totals = {
            int(account_id): (_decimal(total), currency_min, currency_max)
            for account_id, total, currency_min, currency_max in db.execute(
                select(
                    CloudCostLineItem.account_id,
                    func.coalesce(func.sum(CloudCostLineItem.amount), 0),
                    func.min(CloudCostLineItem.currency), func.max(CloudCostLineItem.currency),
                )
                .where(
                    CloudCostLineItem.account_id.in_(account_ids),
                    CloudCostLineItem.billing_cycle == cycle,
                )
                .group_by(CloudCostLineItem.account_id)
            ).all()
        } if account_ids else {}
        latest_snapshots: dict[int, CloudBillSnapshot] = {}
        if account_ids:
            snapshots = db.execute(
                select(CloudBillSnapshot).options(load_only(
                    CloudBillSnapshot.account_id, CloudBillSnapshot.status, CloudBillSnapshot.error_message,
                    CloudBillSnapshot.sync_batch_no, CloudBillSnapshot.created_at,
                ))
                .where(
                    CloudBillSnapshot.account_id.in_(account_ids),
                    CloudBillSnapshot.billing_cycle == cycle,
                )
                .order_by(CloudBillSnapshot.account_id, CloudBillSnapshot.id.desc())
            ).scalars().all()
            for snapshot in snapshots:
                latest_snapshots.setdefault(snapshot.account_id, snapshot)
        items = []
        for account in accounts:
            product_row_count, product_total, pmin, pmax = product_stats.get(account.id, (0, _ZERO, None, None))
            resource_total, rmin, rmax = resource_totals.get(account.id, (_ZERO, None, None))
            currencies = {value for value in (pmin, pmax, rmin, rmax) if value}
            snapshot = latest_snapshots.get(account.id)
            difference = resource_total - product_total
            tolerance = max(abs(product_total) * Decimal("0.01"), _DISPLAY_MONEY)
            if not snapshot or snapshot.status != "success":
                status = "pending"
                explanation = snapshot.error_message if snapshot else "尚未同步资源级账单"
            elif currencies - {"CNY"}:
                status = "review"
                explanation = "此对账页使用人民币口径，账单币种需单独核对"
            elif product_total == 0 and product_row_count == 0:
                status = "review"
                explanation = "缺少产品级汇总，需与云厂商账单核对"
            elif abs(difference) <= tolerance:
                status = "matched"
                explanation = "差异在 1% 容差内"
            else:
                status = "mismatch"
                explanation = "可能存在出账延迟、退款调整或账单口径差异"
            items.append({
                "account_id": account.id,
                "account_name": account.name,
                "cloud_type": account.cloud_type,
                "product_total": None if currencies - {"CNY"} else _money_output(product_total),
                "resource_total": None if currencies - {"CNY"} else _money_output(resource_total),
                "difference": None if currencies - {"CNY"} else _money_output(difference),
                "status": status,
                "explanation": explanation,
                "snapshot_status": snapshot.status if snapshot else None,
                "sync_batch_no": snapshot.sync_batch_no if snapshot else None,
                "synced_at": snapshot.created_at if snapshot else None,
            })
        return {"billing_cycle": cycle, "items": items}

    @staticmethod
    def data_quality(db: Session) -> dict[str, Any]:
        active_resources = int(db.scalar(select(func.count(CloudResource.id)).where(CloudResource.inventory_state == "active")) or 0)
        confirmed_resources = int(db.scalar(select(func.count(func.distinct(ApplicationResourceBinding.cloud_resource_id))).where(
            ApplicationResourceBinding.valid_to.is_(None),
            ApplicationResourceBinding.confidence == "confirmed",
        )) or 0)
        # "Mappable" = the resource can be auto-attributed to an application by a
        # name rule OR by full ops:* tags. Name coverage keeps 京东/百度 (which
        # cannot tag) out of the false-negative bucket. Field names kept for the
        # existing frontend; the number now reflects name-or-tag coverage.
        apps_with_rules = list(db.execute(select(Application).where(
            Application.status == "active",
            Application.lifecycle_status == "active",
        )).scalars().all())
        ownership_matcher = PreparedNameMatcher(apps_with_rules)
        apps_by_code = {row.code.casefold(): row for row in apps_with_rules if row.code}
        systems = {row.id: row for row in db.execute(select(BusinessSystem)).scalars().all()}
        apps_by_system_code: dict[str, list[Application]] = defaultdict(list)
        for application in apps_with_rules:
            system = systems.get(application.business_system_id)
            if system is not None:
                apps_by_system_code[system.code.casefold()].append(application)
        mappable_resources = 0
        ambiguous_resources = 0
        for instance_name, res_tags in db.execute(
            select(CloudResource.instance_name, CloudResource.tags).where(CloudResource.inventory_state == "active")
        ).all():
            result = _name_or_tag_match(
                instance_name,
                res_tags,
                ownership_matcher,
                apps_by_code,
                apps_by_system_code,
                require_complete_tags=True,
            )
            if result.is_unique:
                mappable_resources += 1
            elif result.is_ambiguous:
                ambiguous_resources += 1
        cycle = FinOpsService.current_cycle()
        line_count = int(db.scalar(select(func.count(CloudCostLineItem.id)).where(CloudCostLineItem.billing_cycle == cycle)) or 0)
        matched_lines = int(db.scalar(select(func.count(CloudCostLineItem.id)).where(
            CloudCostLineItem.billing_cycle == cycle, CloudCostLineItem.cloud_resource_id.is_not(None)
        )) or 0)
        executed = int(db.scalar(select(func.count(FinOpsRecommendation.id)).where(
            FinOpsRecommendation.status.in_(("executed", "verified"))
        )) or 0)
        verified = int(db.scalar(select(func.count(FinOpsRecommendation.id)).where(FinOpsRecommendation.status == "verified")) or 0)
        breakdown = FinOpsService.cost_breakdown(db, billing_cycle=cycle)
        percent = lambda numerator, denominator: round(numerator / denominator * 100, 2) if denominator else 0.0
        return {
            "billing_cycle": cycle,
            "resource_ownership_rate": percent(confirmed_resources, active_resources),
            "cost_allocation_rate": breakdown["allocation_coverage"],
            "tag_compliance_rate": percent(mappable_resources, active_resources),
            "bill_match_rate": percent(matched_lines, line_count),
            "recommendation_verification_rate": percent(verified, executed),
            "counts": {
                "active_resources": active_resources,
                "confirmed_resources": confirmed_resources,
                "tagged_resources": mappable_resources,
                "mappable_resources": mappable_resources,
                "ambiguous_resources": ambiguous_resources,
                "invalid_name_patterns": len(ownership_matcher.invalid_patterns),
                "timed_out_name_patterns": len(ownership_matcher.timed_out_patterns),
                "line_items": line_count,
                "matched_line_items": matched_lines,
                "executed_recommendations": executed,
                "verified_recommendations": verified,
            },
        }
