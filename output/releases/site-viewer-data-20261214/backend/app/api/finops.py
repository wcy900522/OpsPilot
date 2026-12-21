"""Cloud Cost Governance APIs."""
from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
from app.database.session import get_db
from app.models.user import User
from app.models.application import Application
from app.models.environment import Environment
from app.models.finops import (
    ApplicationComponent,
    ApplicationResourceBinding,
    ApplicationResourceRequirement,
    BusinessSystem,
    CostAllocationRule,
    FinOpsBusinessMetric,
    FinOpsBudget,
    FinOpsRecommendation,
    FinOpsTask,
)
from app.schemas.common import ApiResponse, ok
from app.schemas.finops import (
    ApplicationComponentCreate,
    BudgetCreate,
    BudgetUpdate,
    BusinessMetricUpsert,
    BusinessSystemCreate,
    BusinessSystemUpdate,
    CostAllocationRuleCreate,
    CostAllocationRuleUpdate,
    RecommendationAction,
    RecommendationVerify,
    ResourceBindingCreate,
    ResourceBindingUpdate,
    ResourceRequirementCreate,
    ResourceRequirementUpdate,
)
from app.services.finops_service import FinOpsService
from app.services.finops_dashboard_service import FinOpsDashboardService
from app.services import finops_task_service

router = APIRouter(prefix="/finops", tags=["云成本与效率治理 FinOps"])


def _scope(db: Session, user: User) -> tuple[set[int] | None, set[int] | None]:
    return FinOpsService.data_scope(db, user_id=user.id, role=user.role)


def _audit_business_system_snapshot(item: BusinessSystem) -> dict:
    """Keep governance identity and ownership, never free-form business data."""
    return {
        "id": item.id,
        "code": item.code,
        "name": item.name,
        "department": item.department,
        "business_line": item.business_line,
        "cost_center_code": item.cost_center_code,
        "owner_id": item.owner_id,
        "criticality": item.criticality,
        "status": item.status,
        "description_configured": bool(item.description),
        "tags_configured": bool(item.tags),
    }


def _audit_allocation_rule_snapshot(item: CostAllocationRule) -> dict:
    """Retain the governed allocation scope, not the free-form rule body."""
    return {
        "id": item.id,
        "name": item.name,
        "status": item.status,
        "priority": item.priority,
        "allocation_method": item.allocation_method,
        "business_system_id": item.business_system_id,
        "application_id": item.application_id,
        "account_id": item.account_id,
        "cloud_type": item.cloud_type,
        "product_name": item.product_name,
        "allocation_ratio": str(item.allocation_ratio),
        "valid_from": item.valid_from,
        "valid_to": item.valid_to,
        "rule_definition_configured": bool(item.rule_definition),
    }


def _audit_budget_snapshot(item: FinOpsBudget) -> dict:
    """Budget figures are auditable; notes are free-form and deliberately excluded."""
    return {
        "id": item.id,
        "scope_type": item.scope_type,
        "scope_id": item.scope_id,
        "billing_cycle": item.billing_cycle,
        "amount": str(item.amount),
        "currency": item.currency,
        "alert_threshold": str(item.alert_threshold),
        "owner_id": item.owner_id,
        "status": item.status,
        "note_configured": bool(item.note),
    }


def _audit_recommendation_snapshot(item: FinOpsRecommendation) -> dict:
    """Capture lifecycle evidence without exposing findings, notes or rollback plans."""
    return {
        "id": item.id,
        "recommendation_type": item.recommendation_type,
        "status": item.status,
        "priority": item.priority,
        "risk_level": item.risk_level,
        "application_id": item.application_id,
        "cloud_resource_id": item.cloud_resource_id,
        "estimated_monthly_saving": str(item.estimated_monthly_saving),
        "currency": item.currency,
        "assignee_id": item.assignee_id,
        "approved_by": item.approved_by,
        "executed_by": item.executed_by,
        "verified_saving": None if item.verified_saving is None else str(item.verified_saving),
        "due_at": item.due_at.isoformat() if item.due_at else None,
        "evidence_configured": bool(item.evidence),
        "execution_reference_configured": bool(item.execution_reference),
        "rollback_plan_configured": bool(item.rollback_plan),
        "note_configured": bool(item.note),
    }


def _audit_task_snapshot(item: FinOpsTask) -> dict:
    """Represent accepted asynchronous governance work without recording its payload/result."""
    return {
        "id": item.id,
        "task_no": item.task_no,
        "action": item.action,
        "status": item.status,
        "retry_count": item.retry_count,
        "started": bool(item.started_at),
        "ended": bool(item.ended_at),
        "payload_configured": bool(item.payload),
        "result_configured": bool(item.result),
        "error_present": bool(item.error_message),
    }


def _audit_component_snapshot(item: ApplicationComponent) -> dict:
    return {
        "id": item.id,
        "application_id": item.application_id,
        "code": item.code,
        "name": item.name,
        "component_type": item.component_type,
        "owner_id": item.owner_id,
        "status": item.status,
        "description_configured": bool(item.description),
        "tags_configured": bool(item.tags),
    }


def _audit_requirement_snapshot(item: ApplicationResourceRequirement) -> dict:
    return {
        "id": item.id,
        "application_id": item.application_id,
        "application_service_id": item.application_service_id,
        "environment_id": item.environment_id,
        "resource_type": item.resource_type,
        "role": item.role,
        "quantity": item.quantity,
        "required": item.required,
        "shared_allowed": item.shared_allowed,
        "status": item.status,
        "desired_spec_configured": bool(item.desired_spec),
        "capacity_baseline_configured": bool(item.capacity_baseline),
        "description_configured": bool(item.description),
    }


def _audit_binding_snapshot(item: ApplicationResourceBinding) -> dict:
    return {
        "id": item.id,
        "application_id": item.application_id,
        "application_service_id": item.application_service_id,
        "environment_id": item.environment_id,
        "cloud_resource_id": item.cloud_resource_id,
        "relation_role": item.relation_role,
        "ownership_type": item.ownership_type,
        "mapping_source": item.mapping_source,
        "confidence": item.confidence,
        "allocation_ratio": str(item.allocation_ratio),
        "valid_from": item.valid_from,
        "valid_to": item.valid_to,
        "confirmed_by": item.confirmed_by,
        "confirmed_at": item.confirmed_at.isoformat() if item.confirmed_at else None,
        "note_configured": bool(item.note),
    }


def _audit_business_metric_snapshot(item: FinOpsBusinessMetric) -> dict:
    return {
        "id": item.id,
        "business_system_id": item.business_system_id,
        "billing_cycle": item.billing_cycle,
        "metric_name": item.metric_name,
        "metric_value": item.metric_value,
        "unit": item.unit,
        "source": item.source,
        "note_configured": bool(item.note),
    }


@router.get("/executive-summary", response_model=ApiResponse[dict], summary="成本经营驾驶舱")
def executive_summary(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    currency: str | None = Query(None, min_length=3, max_length=16),
    department: str | None = Query(None),
    business_system_id: int | None = Query(None, ge=1),
    application_id: int | None = Query(None, ge=1),
    environment_id: int | None = Query(None, ge=1),
    cost_center_code: str | None = Query(None),
    cloud_type: list[str] | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "overview")),
):
    system_ids, _ = _scope(db, user)
    requested_systems: set[int] | None = None
    if department or cost_center_code:
        stmt = select(BusinessSystem.id)
        if department:
            stmt = stmt.where(BusinessSystem.department == department)
        if cost_center_code:
            stmt = stmt.where(BusinessSystem.cost_center_code == cost_center_code)
        requested_systems = set(db.execute(stmt).scalars().all())
    if business_system_id is not None:
        requested_systems = ({business_system_id} if requested_systems is None else requested_systems & {business_system_id})
    if requested_systems is not None:
        system_ids = requested_systems if system_ids is None else system_ids & requested_systems
    application_ids = {application_id} if application_id is not None else None
    if application_ids is not None:
        _, scoped_apps = _scope(db, user)
        if scoped_apps is not None:
            application_ids &= scoped_apps
    environment_ids = {environment_id} if environment_id is not None else None
    if environment_id is not None:
        environment = db.get(Environment, environment_id)
        if not environment or (application_ids is not None and environment.application_id not in application_ids):
            environment_ids = set()
        elif application_ids is None:
            application_ids = {environment.application_id}
    return ok(FinOpsService.executive_summary(
        db, billing_cycle=billing_cycle, system_ids=system_ids,
        application_ids=application_ids, environment_ids=environment_ids,
        cloud_types=set(cloud_type or []) or None,
        currency=currency,
    ))


@router.get("/cost-analytics/summary", response_model=ApiResponse[dict], summary="日月年费用分析")
def cost_analytics_summary(
    start_date: date = Query(...),
    end_date: date = Query(...),
    granularity: str = Query("month", pattern="^(day|month|quarter|year)$"),
    amount_basis: str = Query("amount", pattern="^(amount|payable|paid|original)$"),
    cloud_type: list[str] | None = Query(None),
    account_id: int | None = Query(None, ge=1),
    product_name: str | None = Query(None, max_length=128),
    currency: str = Query("CNY", min_length=3, max_length=16),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    system_ids, _ = _scope(db, user)
    return ok(FinOpsService.cost_analytics_summary(
        db,
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,
        amount_basis=amount_basis,
        system_ids=system_ids,
        cloud_types=set(cloud_type or []) or None,
        account_id=account_id,
        product_name=product_name,
        currency=currency,
    ))


@router.get("/cost-analytics/providers", response_model=ApiResponse[dict], summary="各云日月年费用矩阵")
def provider_cost_matrix(
    anchor_date: date = Query(...),
    amount_basis: str = Query("amount", pattern="^(amount|payable|paid|original)$"),
    currency: str = Query("CNY", min_length=3, max_length=16),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    system_ids, _ = _scope(db, user)
    return ok(FinOpsService.provider_cost_matrix(
        db,
        anchor_date=anchor_date,
        amount_basis=amount_basis,
        system_ids=system_ids,
        currency=currency,
    ))


@router.get("/cost-flow", response_model=ApiResponse[dict], summary="真实成本流向")
def cost_flow(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    amount_basis: str = Query("amount", pattern="^(amount|payable|paid|original)$"),
    currency: str = Query("CNY", min_length=3, max_length=16),
    department: str | None = Query(None),
    business_system_id: int | None = Query(None, ge=1),
    application_id: int | None = Query(None, ge=1),
    environment_id: int | None = Query(None, ge=1),
    cost_center_code: str | None = Query(None),
    cloud_type: list[str] | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    system_ids, scoped_application_ids = _scope(db, user)
    requested_systems: set[int] | None = None
    if department or cost_center_code:
        stmt = select(BusinessSystem.id)
        if department:
            stmt = stmt.where(BusinessSystem.department == department)
        if cost_center_code:
            stmt = stmt.where(BusinessSystem.cost_center_code == cost_center_code)
        requested_systems = set(db.execute(stmt).scalars().all())
    if business_system_id is not None:
        requested_systems = ({business_system_id} if requested_systems is None else requested_systems & {business_system_id})
    if requested_systems is not None:
        system_ids = requested_systems if system_ids is None else system_ids & requested_systems

    application_ids = {application_id} if application_id is not None else scoped_application_ids
    if application_id is not None and scoped_application_ids is not None:
        application_ids &= scoped_application_ids
    environment_ids = {environment_id} if environment_id is not None else None
    if environment_id is not None:
        environment = db.get(Environment, environment_id)
        if not environment or (application_ids is not None and environment.application_id not in application_ids):
            environment_ids = set()
        else:
            application_ids = {environment.application_id}

    return ok(FinOpsDashboardService.cost_flow(
        db,
        billing_cycle=billing_cycle or FinOpsService.current_cycle(),
        amount_basis=amount_basis,
        currency=currency,
        cloud_types=set(cloud_type or []) or None,
        system_ids=system_ids,
        application_ids=application_ids,
        environment_ids=environment_ids,
    ))


@router.get("/business-systems", response_model=ApiResponse[list[dict]], summary="业务系统列表")
def list_business_systems(
    keyword: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "read")),
):
    system_ids, _ = _scope(db, user)
    return ok(FinOpsService.list_business_systems(db, keyword=keyword, system_ids=system_ids))


@router.post("/business-systems", response_model=ApiResponse[dict], summary="创建业务系统")
def create_business_system(
    payload: BusinessSystemCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "governance_manage")),
    request: Request = None,
):
    item = FinOpsService.create_business_system(db, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="finops_business_system", entity_id=item.id,
        before=None, after=_audit_business_system_snapshot(item),
    )
    return ok(FinOpsService._business_item(item))


@router.put("/business-systems/{system_id}", response_model=ApiResponse[dict], summary="更新业务系统")
def update_business_system(
    system_id: int,
    payload: BusinessSystemUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "governance_manage")),
    request: Request = None,
):
    existing = db.get(BusinessSystem, system_id)
    before = _audit_business_system_snapshot(existing) if existing else None
    item = FinOpsService.update_business_system(db, system_id=system_id, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="finops_business_system", entity_id=item.id,
        before=before, after=_audit_business_system_snapshot(item),
    )
    return ok(FinOpsService._business_item(item))


@router.get("/business-costs", response_model=ApiResponse[dict], summary="业务系统成本")
def business_costs(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    currency: str | None = Query(None, min_length=3, max_length=16),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    system_ids, _ = _scope(db, user)
    return ok(FinOpsService.cost_breakdown(db, billing_cycle=billing_cycle, system_ids=system_ids, currency=currency))


@router.get("/business-systems/{system_id}/costs", response_model=ApiResponse[dict], summary="单业务系统成本")
def business_system_costs(
    system_id: int,
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    system_ids, _ = _scope(db, user)
    if system_ids is not None and system_id not in system_ids:
        from app.core.exceptions import PermissionDeniedError
        raise PermissionDeniedError("无权访问该业务系统成本")
    return ok(FinOpsService.business_system_cost_detail(db, system_id=system_id, billing_cycle=billing_cycle))


@router.post("/cost-line-items/sync", response_model=ApiResponse[dict], summary="同步资源级账单")
@router.post("/costs/sync", response_model=ApiResponse[dict], summary="同步资源级账单（标准路径）")
def sync_cost_line_items(
    billing_cycle: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    cloud_type: list[str] | None = Query(None),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_sync")),
    request: Request = None,
):
    task, created = finops_task_service.enqueue_task(db, action="cost_line_items_sync", payload={"billing_cycle": billing_cycle, "cloud_types": cloud_type or []}, user_id=user.id)
    if created and background_tasks is not None:
        background_tasks.add_task(finops_task_service.run_task, task.id)
    if created:
        record_audit_change(
            request, entity="finops_task", entity_id=task.id,
            before=None, after=_audit_task_snapshot(task),
        )
    return ok({**finops_task_service.task_item(task), "created": created})


@router.post("/resource-metrics/sync", response_model=ApiResponse[dict], summary="同步资源利用率指标")
def sync_resource_metrics(
    cloud_type: list[str] | None = Query(None),
    hours: int = Query(24, ge=1, le=168),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "metrics_sync")),
    request: Request = None,
):
    task, created = finops_task_service.enqueue_task(db, action="resource_metrics_sync", payload={"hours": hours, "cloud_types": cloud_type or []}, user_id=user.id)
    if created and background_tasks is not None:
        background_tasks.add_task(finops_task_service.run_task, task.id)
    if created:
        record_audit_change(
            request, entity="finops_task", entity_id=task.id,
            before=None, after=_audit_task_snapshot(task),
        )
    return ok({**finops_task_service.task_item(task), "created": created})


@router.get("/tasks", response_model=ApiResponse[list[dict]], summary="FinOps 后台任务")
def list_finops_tasks(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("finops", "cost_read")),
):
    return ok(finops_task_service.list_tasks(db))


@router.post("/tasks/{task_id}/retry", response_model=ApiResponse[dict], summary="重试 FinOps 任务")
def retry_finops_task(
    task_id: int,
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "governance_manage")),
    request: Request = None,
):
    existing = db.get(FinOpsTask, task_id)
    before = _audit_task_snapshot(existing) if existing else None
    task = finops_task_service.retry_task(db, task_id=task_id, user_id=user.id)
    if background_tasks is not None:
        background_tasks.add_task(finops_task_service.run_task, task.id)
    record_audit_change(
        request, entity="finops_task", entity_id=task.id,
        before=before, after=_audit_task_snapshot(task),
    )
    return ok(finops_task_service.task_item(task))


@router.get("/cost-line-items", response_model=ApiResponse[dict], summary="资源级账单明细")
def list_cost_line_items(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    unmatched_only: bool = Query(False),
    limit: int = Query(200, ge=1, le=1000),
    page: int = Query(1, ge=1),
    account_id: int | None = Query(None, ge=1),
    cloud_type: list[str] | None = Query(None),
    currency: str | None = Query(None, min_length=3, max_length=16),
    product_name: str | None = Query(None),
    billing_status: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    system_ids, _ = _scope(db, user)
    return ok(FinOpsService.list_cost_line_items(
        db, billing_cycle=billing_cycle, unmatched_only=unmatched_only, limit=limit,
        offset=(page - 1) * limit,
        system_ids=system_ids, account_id=account_id, cloud_types=cloud_type, currency=currency,
        product_name=product_name, billing_status=billing_status,
    ))


@router.get("/cost-line-items/export", summary="导出资源级账单 CSV")
def export_cost_line_items(
    request: Request,
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    cloud_type: list[str] | None = Query(None),
    currency: str | None = Query(None, min_length=3, max_length=16),
    product_name: str | None = Query(None),
    billing_status: str | None = Query(None),
    unmatched_only: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
    _: User = Depends(require_permission("finops", "cost_export")),
):
    system_ids, _ = _scope(db, user)
    data = FinOpsService.list_cost_line_items(
        db, billing_cycle=billing_cycle, limit=100000, system_ids=system_ids,
        cloud_types=cloud_type, currency=currency, product_name=product_name, billing_status=billing_status, unmatched_only=unmatched_only,
    )
    output = io.StringIO()
    columns = [
        "billing_date", "cloud_type", "account_id", "resource_identifier", "product_name", "region",
        "original_amount", "discount_amount", "payable_amount", "paid_amount", "coupon_amount",
        "refund_amount", "arrears_amount", "currency", "billing_status", "source_synced_at",
    ]
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(data["items"])
    content = "\ufeff" + output.getvalue()
    filename = f"cloud-cost-{data['billing_cycle']}.csv"
    record_audit_change(request, entity="finops_cost_export", entity_id=data["billing_cycle"], before=None,
                        after={"row_count": len(data["items"]), "scoped": system_ids is not None})
    return StreamingResponse(
        iter([content.encode("utf-8")]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "private, no-store"},
    )


@router.get("/billing-reconciliation", response_model=ApiResponse[dict], summary="云账单口径对账")
def billing_reconciliation(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("finops", "allocation_manage")),
):
    return ok(FinOpsService.billing_reconciliation(db, billing_cycle=billing_cycle))


@router.get("/data-quality", response_model=ApiResponse[dict], summary="FinOps 数据质量指标")
def data_quality(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("finops", "governance_manage")),
):
    return ok(FinOpsService.data_quality(db))


@router.get("/unit-costs", response_model=ApiResponse[list[dict]], summary="单位业务成本")
def unit_costs(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    system_ids, _ = _scope(db, user)
    return ok(FinOpsService.unit_costs(db, billing_cycle=billing_cycle, system_ids=system_ids))


@router.post("/business-metrics", response_model=ApiResponse[dict], summary="维护业务量指标")
def upsert_business_metric(
    payload: BusinessMetricUpsert,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "governance_manage")),
    request: Request = None,
):
    existing = db.scalar(select(FinOpsBusinessMetric).where(
        FinOpsBusinessMetric.business_system_id == payload.business_system_id,
        FinOpsBusinessMetric.billing_cycle == payload.billing_cycle,
        FinOpsBusinessMetric.metric_name == payload.metric_name,
    ))
    before = _audit_business_metric_snapshot(existing) if existing else None
    item = FinOpsService.upsert_business_metric(db, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="finops_business_metric", entity_id=item.id,
        before=before, after=_audit_business_metric_snapshot(item),
    )
    return ok({"id": item.id, "business_system_id": item.business_system_id, "billing_cycle": item.billing_cycle, "metric_name": item.metric_name})


@router.get("/cloud-cost-comparison", response_model=ApiResponse[list[dict]], summary="跨云同类资源成本对比")
def cloud_cost_comparison(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    system_ids, _ = _scope(db, user)
    return ok(FinOpsService.cloud_cost_comparison(db, billing_cycle=billing_cycle, system_ids=system_ids))


@router.get("/allocation-rules", response_model=ApiResponse[list[dict]], summary="费用分摊规则")
def allocation_rules(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("finops", "cost_read")),
):
    return ok(FinOpsService.list_allocation_rules(db))


@router.post("/allocation-rules", response_model=ApiResponse[dict], summary="创建费用分摊规则")
def create_allocation_rule(
    payload: CostAllocationRuleCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "allocation_manage")),
    request: Request = None,
):
    item = FinOpsService.create_allocation_rule(db, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="finops_allocation_rule", entity_id=item.id,
        before=None, after=_audit_allocation_rule_snapshot(item),
    )
    return ok({"id": item.id, "name": item.name, "status": item.status})


@router.put("/allocation-rules/{rule_id}", response_model=ApiResponse[dict], summary="更新费用分摊规则")
def update_allocation_rule(
    rule_id: int,
    payload: CostAllocationRuleUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "allocation_manage")),
    request: Request = None,
):
    existing = db.get(CostAllocationRule, rule_id)
    before = _audit_allocation_rule_snapshot(existing) if existing else None
    item = FinOpsService.update_allocation_rule(db, rule_id=rule_id, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="finops_allocation_rule", entity_id=item.id,
        before=before, after=_audit_allocation_rule_snapshot(item),
    )
    return ok({"id": item.id, "name": item.name, "status": item.status})


@router.get("/allocation-runs", response_model=ApiResponse[list[dict] | dict], summary="分摊重算历史")
def allocation_runs(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    page: int | None = Query(None, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("finops", "cost_read")),
):
    return ok(FinOpsService.list_allocation_runs(db, billing_cycle=billing_cycle, page=page, page_size=page_size))


@router.get("/allocation-runs/{run_id}/results", response_model=ApiResponse[list[dict]], summary="分摊快照明细")
def allocation_run_results(
    run_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("finops", "cost_read")),
):
    return ok(FinOpsService.allocation_run_results(db, run_id=run_id))


@router.post("/allocations/recalculate", response_model=ApiResponse[dict], summary="重算并保存分摊快照")
def recalculate_allocations(
    billing_cycle: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    note: str | None = Query(None, max_length=2000),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "allocation_manage")),
    request: Request = None,
):
    task, created = finops_task_service.enqueue_task(db, action="allocation_recalculate", payload={"billing_cycle": billing_cycle, "note": note}, user_id=user.id)
    if created and background_tasks is not None:
        background_tasks.add_task(finops_task_service.run_task, task.id)
    if created:
        record_audit_change(
            request, entity="finops_task", entity_id=task.id,
            before=None, after=_audit_task_snapshot(task),
        )
    return ok({**finops_task_service.task_item(task), "created": created})


@router.get("/budgets", response_model=ApiResponse[list[dict]], summary="预算列表")
def list_budgets(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("finops", "budget_manage")),
):
    return ok(FinOpsService.list_budgets(db, billing_cycle=billing_cycle))


@router.post("/budgets", response_model=ApiResponse[dict], summary="创建预算")
def create_budget(
    payload: BudgetCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "budget_manage")),
    request: Request = None,
):
    item = FinOpsService.create_budget(db, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="finops_budget", entity_id=item.id,
        before=None, after=_audit_budget_snapshot(item),
    )
    return ok({"id": item.id, "billing_cycle": item.billing_cycle, "amount": item.amount})


@router.put("/budgets/{budget_id}", response_model=ApiResponse[dict], summary="更新预算")
def update_budget(
    budget_id: int,
    payload: BudgetUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "budget_manage")),
    request: Request = None,
):
    existing = db.get(FinOpsBudget, budget_id)
    before = _audit_budget_snapshot(existing) if existing else None
    item = FinOpsService.update_budget(db, budget_id=budget_id, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="finops_budget", entity_id=item.id,
        before=before, after=_audit_budget_snapshot(item),
    )
    return ok({"id": item.id, "billing_cycle": item.billing_cycle, "amount": item.amount, "status": item.status})


@router.post("/budgets/notify", response_model=ApiResponse[dict], summary="发送预算预警")
def notify_budgets(
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "budget_manage")),
    request: Request = None,
):
    task, created = finops_task_service.enqueue_task(
        db, action="budget_notify", payload={"billing_cycle": billing_cycle}, user_id=user.id
    )
    if created and background_tasks is not None:
        background_tasks.add_task(finops_task_service.run_task, task.id)
    if created:
        record_audit_change(
            request, entity="finops_task", entity_id=task.id,
            before=None, after=_audit_task_snapshot(task),
        )
    return ok({**finops_task_service.task_item(task), "created": created})


@router.get("/efficiency/findings", response_model=ApiResponse[list[dict]], summary="资源效率发现")
def efficiency_findings(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "recommendation_read")),
):
    _, application_ids = _scope(db, user)
    return ok(FinOpsService.efficiency_findings(db, application_ids=application_ids))


@router.get("/recommendations", response_model=ApiResponse[list[dict]], summary="优化建议列表")
def list_recommendations(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "recommendation_read")),
):
    _, application_ids = _scope(db, user)
    return ok(FinOpsService.list_recommendations(db, application_ids=application_ids))


@router.post("/recommendations/generate", response_model=ApiResponse[dict], summary="生成优化建议")
def generate_recommendations(
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "recommendation_manage")),
    request: Request = None,
):
    task, created = finops_task_service.enqueue_task(db, action="recommendation_generate", payload={}, user_id=user.id)
    if created and background_tasks is not None:
        background_tasks.add_task(finops_task_service.run_task, task.id)
    if created:
        record_audit_change(
            request, entity="finops_task", entity_id=task.id,
            before=None, after=_audit_task_snapshot(task),
        )
    return ok({**finops_task_service.task_item(task), "created": created})


@router.post("/recommendations/{recommendation_id}/approve", response_model=ApiResponse[dict], summary="审批优化建议")
def approve_recommendation(
    recommendation_id: int, payload: RecommendationAction,
    db: Session = Depends(get_db), user: User = Depends(require_permission("finops", "recommendation_approve")),
    request: Request = None,
):
    existing = db.get(FinOpsRecommendation, recommendation_id)
    before = _audit_recommendation_snapshot(existing) if existing else None
    item = FinOpsService.transition_recommendation(
        db, recommendation_id=recommendation_id, target_status="approved", user_id=user.id,
        note=payload.note, assignee_id=payload.assignee_id, due_at=payload.due_at,
    )
    record_audit_change(
        request, entity="finops_recommendation", entity_id=item.id,
        before=before, after=_audit_recommendation_snapshot(item),
    )
    return ok({"id": item.id, "status": item.status})


@router.post("/recommendations/{recommendation_id}/execute", response_model=ApiResponse[dict], summary="登记优化建议执行")
def execute_recommendation(
    recommendation_id: int, payload: RecommendationAction,
    db: Session = Depends(get_db), user: User = Depends(require_permission("finops", "recommendation_execute")),
    request: Request = None,
):
    existing = db.get(FinOpsRecommendation, recommendation_id)
    before = _audit_recommendation_snapshot(existing) if existing else None
    item = FinOpsService.transition_recommendation(
        db, recommendation_id=recommendation_id, target_status="executed", user_id=user.id,
        note=payload.note, execution_reference=payload.execution_reference, rollback_plan=payload.rollback_plan,
    )
    record_audit_change(
        request, entity="finops_recommendation", entity_id=item.id,
        before=before, after=_audit_recommendation_snapshot(item),
    )
    return ok({"id": item.id, "status": item.status})


@router.post("/recommendations/{recommendation_id}/auto-execute", response_model=ApiResponse[dict], summary="自动执行低风险优化建议")
def auto_execute_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "recommendation_execute")),
    request: Request = None,
):
    existing = db.get(FinOpsRecommendation, recommendation_id)
    before = _audit_recommendation_snapshot(existing) if existing else None
    item = FinOpsService.auto_execute_recommendation(
        db, recommendation_id=recommendation_id, user_id=user.id
    )
    record_audit_change(
        request, entity="finops_recommendation", entity_id=item.id,
        before=before, after=_audit_recommendation_snapshot(item),
    )
    return ok({"id": item.id, "status": item.status, "execution_reference": item.execution_reference})


@router.post("/recommendations/{recommendation_id}/rollback", response_model=ApiResponse[dict], summary="回滚自动优化建议")
def rollback_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "recommendation_execute")),
    request: Request = None,
):
    existing = db.get(FinOpsRecommendation, recommendation_id)
    before = _audit_recommendation_snapshot(existing) if existing else None
    item = FinOpsService.rollback_recommendation(
        db, recommendation_id=recommendation_id, user_id=user.id
    )
    record_audit_change(
        request, entity="finops_recommendation", entity_id=item.id,
        before=before, after=_audit_recommendation_snapshot(item),
    )
    return ok({"id": item.id, "status": item.status})


@router.post("/recommendations/{recommendation_id}/verify-savings", response_model=ApiResponse[dict], summary="验证优化收益")
def verify_recommendation_savings(
    recommendation_id: int, payload: RecommendationVerify,
    db: Session = Depends(get_db), user: User = Depends(require_permission("finops", "recommendation_manage")),
    request: Request = None,
):
    existing = db.get(FinOpsRecommendation, recommendation_id)
    before = _audit_recommendation_snapshot(existing) if existing else None
    item = FinOpsService.transition_recommendation(
        db, recommendation_id=recommendation_id, target_status="verified", user_id=user.id,
        note=payload.note, verified_saving=payload.verified_saving,
    )
    record_audit_change(
        request, entity="finops_recommendation", entity_id=item.id,
        before=before, after=_audit_recommendation_snapshot(item),
    )
    return ok({"id": item.id, "status": item.status, "verified_saving": item.verified_saving})


@router.get("/audit-logs", response_model=ApiResponse[list[dict]], summary="FinOps 审计日志")
def list_audit_logs(
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("finops", "governance_manage")),
):
    return ok(FinOpsService.list_audit_logs(db, limit=limit))


@router.get("/applications/{application_id}/components", response_model=ApiResponse[list[dict]], summary="应用服务组件")
def list_components(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "read")),
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    return ok(FinOpsService.list_components(db, application_id))


@router.post("/applications/{application_id}/components", response_model=ApiResponse[dict], summary="创建应用服务组件")
def create_component(
    application_id: int,
    payload: ApplicationComponentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    item = FinOpsService.create_component(db, application_id=application_id, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="application_component", entity_id=item.id,
        before=None, after=_audit_component_snapshot(item),
    )
    return ok({"id": item.id, "code": item.code, "name": item.name})


@router.delete("/applications/{application_id}/components/{component_id}", response_model=ApiResponse[dict], summary="删除应用服务组件")
def delete_component(
    application_id: int,
    component_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    existing = db.get(ApplicationComponent, component_id)
    before = _audit_component_snapshot(existing) if existing and existing.application_id == application_id else None
    FinOpsService.delete_component(db, application_id=application_id, component_id=component_id, user_id=user.id)
    record_audit_change(
        request, entity="application_component", entity_id=component_id,
        before=before, after={"deleted": True},
    )
    return ok({"id": component_id, "deleted": True})


@router.get("/applications/{application_id}/resource-requirements", response_model=ApiResponse[list[dict]], summary="应用资源需求")
def list_requirements(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "read")),
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    return ok(FinOpsService.list_requirements(db, application_id))


@router.post("/applications/{application_id}/resource-requirements", response_model=ApiResponse[dict], summary="创建应用资源需求")
def create_requirement(
    application_id: int,
    payload: ResourceRequirementCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    item = FinOpsService.create_requirement(db, application_id=application_id, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="application_resource_requirement", entity_id=item.id,
        before=None, after=_audit_requirement_snapshot(item),
    )
    return ok({"id": item.id, "resource_type": item.resource_type, "quantity": item.quantity})


@router.put("/applications/{application_id}/resource-requirements/{requirement_id}", response_model=ApiResponse[dict], summary="更新应用资源需求")
def update_requirement(
    application_id: int,
    requirement_id: int,
    payload: ResourceRequirementUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    existing = db.get(ApplicationResourceRequirement, requirement_id)
    before = _audit_requirement_snapshot(existing) if existing and existing.application_id == application_id else None
    item = FinOpsService.update_requirement(
        db, application_id=application_id, requirement_id=requirement_id, payload=payload, user_id=user.id
    )
    record_audit_change(
        request, entity="application_resource_requirement", entity_id=item.id,
        before=before, after=_audit_requirement_snapshot(item),
    )
    return ok({"id": item.id, "resource_type": item.resource_type, "quantity": item.quantity, "status": item.status})


@router.delete("/applications/{application_id}/resource-requirements/{requirement_id}", response_model=ApiResponse[dict], summary="删除应用资源需求")
def delete_requirement(
    application_id: int,
    requirement_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    existing = db.get(ApplicationResourceRequirement, requirement_id)
    before = _audit_requirement_snapshot(existing) if existing and existing.application_id == application_id else None
    FinOpsService.delete_requirement(db, application_id=application_id, requirement_id=requirement_id, user_id=user.id)
    record_audit_change(
        request, entity="application_resource_requirement", entity_id=requirement_id,
        before=before, after={"deleted": True},
    )
    return ok({"id": requirement_id, "deleted": True})


@router.get("/applications/{application_id}/resource-bindings", response_model=ApiResponse[list[dict]], summary="应用资源归属")
def list_bindings(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "read")),
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    return ok(FinOpsService.list_bindings(db, application_id))


@router.post("/applications/{application_id}/resource-bindings", response_model=ApiResponse[dict], summary="绑定应用云资源")
def create_binding(
    application_id: int,
    payload: ResourceBindingCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    item = FinOpsService.create_binding(db, application_id=application_id, payload=payload, user_id=user.id)
    record_audit_change(
        request, entity="application_resource_binding", entity_id=item.id,
        before=None, after=_audit_binding_snapshot(item),
    )
    return ok({"id": item.id, "cloud_resource_id": item.cloud_resource_id, "confidence": item.confidence})


@router.put("/applications/{application_id}/resource-bindings/{binding_id}", response_model=ApiResponse[dict], summary="更新应用资源归属")
def update_binding(
    application_id: int,
    binding_id: int,
    payload: ResourceBindingUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    existing = db.get(ApplicationResourceBinding, binding_id)
    before = _audit_binding_snapshot(existing) if existing and existing.application_id == application_id else None
    item = FinOpsService.update_binding(
        db, application_id=application_id, binding_id=binding_id, payload=payload, user_id=user.id
    )
    record_audit_change(
        request, entity="application_resource_binding", entity_id=item.id,
        before=before, after=_audit_binding_snapshot(item),
    )
    return ok({"id": item.id, "cloud_resource_id": item.cloud_resource_id, "confidence": item.confidence})


@router.post("/applications/resource-bindings/auto-match", response_model=ApiResponse[dict], summary="自动发现待确认资源归属")
def auto_match_resource_bindings(
    application_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    if application_id is not None:
        FinOpsService.ensure_application_scope(application_id, application_ids)
    result = FinOpsService.auto_match_resource_bindings(
        db,
        user_id=user.id,
        application_id=application_id,
        allowed_application_ids=application_ids,
    )
    record_audit_change(
        request, entity="application_resource_binding_auto_match", entity_id=application_id,
        before=None,
        after={
            "application_id": application_id,
            "created": int(result.get("created", 0)),
            "skipped": int(result.get("skipped", 0)),
            "ambiguous": int(result.get("ambiguous", 0)),
            "invalid_patterns": int(result.get("invalid_patterns", 0)),
            "timed_out_patterns": int(result.get("timed_out_patterns", 0)),
        },
    )
    return ok(result)


@router.post("/applications/{application_id}/resource-bindings/{binding_id}/confirm", response_model=ApiResponse[dict], summary="确认自动发现的资源归属")
def confirm_binding(
    application_id: int,
    binding_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    existing = db.get(ApplicationResourceBinding, binding_id)
    before = _audit_binding_snapshot(existing) if existing and existing.application_id == application_id else None
    item = FinOpsService.confirm_binding(db, application_id=application_id, binding_id=binding_id, user_id=user.id)
    record_audit_change(
        request, entity="application_resource_binding", entity_id=item.id,
        before=before, after=_audit_binding_snapshot(item),
    )
    return ok({"id": item.id, "confidence": item.confidence})


@router.delete("/applications/{application_id}/resource-bindings/{binding_id}", response_model=ApiResponse[dict], summary="关闭应用资源绑定")
def close_binding(
    application_id: int,
    binding_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "update")),
    request: Request = None,
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    existing = db.get(ApplicationResourceBinding, binding_id)
    before = _audit_binding_snapshot(existing) if existing and existing.application_id == application_id else None
    item = FinOpsService.close_binding(db, application_id=application_id, binding_id=binding_id, user_id=user.id)
    record_audit_change(
        request, entity="application_resource_binding", entity_id=item.id,
        before=before, after=_audit_binding_snapshot(item),
    )
    return ok({"id": item.id, "valid_to": item.valid_to, "closed": True})


@router.get("/applications/{application_id}/resource-reconciliation", response_model=ApiResponse[dict], summary="应用资源对账")
def resource_reconciliation(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("app", "read")),
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    return ok(FinOpsService.reconciliation(db, application_id))


@router.get("/applications/{application_id}/cost-overview", response_model=ApiResponse[dict], summary="应用资源级成本证据")
def application_cost_overview(
    application_id: int,
    billing_cycle: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finops", "cost_read")),
):
    _, application_ids = _scope(db, user)
    FinOpsService.ensure_application_scope(application_id, application_ids)
    return ok(FinOpsService.application_cost_overview(db, application_id=application_id, billing_cycle=billing_cycle))
