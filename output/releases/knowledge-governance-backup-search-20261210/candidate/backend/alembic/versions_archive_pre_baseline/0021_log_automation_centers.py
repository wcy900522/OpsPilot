"""Add Log Center and Automation Center tables

Revision ID: 0021_log_automation_centers
Revises: 0020_monitoring_center
Create Date: 2026-07-07 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0021_log_automation_centers"
down_revision: Union[str, None] = "0020_monitoring_center"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def audit_columns() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
    ]


def add_audit_indexes(table: str) -> None:
    for column in ("created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_{table}_{column}", table, [column])


def upgrade() -> None:
    jsonb = postgresql.JSONB(astext_type=sa.Text())

    op.create_table(
        "log_provider",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("provider_type", sa.String(32), nullable=False),
        sa.Column("base_url", sa.String(512), nullable=False),
        sa.Column("auth_type", sa.String(32), nullable=False, server_default="none"),
        sa.Column("username", sa.String(128), nullable=True),
        sa.Column("password_encrypted", sa.Text(), nullable=True),
        sa.Column("token_encrypted", sa.Text(), nullable=True),
        sa.Column("index_pattern", sa.String(256), nullable=True),
        sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("labels", jsonb, nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("name", "provider_type", name="uq_log_provider_name_type"),
    )
    op.create_index("ix_log_provider_type_enabled", "log_provider", ["provider_type", "enabled", "is_deleted"])
    add_audit_indexes("log_provider")

    op.create_table(
        "log_source",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("log_provider.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("collection_mode", sa.String(32), nullable=False, server_default="provider"),
        sa.Column("path_pattern", sa.String(512), nullable=True),
        sa.Column("query_template", sa.Text(), nullable=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("namespace", sa.String(128), nullable=True),
        sa.Column("workload", sa.String(256), nullable=True),
        sa.Column("pod", sa.String(256), nullable=True),
        sa.Column("container", sa.String(256), nullable=True),
        sa.Column("labels", jsonb, nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        *audit_columns(),
    )
    op.create_index("ix_log_source_type_enabled", "log_source", ["source_type", "enabled", "is_deleted"])
    op.create_index("ix_log_source_relations", "log_source", ["resource_id", "application_id", "cluster_id"])
    for column in ("provider_id", "resource_id", "application_id", "environment_id", "cluster_id"):
        op.create_index(f"ix_log_source_{column}", "log_source", [column])
    add_audit_indexes("log_source")

    op.create_table(
        "log_archive",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("log_provider.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("scope", jsonb, nullable=True),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("compression", sa.String(32), nullable=False, server_default="tar.gz"),
        sa.Column("storage_type", sa.String(32), nullable=False),
        sa.Column("storage_path", sa.String(1024), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        *audit_columns(),
    )
    op.create_index("ix_log_archive_status_period", "log_archive", ["status", "period_start", "period_end"])
    op.create_index("ix_log_archive_provider_id", "log_archive", ["provider_id"])
    add_audit_indexes("log_archive")

    op.create_table("log_favorite", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("name", sa.String(128), nullable=False), sa.Column("query", jsonb, nullable=False), *audit_columns(), sa.UniqueConstraint("created_by", "name", name="uq_log_favorite_owner_name"))
    add_audit_indexes("log_favorite")
    op.create_table("log_history", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("query", jsonb, nullable=False), sa.Column("provider_id", sa.Integer(), sa.ForeignKey("log_provider.id", ondelete="SET NULL"), nullable=True), sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"), sa.Column("duration_ms", sa.Integer(), nullable=True), *audit_columns())
    op.create_index("ix_log_history_user_created", "log_history", ["created_by", "created_at"])
    add_audit_indexes("log_history")
    op.create_table("log_saved_query", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("name", sa.String(128), nullable=False), sa.Column("description", sa.Text(), nullable=True), sa.Column("query", jsonb, nullable=False), sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.false()), *audit_columns(), sa.UniqueConstraint("created_by", "name", name="uq_log_saved_query_owner_name"))
    add_audit_indexes("log_saved_query")
    op.create_table("log_alert", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("name", sa.String(128), nullable=False), sa.Column("query", jsonb, nullable=False), sa.Column("severity", sa.String(32), nullable=False, server_default="warning"), sa.Column("threshold", sa.Integer(), nullable=False, server_default="1"), sa.Column("window_seconds", sa.Integer(), nullable=False, server_default="300"), sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()), sa.Column("last_eval_at", sa.DateTime(timezone=True), nullable=True), sa.Column("last_eval_result", jsonb, nullable=True), *audit_columns())
    op.create_index("ix_log_alert_enabled_level", "log_alert", ["enabled", "severity", "is_deleted"])
    add_audit_indexes("log_alert")
    op.create_table("log_statistics", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("stat_date", sa.DateTime(timezone=True), nullable=False), sa.Column("scope_type", sa.String(32), nullable=False), sa.Column("scope_id", sa.Integer(), nullable=True), sa.Column("metric_name", sa.String(128), nullable=False), sa.Column("metric_value", sa.Integer(), nullable=False, server_default="0"), sa.Column("payload", jsonb, nullable=True), *audit_columns(), sa.UniqueConstraint("stat_date", "scope_type", "scope_id", "metric_name", name="uq_log_statistics_scope_metric"))
    op.create_index("ix_log_statistics_date_scope", "log_statistics", ["stat_date", "scope_type", "scope_id"])
    add_audit_indexes("log_statistics")

    op.create_table("automation_script", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("name", sa.String(128), nullable=False), sa.Column("script_type", sa.String(32), nullable=False), sa.Column("description", sa.Text(), nullable=True), sa.Column("content", sa.Text(), nullable=False), sa.Column("version", sa.String(64), nullable=False, server_default="1.0.0"), sa.Column("risk_level", sa.String(32), nullable=False, server_default="normal"), sa.Column("tags", jsonb, nullable=True), sa.Column("status", sa.String(32), nullable=False, server_default="active"), *audit_columns(), sa.UniqueConstraint("name", "script_type", "created_by", name="uq_automation_script_owner_name_type"))
    op.create_index("ix_automation_script_type_status", "automation_script", ["script_type", "status", "is_deleted"])
    add_audit_indexes("automation_script")

    op.create_table("automation_template", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("name", sa.String(128), nullable=False), sa.Column("template_type", sa.String(32), nullable=False), sa.Column("description", sa.Text(), nullable=True), sa.Column("config", jsonb, nullable=False), sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()), *audit_columns(), sa.UniqueConstraint("name", "template_type", name="uq_automation_template_name_type"))
    add_audit_indexes("automation_template")

    op.create_table("automation_job", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("name", sa.String(128), nullable=False), sa.Column("job_type", sa.String(32), nullable=False, server_default="script"), sa.Column("script_id", sa.Integer(), sa.ForeignKey("automation_script.id", ondelete="SET NULL"), nullable=True), sa.Column("template_id", sa.Integer(), sa.ForeignKey("automation_template.id", ondelete="SET NULL"), nullable=True), sa.Column("target_scope", jsonb, nullable=False), sa.Column("parameters", jsonb, nullable=True), sa.Column("strategy", sa.String(32), nullable=False, server_default="parallel"), sa.Column("batch_size", sa.Integer(), nullable=True), sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="600"), sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"), sa.Column("require_approval", sa.Boolean(), nullable=False, server_default=sa.false()), sa.Column("status", sa.String(32), nullable=False, server_default="draft"), *audit_columns())
    op.create_index("ix_automation_job_status_strategy", "automation_job", ["status", "strategy", "is_deleted"])
    for column in ("script_id", "template_id"):
        op.create_index(f"ix_automation_job_{column}", "automation_job", [column])
    add_audit_indexes("automation_job")

    op.create_table("automation_schedule", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("name", sa.String(128), nullable=False), sa.Column("job_id", sa.Integer(), sa.ForeignKey("automation_job.id", ondelete="CASCADE"), nullable=False), sa.Column("cron_expr", sa.String(128), nullable=False), sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Shanghai"), sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()), sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True), sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True), *audit_columns())
    op.create_index("ix_automation_schedule_enabled_next", "automation_schedule", ["enabled", "next_run_at", "is_deleted"])
    op.create_index("ix_automation_schedule_job_id", "automation_schedule", ["job_id"])
    add_audit_indexes("automation_schedule")

    op.create_table("automation_execution", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("execution_id", sa.String(64), nullable=False), sa.Column("job_id", sa.Integer(), sa.ForeignKey("automation_job.id", ondelete="SET NULL"), nullable=True), sa.Column("script_id", sa.Integer(), sa.ForeignKey("automation_script.id", ondelete="SET NULL"), nullable=True), sa.Column("triggered_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True), sa.Column("trigger_type", sa.String(32), nullable=False, server_default="manual"), sa.Column("target_scope", jsonb, nullable=False), sa.Column("resolved_targets", jsonb, nullable=True), sa.Column("parameters", jsonb, nullable=True), sa.Column("strategy", sa.String(32), nullable=False, server_default="parallel"), sa.Column("status", sa.String(32), nullable=False, server_default="queued"), sa.Column("started_at", sa.DateTime(timezone=True), nullable=True), sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True), sa.Column("duration_ms", sa.Integer(), nullable=True), sa.Column("exit_code", sa.Integer(), nullable=True), sa.Column("error_message", sa.Text(), nullable=True), sa.Column("approval_status", sa.String(32), nullable=False, server_default="not_required"), sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True), sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True), *audit_columns(), sa.UniqueConstraint("execution_id", name="uq_automation_execution_id"))
    op.create_index("ix_automation_execution_status_created", "automation_execution", ["status", "created_at"])
    op.create_index("ix_automation_execution_job_created", "automation_execution", ["job_id", "created_at"])
    for column in ("script_id", "triggered_by", "approved_by"):
        op.create_index(f"ix_automation_execution_{column}", "automation_execution", [column])
    add_audit_indexes("automation_execution")

    op.create_table("automation_log", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("execution_id", sa.Integer(), sa.ForeignKey("automation_execution.id", ondelete="CASCADE"), nullable=False), sa.Column("target_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True), sa.Column("stream", sa.String(16), nullable=False, server_default="system"), sa.Column("content", sa.Text(), nullable=False), sa.Column("exit_code", sa.Integer(), nullable=True), sa.Column("status", sa.String(32), nullable=False, server_default="info"), *audit_columns())
    op.create_index("ix_automation_log_execution_time", "automation_log", ["execution_id", "created_at"])
    op.create_index("ix_automation_log_target_time", "automation_log", ["target_id", "created_at"])
    add_audit_indexes("automation_log")

    op.create_table("automation_policy", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("name", sa.String(128), nullable=False), sa.Column("scope_type", sa.String(32), nullable=False), sa.Column("scope_filter", jsonb, nullable=True), sa.Column("risk_level", sa.String(32), nullable=False, server_default="high"), sa.Column("require_approval", sa.Boolean(), nullable=False, server_default=sa.true()), sa.Column("approval_steps", jsonb, nullable=True), sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()), *audit_columns())
    op.create_index("ix_automation_policy_enabled_scope", "automation_policy", ["enabled", "scope_type", "is_deleted"])
    add_audit_indexes("automation_policy")

    op.create_table("automation_permission", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("subject_type", sa.String(32), nullable=False), sa.Column("subject_id", sa.Integer(), nullable=False), sa.Column("scope_type", sa.String(32), nullable=False), sa.Column("scope_id", sa.Integer(), nullable=True), sa.Column("actions", jsonb, nullable=False), *audit_columns())
    op.create_index("ix_automation_permission_subject", "automation_permission", ["subject_type", "subject_id", "scope_type", "scope_id"])
    add_audit_indexes("automation_permission")

    op.create_table("automation_statistics", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("stat_date", sa.DateTime(timezone=True), nullable=False), sa.Column("metric_name", sa.String(128), nullable=False), sa.Column("metric_value", sa.Integer(), nullable=False, server_default="0"), sa.Column("scope_type", sa.String(32), nullable=False, server_default="global"), sa.Column("scope_id", sa.Integer(), nullable=True), sa.Column("payload", jsonb, nullable=True), *audit_columns(), sa.UniqueConstraint("stat_date", "metric_name", "scope_type", "scope_id", name="uq_automation_statistics_metric"))
    op.create_index("ix_automation_statistics_date_metric", "automation_statistics", ["stat_date", "metric_name"])
    add_audit_indexes("automation_statistics")


def downgrade() -> None:
    for table in [
        "automation_statistics", "automation_permission", "automation_policy", "automation_log",
        "automation_execution", "automation_schedule", "automation_job", "automation_template",
        "automation_script", "log_statistics", "log_alert", "log_saved_query", "log_history",
        "log_favorite", "log_archive", "log_source", "log_provider",
    ]:
        op.drop_table(table)
