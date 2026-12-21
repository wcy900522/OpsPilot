"""Automation Center API."""
from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_any_permission, require_permission
from app.core.exceptions import AppException, PermissionDeniedError
from app.services.rbac_service import RBACService
from app.database.session import get_db
from app.models.automation import AutomationExecution, AutomationJob, AutomationLog, AutomationSchedule, AutomationScript, AutomationTemplate
from app.models.user import User
from app.core.audit_change import record_audit_change
from app.schemas.automation import (
    AutomationLogOut,
    ExecuteRequest,
    ExecutionApprovalRequest,
    ExecutionOut,
    JobCreate,
    JobOut,
    JobUpdate,
    ScheduleCreate,
    ScheduleOut,
    ScheduleUpdate,
    ScriptCreate,
    ScriptOut,
    ScriptUpdate,
    TemplateCreate,
    TemplateInstantiate,
    TemplateUpdate,
    TemplateOut,
)
from app.schemas.common import ApiResponse, Page, ok
from app.services.automation_service import AutomationService


router = APIRouter(prefix="/automation", tags=["自动化中心 Automation"])


def _audit_script_snapshot(script: AutomationScript) -> dict:
    """Record executable-script identity without copying its command body."""
    content = script.content or ""
    return {
        "id": script.id,
        "name": script.name,
        "script_type": script.script_type,
        "version": script.version,
        "risk_level": script.risk_level,
        "status": script.status,
        "description_configured": bool(script.description),
        "tags_configured": bool(script.tags),
        "content_length": len(content),
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "is_deleted": script.is_deleted,
    }


def _fingerprint(value) -> str:
    """Stable audit evidence for structured execution inputs without copying them."""
    raw = json.dumps(value or {}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _audit_job_snapshot(job: AutomationJob) -> dict:
    return {
        "id": job.id, "name": job.name, "job_type": job.job_type,
        "script_id": job.script_id, "template_id": job.template_id,
        "strategy": job.strategy, "batch_size": job.batch_size,
        "timeout_seconds": job.timeout_seconds, "retry_count": job.retry_count,
        "require_approval": job.require_approval, "status": job.status,
        "target_scope_sha256": _fingerprint(job.target_scope),
        "parameters_sha256": _fingerprint(job.parameters), "is_deleted": job.is_deleted,
    }


def _audit_schedule_snapshot(schedule) -> dict:
    return {
        "id": schedule.id, "name": schedule.name, "job_id": schedule.job_id,
        "cron_expr": schedule.cron_expr, "timezone": schedule.timezone,
        "enabled": schedule.enabled,
        "next_run_at": schedule.next_run_at.isoformat() if schedule.next_run_at else None,
        "last_run_at": schedule.last_run_at.isoformat() if schedule.last_run_at else None,
        "is_deleted": schedule.is_deleted,
    }


def _audit_execution_snapshot(execution: AutomationExecution) -> dict:
    targets = execution.resolved_targets or []
    return {
        "id": execution.id, "execution_id": execution.execution_id,
        "job_id": execution.job_id, "script_id": execution.script_id,
        "triggered_by": execution.triggered_by, "trigger_type": execution.trigger_type,
        "strategy": execution.strategy, "status": execution.status,
        "approval_status": execution.approval_status, "approved_by": execution.approved_by,
        "exit_code": execution.exit_code, "target_count": len(targets),
        "target_scope_sha256": _fingerprint(execution.target_scope),
        "parameters_sha256": _fingerprint(execution.parameters),
        "resolved_targets_sha256": _fingerprint(targets),
    }


def _audit_template_snapshot(template: AutomationTemplate) -> dict:
    return {
        "id": template.id, "name": template.name, "template_type": template.template_type,
        "enabled": template.enabled, "description_configured": bool(template.description),
        "config_sha256": _fingerprint(template.config), "is_deleted": template.is_deleted,
    }


@router.get("/overview", response_model=ApiResponse[dict], summary="执行统计")
def overview(db: Session = Depends(get_db), _: User = Depends(require_permission("automation", "view"))):
    total = db.scalar(select(func.count(AutomationExecution.id)).where(AutomationExecution.is_deleted.is_(False))) or 0
    success = db.scalar(select(func.count(AutomationExecution.id)).where(AutomationExecution.is_deleted.is_(False), AutomationExecution.status == "success")) or 0
    failed = db.scalar(select(func.count(AutomationExecution.id)).where(AutomationExecution.is_deleted.is_(False), AutomationExecution.status == "failed")) or 0
    scripts = db.scalar(select(func.count(AutomationScript.id)).where(AutomationScript.is_deleted.is_(False))) or 0
    jobs = db.scalar(select(func.count(AutomationJob.id)).where(AutomationJob.is_deleted.is_(False))) or 0
    return ok({"execution_count": total, "success_count": success, "failed_count": failed, "script_count": scripts, "job_count": jobs})


@router.get("/scripts", response_model=ApiResponse[Page[ScriptOut]], summary="脚本列表")
def list_scripts(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), keyword: str | None = None, script_type: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_permission("automation_script", "view"))):
    filters = [AutomationScript.script_type == script_type] if script_type else None
    return ok(AutomationService.list_rows(db, AutomationScript, page=page, page_size=page_size, keyword=keyword, filters=filters))


@router.post("/scripts", response_model=ApiResponse[ScriptOut], summary="新增脚本")
def create_script(payload: ScriptCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_script", "edit"))):
    script = AutomationService.create_script(db, payload.model_dump(), user.id)
    record_audit_change(request, entity="automation_script", entity_id=script.id, before=None, after=_audit_script_snapshot(script))
    return ok(script)


@router.put("/scripts/{script_id}", response_model=ApiResponse[ScriptOut], summary="编辑脚本")
def update_script(script_id: int, payload: ScriptUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_script", "edit"))):
    before = _audit_script_snapshot(AutomationService.get_or_404(db, AutomationScript, script_id))
    script = AutomationService.update_row(db, AutomationScript, script_id, payload.model_dump(exclude_unset=True), user.id)
    record_audit_change(request, entity="automation_script", entity_id=script.id, before=before, after=_audit_script_snapshot(script))
    return ok(script)


@router.delete("/scripts/{script_id}", response_model=ApiResponse[dict], summary="删除脚本")
def delete_script(script_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_script", "delete"))):
    before = _audit_script_snapshot(AutomationService.get_or_404(db, AutomationScript, script_id))
    AutomationService.soft_delete(db, AutomationScript, script_id, user.id)
    record_audit_change(request, entity="automation_script", entity_id=script_id, before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.get("/jobs", response_model=ApiResponse[Page[JobOut]], summary="作业模板列表")
def list_jobs(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), keyword: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_permission("automation_job", "view"))):
    return ok(AutomationService.list_rows(db, AutomationJob, page=page, page_size=page_size, keyword=keyword))


@router.post("/jobs", response_model=ApiResponse[JobOut], summary="新增作业模板")
def create_job(payload: JobCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_job", "edit"))):
    AutomationService.resolve_authorized_targets(db, payload.target_scope, user, permission="view")
    job = AutomationService.create_job(db, payload.model_dump(), user.id)
    record_audit_change(request, entity="automation_job", entity_id=job.id, before=None, after=_audit_job_snapshot(job))
    return ok(job)


@router.put("/jobs/{job_id}", response_model=ApiResponse[JobOut], summary="编辑作业模板")
def update_job(job_id: int, payload: JobUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_job", "edit"))):
    before = _audit_job_snapshot(AutomationService.get_or_404(db, AutomationJob, job_id))
    job = AutomationService.update_job(db, job_id, payload.model_dump(exclude_unset=True), user)
    record_audit_change(request, entity="automation_job", entity_id=job.id, before=before, after=_audit_job_snapshot(job))
    return ok(job)


@router.delete("/jobs/{job_id}", response_model=ApiResponse[dict], summary="删除作业模板")
def delete_job(job_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_job", "delete"))):
    before = _audit_job_snapshot(AutomationService.get_or_404(db, AutomationJob, job_id))
    AutomationService.soft_delete(db, AutomationJob, job_id, user.id)
    record_audit_change(request, entity="automation_job", entity_id=job_id, before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.get("/schedules", response_model=ApiResponse[Page[ScheduleOut]], summary="调度计划列表")
def list_schedules(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    enabled: bool | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("automation_schedule", "view")),
):
    return ok(AutomationService.list_schedules(
        db,
        page=page,
        page_size=page_size,
        keyword=keyword,
        enabled=enabled,
    ))


@router.post("/schedules", response_model=ApiResponse[ScheduleOut], summary="创建调度计划")
def create_schedule(
    payload: ScheduleCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("automation_schedule", "edit")),
):
    result = AutomationService.create_schedule(db, payload, user.id)
    schedule = AutomationService.get_or_404(db, AutomationSchedule, result["id"])
    record_audit_change(request, entity="automation_schedule", entity_id=schedule.id, before=None, after=_audit_schedule_snapshot(schedule))
    return ok(result)


@router.put("/schedules/{schedule_id}", response_model=ApiResponse[ScheduleOut], summary="更新调度计划")
def update_schedule(
    schedule_id: int,
    payload: ScheduleUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("automation_schedule", "edit")),
):
    before = _audit_schedule_snapshot(AutomationService.get_or_404(db, AutomationSchedule, schedule_id))
    result = AutomationService.update_schedule(db, schedule_id, payload, user.id)
    schedule = AutomationService.get_or_404(db, AutomationSchedule, schedule_id)
    record_audit_change(request, entity="automation_schedule", entity_id=schedule.id, before=before, after=_audit_schedule_snapshot(schedule))
    return ok(result)


@router.delete("/schedules/{schedule_id}", response_model=ApiResponse[dict], summary="删除调度计划")
def delete_schedule(
    schedule_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("automation_schedule", "delete")),
):
    before = _audit_schedule_snapshot(AutomationService.get_or_404(db, AutomationSchedule, schedule_id))
    AutomationService.delete_schedule(db, schedule_id, user.id)
    record_audit_change(request, entity="automation_schedule", entity_id=schedule_id, before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.post("/schedules/{schedule_id}/run", response_model=ApiResponse[ExecutionOut], summary="立即执行调度计划")
def run_schedule_now(
    schedule_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("automation_execution", "execute")),
):
    return ok(AutomationService.run_schedule_now(db, schedule_id, user.id))


@router.post("/execute", response_model=ApiResponse[ExecutionOut], summary="执行脚本或作业")
def execute(payload: ExecuteRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_execution", "execute"))):
    execution = AutomationService.execute(db, payload, user.id)
    record_audit_change(request, entity="automation_execution", entity_id=execution.id, before=None, after=_audit_execution_snapshot(execution))
    return ok(execution)


@router.get("/executions", response_model=ApiResponse[Page[ExecutionOut]], summary="执行历史")
def list_executions(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), status: str | None = None, job_id: int | None = Query(None, ge=1), db: Session = Depends(get_db), user: User = Depends(require_permission("automation_execution", "view")), observed_at: AwareDatetime | None = None):
    return ok(AutomationService.list_visible_executions(
        db, user, page=page, page_size=page_size, status=status, job_id=job_id, observed_at=observed_at
    ))


@router.get("/executions/{execution_id}/logs", response_model=ApiResponse[Page[AutomationLogOut]], summary="执行日志")
def execution_logs(execution_id: int, page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), user: User = Depends(require_permission("automation_execution", "view"))):
    AutomationService.get_visible_execution(db, execution_id, user)
    return ok(AutomationService.list_rows(db, AutomationLog, page=page, page_size=page_size, filters=[AutomationLog.execution_id == execution_id]))


@router.post("/executions/{execution_id}/approve", response_model=ApiResponse[ExecutionOut], summary="审批执行")
def approve_execution(execution_id: int, payload: ExecutionApprovalRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_approval", "manage"))):
    before = _audit_execution_snapshot(AutomationService.get_or_404(db, AutomationExecution, execution_id))
    execution = AutomationService.approve(db, execution_id, payload.approved, user.id, payload.comment)
    record_audit_change(request, entity="automation_execution", entity_id=execution.id, before=before, after=_audit_execution_snapshot(execution))
    return ok(execution)


@router.get("/templates", response_model=ApiResponse[Page[TemplateOut]], summary="巡检/修复模板列表")
def list_templates(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), template_type: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_permission("automation_template", "view"))):
    filters = [AutomationTemplate.template_type == template_type] if template_type else None
    return ok(AutomationService.list_rows(db, AutomationTemplate, page=page, page_size=page_size, filters=filters))


@router.get("/targets", response_model=ApiResponse[Page[dict]], summary="可选主机")
def list_targets(keyword: str | None = Query(None, max_length=253), selected_ids: str | None = Query(None, max_length=4000), page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(require_any_permission(("automation_job", "edit"), ("automation_execution", "execute")))):
    from app.services.operations_service import OperationsService
    allowed = RBACService.accessible_resource_ids(db, user, "view")
    if selected_ids:
        try:
            selected = {int(value) for value in selected_ids.split(",")}
            if len(selected) > 200 or any(value <= 0 for value in selected):
                raise ValueError
        except ValueError:
            raise AppException("资源选择参数无效", status_code=400)
        allowed = selected if allowed is None else selected.intersection(allowed)
    result = OperationsService(db, None).list_resources(resource_ids=allowed, keyword=keyword, resource_type="ECS", page=page, page_size=page_size)
    items = [{"id": row.id, "name": row.instance_name or row.instance_id, "instance_id": row.instance_id, "cloud_type": row.cloud_type, "region": row.region, "status": row.status} for row in result.items]
    return ok(Page.create(items=items, total=result.total, page=page, page_size=page_size))


@router.get("/templates/{template_id}", response_model=ApiResponse[TemplateOut])
def get_template(template_id: int, db: Session = Depends(get_db), _: User = Depends(require_permission("automation_template", "view"))):
    return ok(AutomationService.get_or_404(db, AutomationTemplate, template_id))


@router.post("/templates/{template_id}/instantiate", response_model=ApiResponse[JobOut], summary="从模板生成草稿作业")
def instantiate_template(template_id: int, payload: TemplateInstantiate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_job", "edit"))):
    if not RBACService.check_permission(db, user.id, "automation_template", "view"):
        raise PermissionDeniedError("权限不足")
    job = AutomationService.instantiate_template(db, template_id, payload.model_dump(exclude_unset=True), user)
    record_audit_change(request, entity="automation_job", entity_id=job.id, before=None, after=_audit_job_snapshot(job))
    return ok(job)


@router.post("/templates", response_model=ApiResponse[TemplateOut], summary="新增巡检/修复模板")
def create_template(payload: TemplateCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_template", "edit"))):
    row = AutomationTemplate(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(row)
    db.flush()
    after = _audit_template_snapshot(row)
    db.commit()
    record_audit_change(request, entity="automation_template", entity_id=after["id"], before=None, after=after)
    db.refresh(row)
    return ok(row)


@router.put("/templates/{template_id}", response_model=ApiResponse[TemplateOut], summary="更新场景模板")
def update_template(template_id: int, payload: TemplateUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_template", "edit"))):
    before = _audit_template_snapshot(AutomationService.get_or_404(db, AutomationTemplate, template_id))
    row = AutomationService.update_row(db, AutomationTemplate, template_id, payload.model_dump(exclude_unset=True, exclude_none=True), user.id)
    record_audit_change(request, entity="automation_template", entity_id=row.id, before=before, after=_audit_template_snapshot(row))
    return ok(row)


@router.delete("/templates/{template_id}", response_model=ApiResponse[dict], summary="删除场景模板")
def delete_template(template_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_template", "delete"))):
    before = _audit_template_snapshot(AutomationService.get_or_404(db, AutomationTemplate, template_id))
    AutomationService.soft_delete(db, AutomationTemplate, template_id, user.id)
    record_audit_change(request, entity="automation_template", entity_id=template_id, before=before, after={"deleted": True})
    return ok({"deleted": True})
