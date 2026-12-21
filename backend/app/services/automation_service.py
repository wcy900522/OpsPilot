"""Automation Center service layer."""
from __future__ import annotations

import uuid
import base64
import logging
import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any
from ipaddress import ip_address
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, PermissionDeniedError, ValidationError
from app.services.observation_window import preceding_day
from app.models.automation import AutomationExecution, AutomationJob, AutomationLog, AutomationSchedule, AutomationScript, AutomationTemplate
from app.models.cloud_resource import CloudResource
from app.models.enums import UserRole
from app.models.operations import OpsCommandLog, OpsHostCredential
from app.models.user import User
from app.schemas.common import Page
from app.schemas.automation import ExecuteRequest, JobCreate, ScheduleCreate, ScheduleOut, ScheduleUpdate, TargetScope
from app.services.credential_encryption import CredentialEncryptionService
from app.services.rbac_service import RBACService
from app.services import script_risk
from app.services.server_resource_filter import server_resource_condition
from app.services.ssh_connection import SSHConnectionManager

logger = logging.getLogger("opspilot.automation")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _escape_like(value: str) -> str:
    """Escape LIKE/ILIKE wildcards so a keyword matches its literal characters."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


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
            conditions.append(model.name.ilike(f"%{_escape_like(keyword)}%", escape="\\"))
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
    def list_visible_executions(
        db: Session,
        viewer: User,
        *,
        page: int = 1,
        page_size: int = 20,
        status: str | None = None,
        job_id: int | None = None,
        observed_at: datetime | None = None,
    ) -> Page:
        """Return execution history visible to ``viewer``.

        Automation output can contain host names, paths, command output and
        operational errors. The coarse view permission only authorizes use of
        the feature; it must not turn every execution into a tenant-wide log
        feed. Administrators keep the incident-response view, while other
        users can read executions they initiated themselves.
        """
        conditions = [AutomationExecution.is_deleted.is_(False)]
        if observed_at is not None:
            conditions.append(AutomationExecution.created_at.between(*preceding_day(observed_at)))
        if viewer.role != UserRole.ADMIN.value:
            conditions.append(AutomationExecution.triggered_by == viewer.id)
        if status:
            conditions.append(AutomationExecution.status == status)
        if job_id is not None:
            conditions.append(AutomationExecution.job_id == job_id)
        stmt = select(AutomationExecution).where(*conditions).order_by(
            AutomationExecution.created_at.desc(), AutomationExecution.id.desc()
        )
        count_stmt = select(func.count(AutomationExecution.id)).where(*conditions)
        return _page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def get_visible_execution(
        db: Session,
        execution_id: int,
        viewer: User,
    ) -> AutomationExecution:
        """Fetch one execution without exposing another user's existence."""
        conditions = [
            AutomationExecution.id == execution_id,
            AutomationExecution.is_deleted.is_(False),
        ]
        if viewer.role != UserRole.ADMIN.value:
            conditions.append(AutomationExecution.triggered_by == viewer.id)
        row = db.scalar(select(AutomationExecution).where(*conditions))
        if row is None:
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
        """Resolve a target scope to server resources. **No authorization.**

        Use :meth:`resolve_authorized_targets` on any path that leads to command
        execution; this variant exists only for validating a scope when saving a
        job template.
        """
        data = scope.model_dump(exclude_none=True) if isinstance(scope, TargetScope) else {k: v for k, v in (scope or {}).items() if v is not None}

        # An empty scope must never mean "every managed host". Without this, a
        # `TargetScope()` with nothing set resolves to the whole fleet — and the
        # caller's `if not target_scope` check does not catch it, because an
        # empty model instance is still truthy.
        unsupported = [key for key in ("application_id", "environment_id", "cluster_id") if data.get(key)]
        if unsupported:
            # These selectors exist on the schema but were never implemented
            # below. Silently ignoring them is the dangerous failure mode: the
            # caller believes they scoped to one application and actually
            # selected everything.
            raise AppException(
                f"暂不支持的执行目标选择器: {', '.join(unsupported)}；请改用 resource_ids 或 tags",
                status_code=400,
            )
        if not data.get("resource_ids") and not data.get("tags"):
            raise AppException("必须通过 resource_ids 或 tags 指定执行目标，不允许空范围", status_code=400)

        conditions = [server_resource_condition()]
        if data.get("resource_ids"):
            conditions.append(CloudResource.id.in_(data["resource_ids"]))
        if data.get("tags"):
            for key, value in data["tags"].items():
                conditions.append(CloudResource.tags[key].astext == str(value))
        conditions.append(CloudResource.inventory_state == "active")
        rows = db.execute(select(CloudResource).where(*conditions).order_by(CloudResource.id.asc()).limit(10001)).scalars().all()
        if len(rows) > 10000:
            raise AppException("目标超过 10000 台，请缩小执行范围", status_code=400)
        if data.get("resource_ids"):
            found = {row.id for row in rows}
            missing = sorted(set(data["resource_ids"]) - found)
            if missing:
                raise AppException(f"执行目标不存在或不是服务器资源: {missing[:20]}", status_code=400)
        return rows

    @staticmethod
    def resolve_authorized_targets(
        db: Session,
        scope: TargetScope | dict[str, Any],
        actor: User,
        *,
        permission: str = "execute",
    ) -> list[CloudResource]:
        """Resolve a target scope down to the hosts ``actor`` is authorized on.

        Object-level authorization for automation. Holding the coarse
        ``automation_execution:execute`` permission says the user may *use* the
        automation feature; it must not decide *which hosts* they may run
        commands on. Every resolved target is checked against
        :class:`~app.models.operations.OpsResourceGrant`, the same grant table
        the terminal and file-manager already use.

        An explicitly enumerated target the actor cannot touch is an error — the
        caller named that host, so silently dropping it would change the request.
        Tag selectors follow the same all-or-nothing rule.
        """
        data = scope.model_dump(exclude_none=True) if isinstance(scope, TargetScope) else {k: v for k, v in (scope or {}).items() if v is not None}
        targets = AutomationService.resolve_targets(db, data)
        if not targets:
            return targets

        allowed = RBACService.filter_accessible_resources(
            db, actor, [row.id for row in targets], permission
        )
        denied = [row.id for row in targets if row.id not in allowed]
        if not denied:
            return targets

        raise PermissionDeniedError("执行范围包含未授权资源，整单已拒绝")

    @staticmethod
    def _approval_fingerprint(execution, script, targets, timeout_seconds: int) -> str:
        plan = {
            "script": {key: getattr(script, key) for key in ("id", "name", "content", "version", "script_type", "risk_level", "status")},
            "scope": execution.target_scope,
            "targets": [{"id": target.id, "private_ip": target.private_ip, "public_ip": target.public_ip} for target in targets],
            "parameters": execution.parameters,
            "strategy": execution.strategy,
            "timeout_seconds": timeout_seconds,
        }
        encoded = json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    @staticmethod
    def _record_approval_snapshot(db, execution, script, targets, timeout_seconds: int) -> None:
        # Use the existing append-only execution log, not a new schema column.
        db.add(AutomationLog(
            execution_id=execution.id,
            stream="approval_guard",
            content=json.dumps({
                "fingerprint": AutomationService._approval_fingerprint(execution, script, targets, timeout_seconds),
                "timeout_seconds": timeout_seconds,
            }),
            status="info", created_by=execution.triggered_by, updated_by=execution.triggered_by,
        ))

    @staticmethod
    def create_script(db: Session, data: dict[str, Any], user_id: int) -> AutomationScript:
        data = dict(data)
        data["risk_level"] = script_risk.combine(
            data.get("risk_level"), script_risk.evaluate(data.get("content"))[0]
        )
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
        if model is AutomationScript:
            # Re-assess after any edit: the stored level must never be lower
            # than what the current content warrants, whatever the editor sent.
            row.risk_level = script_risk.combine(
                row.risk_level, script_risk.evaluate(row.content)[0]
            )
        row.updated_by = user_id
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def instantiate_template(db: Session, template_id: int, overrides: dict, actor: User) -> AutomationJob:
        template = AutomationService.get_or_404(db, AutomationTemplate, template_id)
        if not template.enabled:
            raise AppException("模板已停用", status_code=400)
        config = template.config or {}
        blueprint = config.get("job", config)
        if not isinstance(blueprint, dict) or set(blueprint) - set(JobCreate.model_fields):
            raise AppException("模板包含不支持的编排字段，请先调整作业配置", status_code=400)
        data = {**blueprint, **{key: value for key, value in overrides.items() if value is not None}}
        data.update(template_id=template_id, status="draft")
        data["parameters"] = {**(blueprint.get("parameters") or {}), **(overrides.get("parameters") or {})}
        from pydantic import ValidationError as SchemaValidationError
        try:
            payload = JobCreate.model_validate(data)
        except SchemaValidationError:
            raise AppException("模板作业配置不完整或无效，请检查脚本、目标和策略", status_code=400)
        if not payload.script_id:
            raise AppException("请选择可执行脚本", status_code=400)
        AutomationService.resolve_authorized_targets(db, payload.target_scope, actor, permission="view")
        return AutomationService.create_job(db, payload.model_dump(), actor.id)

    @staticmethod
    def update_job(db: Session, job_id: int, data: dict, actor: User) -> AutomationJob:
        row = AutomationService.get_or_404(db, AutomationJob, job_id)
        from pydantic import ValidationError as SchemaValidationError
        try:
            payload = JobCreate.model_validate({**{key: getattr(row, key) for key in JobCreate.model_fields}, **data})
        except SchemaValidationError:
            raise AppException("作业配置无效，请检查目标和执行策略", status_code=400)
        if payload.script_id:
            AutomationService.get_or_404(db, AutomationScript, payload.script_id)
        AutomationService.resolve_authorized_targets(db, payload.target_scope, actor, permission="view")
        return AutomationService.update_row(db, AutomationJob, job_id, payload.model_dump(), actor.id)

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
            conditions.append(AutomationSchedule.name.ilike(f"%{_escape_like(keyword)}%", escape="\\"))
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
        dispatches: list[tuple[int, int, int]] = []
        for schedule in schedules:
            # Legacy schedules can outlive their creator (the FK is nullable).
            # They must never run as a substitute administrator, and leaving
            # them enabled would retry and log the same unsafe dispatch every
            # cron tick. Disable them until an operator assigns a valid owner.
            if not schedule.created_by:
                schedule.enabled = False
                schedule.next_run_at = None
                summary["failed"] += 1
                logger.warning(
                    "disabled automation schedule without creator schedule_id=%s",
                    schedule.id,
                )
                continue

            scheduled_at = schedule.next_run_at
            if scheduled_at is not None and scheduled_at.tzinfo is None:
                scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
            try:
                next_run_at = AutomationService.next_cron_time(
                    schedule.cron_expr,
                    schedule.timezone,
                    after=max(now, scheduled_at or now) + timedelta(microseconds=1),
                )
            except Exception:
                # A manually corrupted/legacy cron expression must not keep
                # poisoning every scheduler tick either.
                schedule.enabled = False
                schedule.next_run_at = None
                summary["failed"] += 1
                logger.exception("disabled automation schedule with invalid cron schedule_id=%s", schedule.id)
                continue

            schedule.next_run_at = next_run_at
            schedule.last_run_at = now
            dispatches.append((schedule.id, schedule.job_id, schedule.created_by))

        # Claim the entire selected batch in one transaction. Committing inside
        # the loop releases locks on the remaining due rows; another scheduler
        # worker could then pick them while this worker still has stale copies,
        # causing duplicate remote execution.
        if schedules:
            db.commit()

        for schedule_id, job_id, user_id in dispatches:
            try:
                AutomationService.execute(
                    db,
                    ExecuteRequest(job_id=job_id),
                    user_id,
                    trigger_type="schedule",
                )
                summary["executed"] += 1
            except Exception:
                db.rollback()
                summary["failed"] += 1
                logger.exception("automation schedule dispatch failed schedule_id=%s", schedule_id)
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
        actor = db.get(User, user_id)
        if actor is None or not actor.is_active:
            raise PermissionDeniedError("执行身份无效或已被禁用")
        if not RBACService.check_permission(db, actor.id, "automation_execution", "execute"):
            raise PermissionDeniedError("执行身份已无自动化执行权限")
        if script.status != "active":
            raise AppException("脚本未启用", status_code=400)
        # Object-level authorization: the coarse ``automation_execution:execute``
        # permission is not a licence to run commands on every managed host.
        # Scheduled runs land here too, carrying the schedule owner's identity,
        # so a schedule cannot be used to escape the grant check.
        targets = AutomationService.resolve_authorized_targets(db, target_scope, actor)
        if not targets:
            raise AppException("没有匹配到可执行服务器资源", status_code=400)
        now = utcnow()
        # The approval gate must not key off a level the script's author chose:
        # marking a destructive script "normal" would skip approval entirely.
        # Take the higher of declared and server-evaluated risk.
        risk_level, risk_reasons = script_risk.effective_level(
            script.risk_level, script.content, script.script_type
        )
        status = "pending_approval" if require_approval or risk_level in {"high", "critical"} else "running"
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
            AutomationService._record_approval_snapshot(db, execution, script, targets, timeout_seconds)
            detail = "执行进入审批等待状态"
            if risk_reasons:
                detail += f"（服务端评定风险 {risk_level}：{'、'.join(risk_reasons)}）"
            db.add(
                AutomationLog(
                    execution_id=execution.id,
                    stream="system",
                    content=detail,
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
    def _command_audit(db, script, target_id, user_id, exit_code, result) -> None:
        risk, _ = script_risk.effective_level(script.risk_level, script.content, script.script_type)
        db.add(OpsCommandLog(
            user_id=user_id, resource_id=target_id, command=f"automation:{script.name}",
            result=result[-8000:], exit_code=exit_code,
            risk_level="danger" if risk in {"high", "critical"} else "normal",
        ))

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
            for target in targets:
                AutomationService._command_audit(db, script, target.id, user_id, 127, message)
            return

        encryption = CredentialEncryptionService()
        command = AutomationService._shell_command(script.content)
        worst_exit_code = 0
        failed_messages: list[str] = []

        for target in targets:
            hosts = AutomationService._host_candidates(target)
            if AutomationService._is_local_target(hosts):
                # Refuse to run automation on the control node itself. A target
                # resolving to loopback/localhost would execute the script with
                # the orchestrator's (elevated) privileges instead of on a
                # managed host — a sandbox-escape / privilege-escalation vector.
                msg = f"资源 {target.id} 指向本机回环地址，已拒绝在控制节点执行"
                failed_messages.append(msg)
                worst_exit_code = max(worst_exit_code, 126)
                db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="system", content=msg, exit_code=126, status="error", created_by=user_id, updated_by=user_id))
                AutomationService._command_audit(db, script, target.id, user_id, 126, msg)
                continue

            credential = AutomationService._credential_for_target(db, target.id)
            if credential is None:
                msg = f"资源 {target.id} 未配置可用 SSH 凭据"
                failed_messages.append(msg)
                worst_exit_code = max(worst_exit_code, 127)
                db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="system", content=msg, exit_code=127, status="error", created_by=user_id, updated_by=user_id))
                AutomationService._command_audit(db, script, target.id, user_id, 127, msg)
                continue

            if not hosts:
                msg = f"资源 {target.id} 未配置 IP 地址"
                failed_messages.append(msg)
                worst_exit_code = max(worst_exit_code, 127)
                db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="system", content=msg, exit_code=127, status="error", created_by=user_id, updated_by=user_id))
                AutomationService._command_audit(db, script, target.id, user_id, 127, msg)
                continue

            manager = None
            try:
                if credential.auth_type == "password":
                    password = encryption.decrypt(credential.secret_source.password_encrypted)
                    private_key = None
                else:
                    password = None
                    private_key = encryption.decrypt(credential.secret_source.private_key_encrypted)
                manager = SSHConnectionManager(
                    host=hosts[0],
                    host_candidates=hosts,
                    port=credential.resolve_ssh_port(),
                    username=credential.username,
                    password=password,
                    private_key=private_key,
                    timeout=min(max(timeout_seconds, 5), 60),
                )
                stdout, stderr, exit_code = manager.execute_command(command)
                credential.last_used_at = utcnow()

                if stdout:
                    db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="stdout", content=stdout, exit_code=exit_code, status="success" if exit_code == 0 else "error", created_by=user_id, updated_by=user_id))
                if stderr:
                    db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="stderr", content=stderr, exit_code=exit_code, status="error" if exit_code else "warning", created_by=user_id, updated_by=user_id))
                if not stdout and not stderr:
                    db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="stdout", content="", exit_code=exit_code, status="success" if exit_code == 0 else "error", created_by=user_id, updated_by=user_id))
                AutomationService._command_audit(db, script, target.id, user_id, exit_code, stdout or stderr or "")
                if exit_code:
                    failed_messages.append(f"资源 {target.id} 执行失败 exit_code={exit_code}")
                    worst_exit_code = max(worst_exit_code, int(exit_code))
            except Exception as exc:  # noqa: BLE001
                msg = f"资源 {target.id} 执行异常: {exc}"
                failed_messages.append(msg)
                worst_exit_code = max(worst_exit_code, 1)
                db.add(AutomationLog(execution_id=execution.id, target_id=target.id, stream="system", content=msg, exit_code=1, status="error", created_by=user_id, updated_by=user_id))
                AutomationService._command_audit(db, script, target.id, user_id, 1, msg)
            finally:
                if manager is not None:
                    try:
                        manager.disconnect()
                    except Exception:
                        logger.warning("SSH cleanup failed resource_id=%s", target.id)

        ended = utcnow()
        execution.ended_at = ended
        execution.duration_ms = int((ended - execution.started_at).total_seconds() * 1000) if execution.started_at else 0
        execution.exit_code = worst_exit_code
        execution.status = "success" if worst_exit_code == 0 else "failed"
        execution.error_message = "; ".join(failed_messages) if failed_messages else None

    @staticmethod
    def _is_local_target(hosts: list[str]) -> bool:
        for host in hosts:
            if host.lower().rstrip(".") == "localhost":
                return True
            try:
                address = ip_address(host.strip("[]"))
                address = getattr(address, "ipv4_mapped", None) or address
                if address.is_loopback or address.is_unspecified:
                    return True
            except ValueError:
                continue
        return False

    @staticmethod
    def approve(db: Session, execution_id: int, approved: bool, user_id: int, comment: str | None = None) -> AutomationExecution:
        """Approve or reject a pending execution.

        Separation of duties is enforced here: the approver may not be the
        requester, and authorization is re-evaluated at approval time against
        the *requester's* grants, because a grant may have been revoked while
        the request sat in the queue.

        On approval the execution actually runs, using the same SSH executor as
        the direct path. It previously recorded ``failed``/exit 127 with a note
        that no executor was wired, which was no longer true and quietly turned
        the approval queue into a black hole — pushing operators to lower a
        script's ``risk_level`` to escape approval altogether.
        """
        row = db.scalar(
            select(AutomationExecution).where(
                AutomationExecution.id == execution_id,
                AutomationExecution.is_deleted.is_(False),
            ).with_for_update().execution_options(populate_existing=True)
        )
        if row is None:
            raise AppException("执行不存在", status_code=404)
        if row.approval_status != "pending":
            raise AppException("当前执行不在待审批状态", status_code=400)
        if not RBACService.check_permission(db, user_id, "automation_approval", "manage"):
            raise PermissionDeniedError("无自动化审批权限")

        if not approved:
            row.approval_status = "rejected"
            row.approved_by = user_id
            row.approved_at = utcnow()
            row.status = "rejected"
            row.started_at = row.started_at or utcnow()
            row.ended_at = utcnow()
            row.duration_ms = 0
            row.exit_code = None
            row.error_message = comment
            row.updated_by = user_id
            db.add(AutomationLog(execution_id=row.id, stream="system", content=comment or "审批已拒绝", status="warning", created_by=user_id, updated_by=user_id))
            db.commit()
            db.refresh(row)
            return row

        if row.triggered_by == user_id:
            raise PermissionDeniedError("不能审批自己提交的执行请求")

        requester = db.get(User, row.triggered_by) if row.triggered_by else None
        if requester is None or not requester.is_active:
            raise AppException("提交人已失效，无法批准该执行", status_code=400)
        if not RBACService.check_permission(db, requester.id, "automation_execution", "execute"):
            raise PermissionDeniedError("提交人已无自动化执行权限")

        script = AutomationService.get_or_404(db, AutomationScript, row.script_id)
        targets = AutomationService.resolve_authorized_targets(db, row.target_scope or {}, requester)
        if not targets:
            raise AppException("提交人已无该执行目标的授权，或目标已不可用", status_code=400)

        snapshot = db.scalar(select(AutomationLog).where(
            AutomationLog.execution_id == row.id, AutomationLog.stream == "approval_guard",
            AutomationLog.is_deleted.is_(False),
        ).order_by(AutomationLog.id).limit(1))
        if snapshot is None:
            raise AppException("待审批执行缺少安全快照，请重新提交", status_code=409)
        try:
            guard = json.loads(snapshot.content)
            timeout_seconds = guard["timeout_seconds"]
            fingerprint = guard["fingerprint"]
            if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 86400:
                raise ValueError("invalid timeout")
        except (ValueError, KeyError, TypeError) as exc:
            raise AppException("执行快照无效，请重新提交", status_code=409) from exc
        if fingerprint != AutomationService._approval_fingerprint(row, script, targets, timeout_seconds):
            raise AppException("脚本或执行目标已变更，请重新提交审批", status_code=409)

        row.approval_status = "approved"
        row.approved_by = user_id
        row.approved_at = utcnow()
        row.status = "running"
        row.started_at = utcnow()
        row.resolved_targets = [
            {"id": t.id, "name": t.instance_name or t.instance_id, "private_ip": t.private_ip, "public_ip": t.public_ip}
            for t in targets
        ]
        row.updated_by = user_id
        db.add(AutomationLog(execution_id=row.id, stream="system", content=f"审批通过（审批人 user_id={user_id}），开始执行", status="success", created_by=user_id, updated_by=user_id))

        # Run as the requester: the approver authorizes, the requester owns the
        # action, and the command log must attribute it to them.
        AutomationService._execute_shell_over_ssh(db, row, script, targets, timeout_seconds, requester.id)
        db.commit()
        db.refresh(row)
        return row
