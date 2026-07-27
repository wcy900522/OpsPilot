"""Automation Center service layer."""
from __future__ import annotations

import uuid
import base64
import logging
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.automation import AutomationExecution, AutomationJob, AutomationLog, AutomationSchedule, AutomationScript, AutomationTemplate
from app.models.cloud_resource import CloudResource
from app.models.operations import OpsCommandLog, OpsHostCredential
from app.models.user import User
from app.schemas.common import Page
from app.schemas.automation import ExecuteRequest, ScheduleCreate, ScheduleOut, ScheduleUpdate, TargetScope
from app.services.credential_encryption import CredentialEncryptionService
from app.services.server_resource_filter import server_resource_condition
from app.services.ssh_connection import SSHConnectionManager

logger = logging.getLogger("opspilot.automation")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _page(db: Session, stmt: Select, count_stmt: Select, page: int, page_size: int):
    total = int(db.scalar(count_stmt) or 0)
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return Page.create(items=items, total=total, page=page, page_size=page_size)


class AutomationService:
    @staticmethod
    def list_rows(db: Session, model, *, page: int = 1, page_size: int = 20, keyword: str | None = None, filters: list[Any] | None = None):
        conditions = [model.is_deleted.is_(False)]
        if filters:
            conditions.extend(filters)
        if keyword and hasattr(model, "name"):
            conditions.append(model.name.ilike(f"%{keyword}%"))
        stmt = select(model).where(*conditions).order_by(model.created_at.desc())
        count_stmt = select(func.count(model.id)).where(*conditions)
        return _page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def get_or_404(db: Session, model, row_id: int):
        row = db.get(model, row_id)
        if not row or row.is_deleted:
            raise AppException("数据不存在", status_code=404)
        return row

    @staticmethod
    def soft_delete(db: Session, model, row_id: int, user_id: int) -> None:
        row = AutomationService.get_or_404(db, model, row_id)
        row.is_deleted = True
        row.updated_by = user_id
        db.commit()

    @staticmethod
    def resolve_targets(db: Session, scope: TargetScope | dict[str, Any]) -> list[CloudResource]:
        data = scope.model_dump(exclude_none=True) if isinstance(scope, TargetScope) else {k: v for k, v in (scope or {}).items() if v is not None}
        conditions = [server_resource_condition()]
        if data.get("resource_ids"):
            conditions.append(CloudResource.id.in_(data["resource_ids"]))
        if data.get("tags"):
            for key, value in data["tags"].items():
                conditions.append(CloudResource.tags[key].astext == str(value))
        conditions.append(CloudResource.inventory_state == "active")
        rows = db.execute(select(CloudResource).where(*conditions).order_by(CloudResource.id.asc()).limit(10000)).scalars().all()
        if data.get("resource_ids"):
            found = {row.id for row in rows}
            missing = sorted(set(data["resource_ids"]) - found)
            if missing:
                raise AppException(f"执行目标不存在或不是服务器资源: {missing[:20]}", status_code=400)
        return rows

    @staticmethod
    def create_script(db: Session, data: dict[str, Any], user_id: int) -> AutomationScript:
        row = AutomationScript(**data, created_by=user_id, updated_by=user_id)
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def update_row(db: Session, model, row_id: int, data: dict[str, Any], user_id: int):
        row = AutomationService.get_or_404(db, model, row_id)
        for key, value in data.items():
            setattr(row, key, value.model_dump(exclude_none=True) if hasattr(value, "model_dump") else value)
        row.updated_by = user_id
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def create_job(db: Session, data: dict[str, Any], user_id: int) -> AutomationJob:
        if data.get("script_id"):
            AutomationService.get_or_404(db, AutomationScript, data["script_id"])
        target_scope = data["target_scope"].model_dump(exclude_none=True) if hasattr(data["target_scope"], "model_dump") else data["target_scope"]
        AutomationService.resolve_targets(db, target_scope)
        data["target_scope"] = target_scope
        row = AutomationJob(**data, created_by=user_id, updated_by=user_id)
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def _active_job(db: Session, job_id: int) -> AutomationJob:
        job = AutomationService.get_or_404(db, AutomationJob, job_id)
        if job.status != "active":
            raise AppException("调度计划只能关联状态为 active 的作业", status_code=400)
        if not job.script_id:
            raise AppException("关联作业尚未配置可执行脚本", status_code=400)
        return job

    @staticmethod
    def next_cron_time(cron_expr: str, timezone_name: str, *, after: datetime | None = None) -> datetime:
        try:
            tz = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise AppException(f"无效时区: {timezone_name}", status_code=400) from exc
        try:
            trigger = CronTrigger.from_crontab(cron_expr.strip(), timezone=tz)
        except ValueError as exc:
            raise AppException(f"无效 Cron 表达式: {exc}", status_code=400) from exc
        reference = after or utcnow()
        if reference.tzinfo is None:
            reference = reference.replace(tzinfo=timezone.utc)
        next_time = trigger.get_next_fire_time(None, reference)
        if next_time is None:
            raise AppException("Cron 表达式没有可计算的下一次执行时间", status_code=400)
        return next_time.astimezone(timezone.utc)

    @staticmethod
    def _schedule_dict(row: AutomationSchedule, job_name: str | None = None) -> dict[str, Any]:
        data = ScheduleOut.model_validate(row).model_dump()
        data["job_name"] = job_name
        return data

    @staticmethod
    def list_schedules(
        db: Session,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        enabled: bool | None = None,
    ) -> Page:
        conditions = [AutomationSchedule.is_deleted.is_(False)]
        if keyword:
            conditions.append(AutomationSchedule.name.ilike(f"%{keyword}%"))
        if enabled is not None:
            conditions.append(AutomationSchedule.enabled.is_(enabled))
        total = int(db.scalar(select(func.count(AutomationSchedule.id)).where(*conditions)) or 0)
        rows = db.execute(
            select(AutomationSchedule, AutomationJob.name)
            .join(AutomationJob, AutomationJob.id == AutomationSchedule.job_id)
            .where(*conditions)
            .order_by(AutomationSchedule.next_run_at.asc().nullslast(), AutomationSchedule.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return Page.create(
            items=[AutomationService._schedule_dict(schedule, job_name) for schedule, job_name in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    @staticmethod
    def create_schedule(db: Session, payload: ScheduleCreate, user_id: int) -> dict[str, Any]:
        job = AutomationService._active_job(db, payload.job_id)
        next_run_at = AutomationService.next_cron_time(payload.cron_expr, payload.timezone) if payload.enabled else None
        row = AutomationSchedule(
            **payload.model_dump(),
            next_run_at=next_run_at,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return AutomationService._schedule_dict(row, job.name)

    @staticmethod
    def update_schedule(db: Session, schedule_id: int, payload: ScheduleUpdate, user_id: int) -> dict[str, Any]:
        row = AutomationService.get_or_404(db, AutomationSchedule, schedule_id)
        data = payload.model_dump(exclude_unset=True)
        job = AutomationService._active_job(db, data.get("job_id", row.job_id))
        previous_timing = (row.cron_expr, row.timezone, row.enabled)
        for key, value in data.items():
            setattr(row, key, value)
        row.updated_by = user_id
        current_timing = (row.cron_expr, row.timezone, row.enabled)
        if not row.enabled:
            row.next_run_at = None
        elif previous_timing != current_timing or row.next_run_at is None:
            row.next_run_at = AutomationService.next_cron_time(row.cron_expr, row.timezone)
        db.commit()
        db.refresh(row)
        return AutomationService._schedule_dict(row, job.name)

    @staticmethod
    def delete_schedule(db: Session, schedule_id: int, user_id: int) -> None:
        row = AutomationService.get_or_404(db, AutomationSchedule, schedule_id)
        row.enabled = False
        row.next_run_at = None
        row.is_deleted = True
        row.updated_by = user_id
        db.commit()

    @staticmethod
    def run_schedule_now(db: Session, schedule_id: int, user_id: int) -> AutomationExecution:
        row = AutomationService.get_or_404(db, AutomationSchedule, schedule_id)
        AutomationService._active_job(db, row.job_id)
        execution = AutomationService.execute(
            db,
            ExecuteRequest(job_id=row.job_id),
            user_id,
            trigger_type="schedule_manual",
        )
        row = AutomationService.get_or_404(db, AutomationSchedule, schedule_id)
        row.last_run_at = utcnow()
        row.updated_by = user_id
        db.commit()
        return execution

    @staticmethod
    def process_due_schedules(db: Session, *, limit: int = 20) -> dict[str, int]:
        now = utcnow()
        schedules = db.scalars(
            select(AutomationSchedule)
            .where(
                AutomationSchedule.is_deleted.is_(False),
                AutomationSchedule.enabled.is_(True),
                AutomationSchedule.next_run_at.isnot(None),
                AutomationSchedule.next_run_at <= now,
            )
            .order_by(AutomationSchedule.next_run_at.asc(), AutomationSchedule.id.asc())
            .with_for_update(skip_locked=True)
            .limit(limit)
        ).all()
        summary = {"due": len(schedules), "executed": 0, "failed": 0}
        for schedule in schedules:
            scheduled_at = schedule.next_run_at
            if scheduled_at is not None and scheduled_at.tzinfo is None:
                scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
            try:
                schedule.next_run_at = AutomationService.next_cron_time(
                    schedule.cron_expr,
                    schedule.timezone,
                    after=max(now, scheduled_at or now) + timedelta(microseconds=1),
                )
                schedule.last_run_at = now
                db.commit()
                user_id = schedule.created_by or db.scalar(
                    select(User.id).where(User.role == "admin", User.is_active.is_(True)).order_by(User.id)
                )
                if user_id is None:
                    raise AppException("没有可用于调度执行的有效用户", status_code=500)
                AutomationService.execute(
                    db,
                    ExecuteRequest(job_id=schedule.job_id),
                    user_id,
                    trigger_type="schedule",
                )
                summary["executed"] += 1
            except Exception:
                db.rollback()
                summary["failed"] += 1
                logger.exception("automation schedule dispatch failed schedule_id=%s", schedule.id)
        return summary

    @staticmethod
    def execute(
        db: Session,
        request: ExecuteRequest,
        user_id: int,
        *,
        trigger_type: str = "manual",
    ) -> AutomationExecution:
        job = None
        script_id = request.script_id
        target_scope = request.target_scope
        parameters = request.parameters
        strategy = request.strategy
        timeout_seconds = request.timeout_seconds
        require_approval = False
        if request.job_id:
            job = AutomationService.get_or_404(db, AutomationJob, request.job_id)
            script_id = script_id or job.script_id
            target_scope = target_scope or TargetScope(**(job.target_scope or {}))
            parameters = parameters or job.parameters
            strategy = request.strategy or job.strategy
            timeout_seconds = request.timeout_seconds or job.timeout_seconds
            require_approval = job.require_approval
        if not script_id:
            raise AppException("必须指定脚本或作业", status_code=400)
        script = AutomationService.get_or_404(db, AutomationScript, script_id)
        if not target_scope:
            raise AppException("必须指定执行目标", status_code=400)
        targets = AutomationService.resolve_targets(db, target_scope)
        if not targets:
            raise AppException("没有匹配到可执行服务器资源", status_code=400)
        now = utcnow()
        status = "pending_approval" if require_approval or script.risk_level in {"high", "critical"} else "running"
        approval_status = "pending" if status == "pending_approval" else "not_required"
        error_message = None
        execution = AutomationExecution(
            execution_id=f"auto-{uuid.uuid4().hex[:20]}",
            job_id=job.id if job else None,
            script_id=script.id,
            triggered_by=user_id,
            trigger_type=trigger_type,
            target_scope=target_scope.model_dump(exclude_none=True) if hasattr(target_scope, "model_dump") else target_scope,
            resolved_targets=[{"id": row.id, "name": row.instance_name or row.instance_id, "private_ip": row.private_ip, "public_ip": row.public_ip} for row in targets],
            parameters=parameters,
            strategy=strategy,
            status=status,
            started_at=now if status == "running" else None,
            ended_at=None,
            duration_ms=None,
            exit_code=None,
            error_message=error_message,
            approval_status=approval_status,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(execution)
        db.flush()

        if status == "running":
            AutomationService._execute_shell_over_ssh(db, execution, script, targets, timeout_seconds, user_id)
        else:
            db.add(
                AutomationLog(
                    execution_id=execution.id,
                    stream="system",
                    content="执行进入审批等待状态",
                    status="warning",
                    created_by=user_id,
                    updated_by=user_id,
                )
            )

        db.commit()
        db.refresh(execution)
        return execution

    @staticmethod
    def _host_candidates(resource: CloudResource) -> list[str]:
        def split(value: str | None) -> list[str]:
            if not value:
                return []
            normalized = value.replace("，", ",").replace(";", ",").replace("；", ",").replace("\n", ",").replace("\t", ",").replace(" ", ",")
            return [item.strip() for item in normalized.split(",") if item.strip()]

        result: list[str] = []
        for host in split(resource.private_ip) + split(resource.public_ip):
            if host not in result:
                result.append(host)
        return result

    @staticmethod
    def _credential_for_target(db: Session, resource_id: int) -> OpsHostCredential | None:
        return db.scalar(
            select(OpsHostCredential)
            .where(
                OpsHostCredential.resource_id == resource_id,
                OpsHostCredential.protocol == "ssh",
                OpsHostCredential.status == "active",
            )
            .order_by(OpsHostCredential.last_used_at.desc().nullslast(), OpsHostCredential.id.asc())
            .limit(1)
        )

    @staticmethod
    def _shell_command(content: str) -> str:
        encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
        return f"printf '%s' '{encoded}' | base64 -d | bash"

    @staticmethod
    def _execute_shell_over_ssh(
        db: Session,
        execution: AutomationExecution,
        script: AutomationScript,
        targets: list[CloudResource],
        timeout_seconds: int,
        user_id: int,
    ) -> None:
        if script.script_type not in {"shell", "bash"}:
            message = f"当前真实执行器仅支持 shell/bash，脚本类型 {script.script_type} 尚未接入执行后端"
            execution.status = "failed"
            execution.exit_code = 127
            execution.error_message = message
            execution.ended_at = utcnow()
            execution.duration_ms = int((execution.ended_at - execution.started_at).total_seconds() * 1000) if execution.started_at else 0
            db.add(AutomationLog(execution_id=execution.id, stream="system", content=message, exit_code=127, status="error", created_by=user_id, updated_by=user_id))
            return

        encryption = CredentialEncryptionService()
        command = AutomationService._shell_command(script.content)
        worst_exit_code = 0
        failed_messages: list[str] = []

        for target in targets:
            hosts = AutomationService._host_candidates(target)
            if AutomationService._is_local_target(hosts):
                stdout, stderr, exit_code = AutomationService._execute_local_shell(script.content, timeout_seconds)
                if stdout:
                    db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="stdout", content=stdout, exit_code=exit_code, status="success" if exit_code == 0 else "error", created_by=user_id, updated_by=user_id))
                if stderr:
                    db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="stderr", content=stderr, exit_code=exit_code, status="error" if exit_code else "warning", created_by=user_id, updated_by=user_id))
                db.add(
                    OpsCommandLog(
                        user_id=user_id,
                        resource_id=target.id,
                        command=f"automation:{script.name}",
                        result=stdout[-8000:] if stdout else stderr[-8000:] if stderr else "",
                        exit_code=exit_code,
                        risk_level=script.risk_level if script.risk_level in {"normal", "warning", "danger"} else "normal",
                    )
                )
                if exit_code:
                    failed_messages.append(f"资源 {target.id} 本地执行失败 exit_code={exit_code}")
                    worst_exit_code = max(worst_exit_code, int(exit_code))
                continue

            credential = AutomationService._credential_for_target(db, target.id)
            if credential is None:
                msg = f"资源 {target.id} 未配置可用 SSH 凭据"
                failed_messages.append(msg)
                worst_exit_code = max(worst_exit_code, 127)
                db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="system", content=msg, exit_code=127, status="error", created_by=user_id, updated_by=user_id))
                continue

            if not hosts:
                msg = f"资源 {target.id} 未配置 IP 地址"
                failed_messages.append(msg)
                worst_exit_code = max(worst_exit_code, 127)
                db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="system", content=msg, exit_code=127, status="error", created_by=user_id, updated_by=user_id))
                continue

            try:
                if credential.auth_type == "password":
                    password = encryption.decrypt(credential.password_encrypted)
                    private_key = None
                else:
                    password = None
                    private_key = encryption.decrypt(credential.private_key_encrypted)
                manager = SSHConnectionManager(
                    host=hosts[0],
                    host_candidates=hosts,
                    port=credential.ssh_port or credential.port or 22,
                    username=credential.username,
                    password=password,
                    private_key=private_key,
                    timeout=min(max(timeout_seconds, 5), 60),
                )
                stdout, stderr, exit_code = manager.execute_command(command)
                manager.disconnect()
                credential.last_used_at = utcnow()

                if stdout:
                    db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="stdout", content=stdout, exit_code=exit_code, status="success" if exit_code == 0 else "error", created_by=user_id, updated_by=user_id))
                if stderr:
                    db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="stderr", content=stderr, exit_code=exit_code, status="error" if exit_code else "warning", created_by=user_id, updated_by=user_id))
                if not stdout and not stderr:
                    db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="stdout", content="", exit_code=exit_code, status="success" if exit_code == 0 else "error", created_by=user_id, updated_by=user_id))
                db.add(
                    OpsCommandLog(
                        user_id=user_id,
                        resource_id=target.id,
                        command=f"automation:{script.name}",
                        result=stdout[-8000:] if stdout else stderr[-8000:] if stderr else "",
                        exit_code=exit_code,
                        risk_level=script.risk_level if script.risk_level in {"normal", "warning", "danger"} else "normal",
                    )
                )
                if exit_code:
                    failed_messages.append(f"资源 {target.id} 执行失败 exit_code={exit_code}")
                    worst_exit_code = max(worst_exit_code, int(exit_code))
            except Exception as exc:  # noqa: BLE001
                msg = f"资源 {target.id} 执行异常: {exc}"
                failed_messages.append(msg)
                worst_exit_code = max(worst_exit_code, 1)
                db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="system", content=msg, exit_code=1, status="error", created_by=user_id, updated_by=user_id))

        ended = utcnow()
        execution.ended_at = ended
        execution.duration_ms = int((ended - execution.started_at).total_seconds() * 1000) if execution.started_at else 0
        execution.exit_code = worst_exit_code
        execution.status = "success" if worst_exit_code == 0 else "failed"
        execution.error_message = "; ".join(failed_messages) if failed_messages else None

    @staticmethod
    def _is_local_target(hosts: list[str]) -> bool:
        return any(host in {"127.0.0.1", "localhost", "::1"} for host in hosts)

    @staticmethod
    def _execute_local_shell(content: str, timeout_seconds: int) -> tuple[str, str, int]:
        try:
            completed = subprocess.run(
                ["bash"],
                input=content,
                text=True,
                capture_output=True,
                timeout=min(max(timeout_seconds, 5), 300),
                check=False,
            )
            return completed.stdout, completed.stderr, int(completed.returncode)
        except subprocess.TimeoutExpired as exc:
            return exc.stdout or "", f"执行超时: {exc}", 124

    @staticmethod
    def approve(db: Session, execution_id: int, approved: bool, user_id: int, comment: str | None = None) -> AutomationExecution:
        row = AutomationService.get_or_404(db, AutomationExecution, execution_id)
        if row.approval_status != "pending":
            raise AppException("当前执行不在待审批状态", status_code=400)
        row.approval_status = "approved" if approved else "rejected"
        row.approved_by = user_id
        row.approved_at = utcnow()
        row.status = "failed" if approved else "rejected"
        row.started_at = row.started_at or utcnow()
        row.ended_at = utcnow()
        row.duration_ms = 0
        row.exit_code = 127 if approved else None
        row.error_message = "审批通过，但自动化执行器尚未配置可用的远程执行后端；未伪造执行结果" if approved else comment
        row.updated_by = user_id
        db.add(AutomationLog(execution_id=row.id, stream="system", content=row.error_message or "审批已拒绝", exit_code=row.exit_code, status="error" if approved else "warning", created_by=user_id, updated_by=user_id))
        db.commit()
        db.refresh(row)
        return row
