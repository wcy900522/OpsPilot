"""Automation Center API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.automation import AutomationExecution, AutomationJob, AutomationLog, AutomationScript, AutomationTemplate
from app.models.user import User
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
    TemplateOut,
)
from app.schemas.common import ApiResponse, Page, ok
from app.services.automation_service import AutomationService


router = APIRouter(prefix="/automation", tags=["自动化中心 Automation"])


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
def create_script(payload: ScriptCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_script", "edit"))):
    return ok(AutomationService.create_script(db, payload.model_dump(), user.id))


@router.put("/scripts/{script_id}", response_model=ApiResponse[ScriptOut], summary="编辑脚本")
def update_script(script_id: int, payload: ScriptUpdate, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_script", "edit"))):
    return ok(AutomationService.update_row(db, AutomationScript, script_id, payload.model_dump(exclude_unset=True), user.id))


@router.delete("/scripts/{script_id}", response_model=ApiResponse[dict], summary="删除脚本")
def delete_script(script_id: int, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_script", "delete"))):
    AutomationService.soft_delete(db, AutomationScript, script_id, user.id)
    return ok({"deleted": True})


@router.get("/jobs", response_model=ApiResponse[Page[JobOut]], summary="作业模板列表")
def list_jobs(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), keyword: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_permission("automation_job", "view"))):
    return ok(AutomationService.list_rows(db, AutomationJob, page=page, page_size=page_size, keyword=keyword))


@router.post("/jobs", response_model=ApiResponse[JobOut], summary="新增作业模板")
def create_job(payload: JobCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_job", "edit"))):
    return ok(AutomationService.create_job(db, payload.model_dump(), user.id))


@router.put("/jobs/{job_id}", response_model=ApiResponse[JobOut], summary="编辑作业模板")
def update_job(job_id: int, payload: JobUpdate, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_job", "edit"))):
    return ok(AutomationService.update_row(db, AutomationJob, job_id, payload.model_dump(exclude_unset=True), user.id))


@router.delete("/jobs/{job_id}", response_model=ApiResponse[dict], summary="删除作业模板")
def delete_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_job", "delete"))):
    AutomationService.soft_delete(db, AutomationJob, job_id, user.id)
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
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("automation_schedule", "edit")),
):
    return ok(AutomationService.create_schedule(db, payload, user.id))


@router.put("/schedules/{schedule_id}", response_model=ApiResponse[ScheduleOut], summary="更新调度计划")
def update_schedule(
    schedule_id: int,
    payload: ScheduleUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("automation_schedule", "edit")),
):
    return ok(AutomationService.update_schedule(db, schedule_id, payload, user.id))


@router.delete("/schedules/{schedule_id}", response_model=ApiResponse[dict], summary="删除调度计划")
def delete_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("automation_schedule", "delete")),
):
    AutomationService.delete_schedule(db, schedule_id, user.id)
    return ok({"deleted": True})


@router.post("/schedules/{schedule_id}/run", response_model=ApiResponse[ExecutionOut], summary="立即执行调度计划")
def run_schedule_now(
    schedule_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("automation_execution", "execute")),
):
    return ok(AutomationService.run_schedule_now(db, schedule_id, user.id))


@router.post("/execute", response_model=ApiResponse[ExecutionOut], summary="执行脚本或作业")
def execute(payload: ExecuteRequest, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_execution", "execute"))):
    return ok(AutomationService.execute(db, payload, user.id))


@router.get("/executions", response_model=ApiResponse[Page[ExecutionOut]], summary="执行历史")
def list_executions(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), status: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_permission("automation_execution", "view"))):
    filters = [AutomationExecution.status == status] if status else None
    return ok(AutomationService.list_rows(db, AutomationExecution, page=page, page_size=page_size, filters=filters))


@router.get("/executions/{execution_id}/logs", response_model=ApiResponse[Page[AutomationLogOut]], summary="执行日志")
def execution_logs(execution_id: int, page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), _: User = Depends(require_permission("automation_execution", "view"))):
    AutomationService.get_or_404(db, AutomationExecution, execution_id)
    return ok(AutomationService.list_rows(db, AutomationLog, page=page, page_size=page_size, filters=[AutomationLog.execution_id == execution_id]))


@router.post("/executions/{execution_id}/approve", response_model=ApiResponse[ExecutionOut], summary="审批执行")
def approve_execution(execution_id: int, payload: ExecutionApprovalRequest, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_approval", "manage"))):
    return ok(AutomationService.approve(db, execution_id, payload.approved, user.id, payload.comment))


@router.get("/templates", response_model=ApiResponse[Page[TemplateOut]], summary="巡检/修复模板列表")
def list_templates(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), db: Session = Depends(get_db), _: User = Depends(require_permission("automation_template", "view"))):
    return ok(AutomationService.list_rows(db, AutomationTemplate, page=page, page_size=page_size))


@router.post("/templates", response_model=ApiResponse[TemplateOut], summary="新增巡检/修复模板")
def create_template(payload: TemplateCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("automation_template", "edit"))):
    row = AutomationTemplate(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(row)
