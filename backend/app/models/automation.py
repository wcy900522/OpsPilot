"""Automation Center models."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AutomationAuditMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class AutomationScript(Base, AutomationAuditMixin):
    __tablename__ = "automation_script"
    __table_args__ = (
        UniqueConstraint("name", "script_type", "created_by", name="uq_automation_script_owner_name_type"),
        Index("ix_automation_script_type_status", "script_type", "status", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    script_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(String(64), default="1.0.0", nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), default="normal", nullable=False)
    tags: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)


class AutomationJob(Base, AutomationAuditMixin):
    __tablename__ = "automation_job"
    __table_args__ = (
        Index("ix_automation_job_status_strategy", "status", "strategy", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    job_type: Mapped[str] = mapped_column(String(32), nullable=False, default="script")
    script_id: Mapped[int | None] = mapped_column(ForeignKey("automation_script.id", ondelete="SET NULL"), nullable=True, index=True)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("automation_template.id", ondelete="SET NULL"), nullable=True, index=True)
    target_scope: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    strategy: Mapped[str] = mapped_column(String(32), default="parallel", nullable=False)
    batch_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=600, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)


class AutomationSchedule(Base, AutomationAuditMixin):
    __tablename__ = "automation_schedule"
    __table_args__ = (Index("ix_automation_schedule_enabled_next", "enabled", "next_run_at", "is_deleted"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    job_id: Mapped[int] = mapped_column(ForeignKey("automation_job.id", ondelete="CASCADE"), nullable=False, index=True)
    cron_expr: Mapped[str] = mapped_column(String(128), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AutomationExecution(Base, AutomationAuditMixin):
    __tablename__ = "automation_execution"
    __table_args__ = (
        Index("ix_automation_execution_status_created", "status", "created_at"),
        Index("ix_automation_execution_job_created", "job_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    execution_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("automation_job.id", ondelete="SET NULL"), nullable=True, index=True)
    script_id: Mapped[int | None] = mapped_column(ForeignKey("automation_script.id", ondelete="SET NULL"), nullable=True, index=True)
    triggered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    trigger_type: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    target_scope: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    resolved_targets: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    strategy: Mapped[str] = mapped_column(String(32), default="parallel", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), default="not_required", nullable=False)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AutomationLog(Base, AutomationAuditMixin):
    __tablename__ = "automation_log"
    __table_args__ = (
        Index("ix_automation_log_execution_time", "execution_id", "created_at"),
        Index("ix_automation_log_target_time", "target_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("automation_execution.id", ondelete="CASCADE"), nullable=False, index=True)
    target_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    stream: Mapped[str] = mapped_column(String(16), default="system", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="info", nullable=False)


class AutomationTemplate(Base, AutomationAuditMixin):
    __tablename__ = "automation_template"
    __table_args__ = (UniqueConstraint("name", "template_type", name="uq_automation_template_name_type"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    template_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AutomationPolicy(Base, AutomationAuditMixin):
    __tablename__ = "automation_policy"
    __table_args__ = (Index("ix_automation_policy_enabled_scope", "enabled", "scope_type", "is_deleted"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_filter: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(32), default="high", nullable=False)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approval_steps: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AutomationPermission(Base, AutomationAuditMixin):
    __tablename__ = "automation_permission"
    __table_args__ = (Index("ix_automation_permission_subject", "subject_type", "subject_id", "scope_type", "scope_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    subject_type: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actions: Mapped[list[str]] = mapped_column(JSONB, nullable=False)


class AutomationStatistics(Base, AutomationAuditMixin):
    __tablename__ = "automation_statistics"
    __table_args__ = (
        UniqueConstraint("stat_date", "metric_name", "scope_type", "scope_id", name="uq_automation_statistics_metric"),
        Index("ix_automation_statistics_date_metric", "stat_date", "metric_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    stat_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    metric_value: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    scope_type: Mapped[str] = mapped_column(String(32), default="global", nullable=False)
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
