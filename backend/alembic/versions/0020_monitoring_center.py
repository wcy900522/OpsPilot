"""Add Monitoring Center tables

Revision ID: 0020_monitoring_center
Revises: 0019_resource_10k_perf
Create Date: 2026-07-07 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0020_monitoring_center"
down_revision: Union[str, None] = "0019_resource_10k_perf"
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


def upgrade() -> None:
    jsonb = postgresql.JSONB(astext_type=sa.Text())

    op.create_table(
        "monitor_datasource",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("datasource_type", sa.String(32), nullable=False, server_default="prometheus"),
        sa.Column("base_url", sa.String(512), nullable=False),
        sa.Column("auth_type", sa.String(32), nullable=False, server_default="none"),
        sa.Column("username", sa.String(128), nullable=True),
        sa.Column("password_encrypted", sa.Text(), nullable=True),
        sa.Column("token_encrypted", sa.Text(), nullable=True),
        sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("labels", jsonb, nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("name", "datasource_type", name="uq_monitor_datasource_name_type"),
    )
    op.create_index("ix_monitor_datasource_type_enabled", "monitor_datasource", ["datasource_type", "enabled", "is_deleted"])
    op.create_index("ix_monitor_datasource_created_by", "monitor_datasource", ["created_by"])
    op.create_index("ix_monitor_datasource_updated_by", "monitor_datasource", ["updated_by"])
    op.create_index("ix_monitor_datasource_is_deleted", "monitor_datasource", ["is_deleted"])

    op.create_table(
        "monitor_target",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("datasource_id", sa.Integer(), sa.ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True),
        sa.Column("external_id", sa.String(512), nullable=False),
        sa.Column("target_type", sa.String(64), nullable=False),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("address", sa.String(512), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("health", sa.String(32), nullable=True),
        sa.Column("labels", jsonb, nullable=True),
        sa.Column("last_scrape_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="SET NULL"), nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("datasource_id", "external_id", name="uq_monitor_target_external"),
    )
    for column in ("datasource_id", "resource_id", "application_id", "environment_id", "cluster_id", "created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_target_{column}", "monitor_target", [column])
    op.create_index("ix_monitor_target_type_status", "monitor_target", ["target_type", "status", "is_deleted"])
    op.create_index("ix_monitor_target_resource", "monitor_target", ["resource_id", "application_id", "cluster_id"])

    op.create_table(
        "monitor_metric",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("datasource_id", sa.Integer(), sa.ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True),
        sa.Column("metric_name", sa.String(256), nullable=False),
        sa.Column("metric_type", sa.String(64), nullable=True),
        sa.Column("help_text", sa.Text(), nullable=True),
        sa.Column("unit", sa.String(32), nullable=True),
        sa.Column("labels", jsonb, nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("datasource_id", "metric_name", name="uq_monitor_metric_datasource_name"),
    )
    op.create_index("ix_monitor_metric_name_type", "monitor_metric", ["metric_name", "metric_type", "is_deleted"])
    for column in ("datasource_id", "created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_metric_{column}", "monitor_metric", [column])

    op.create_table(
        "monitor_dashboard",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("scope", sa.String(64), nullable=False, server_default="global"),
        sa.Column("layout", jsonb, nullable=True),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("refresh_interval", sa.Integer(), nullable=False, server_default="60"),
        *audit_columns(),
        sa.UniqueConstraint("name", "created_by", name="uq_monitor_dashboard_owner_name"),
    )
    op.create_index("ix_monitor_dashboard_scope", "monitor_dashboard", ["scope", "is_public", "is_deleted"])
    for column in ("created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_dashboard_{column}", "monitor_dashboard", [column])

    op.create_table(
        "monitor_dashboard_widget",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dashboard_id", sa.Integer(), sa.ForeignKey("monitor_dashboard.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(128), nullable=False),
        sa.Column("widget_type", sa.String(64), nullable=False),
        sa.Column("datasource_id", sa.Integer(), sa.ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True),
        sa.Column("promql", sa.Text(), nullable=True),
        sa.Column("options", jsonb, nullable=True),
        sa.Column("layout", jsonb, nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        *audit_columns(),
    )
    op.create_index("ix_monitor_widget_dashboard_order", "monitor_dashboard_widget", ["dashboard_id", "sort_order", "is_deleted"])
    for column in ("dashboard_id", "datasource_id", "created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_dashboard_widget_{column}", "monitor_dashboard_widget", [column])

    op.create_table(
        "monitor_alert",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("datasource_id", sa.Integer(), sa.ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True),
        sa.Column("alertmanager_id", sa.Integer(), sa.ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fingerprint", sa.String(256), nullable=False),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("severity", sa.String(32), nullable=False, server_default="warning"),
        sa.Column("status", sa.String(32), nullable=False, server_default="firing"),
        sa.Column("source", sa.String(128), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("labels", jsonb, nullable=True),
        sa.Column("annotations", jsonb, nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="SET NULL"), nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("fingerprint", name="uq_monitor_alert_fingerprint"),
    )
    op.create_index("ix_monitor_alert_status_severity", "monitor_alert", ["status", "severity", "starts_at"])
    op.create_index("ix_monitor_alert_relations", "monitor_alert", ["resource_id", "application_id", "cluster_id"])
    for column in ("datasource_id", "alertmanager_id", "acknowledged_by", "resource_id", "application_id", "cluster_id", "created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_alert_{column}", "monitor_alert", [column])

    op.create_table(
        "monitor_alert_rule",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("datasource_id", sa.Integer(), sa.ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("rule_type", sa.String(64), nullable=False, server_default="custom"),
        sa.Column("promql", sa.Text(), nullable=False),
        sa.Column("duration", sa.String(32), nullable=True),
        sa.Column("severity", sa.String(32), nullable=False, server_default="warning"),
        sa.Column("labels", jsonb, nullable=True),
        sa.Column("annotations", jsonb, nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_eval_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_eval_result", jsonb, nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("name", "datasource_id", name="uq_monitor_alert_rule_name_ds"),
    )
    op.create_index("ix_monitor_alert_rule_enabled_type", "monitor_alert_rule", ["enabled", "rule_type", "is_deleted"])
    for column in ("datasource_id", "created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_alert_rule_{column}", "monitor_alert_rule", [column])

    op.create_table(
        "monitor_notification",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("channel_type", sa.String(32), nullable=False),
        sa.Column("config", jsonb, nullable=False),
        sa.Column("policy", jsonb, nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_test_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("name", "channel_type", name="uq_monitor_notification_name_type"),
    )
    op.create_index("ix_monitor_notification_enabled_type", "monitor_notification", ["enabled", "channel_type", "is_deleted"])
    for column in ("created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_notification_{column}", "monitor_notification", [column])

    op.create_table(
        "monitor_sla",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("scope_type", sa.String(64), nullable=False),
        sa.Column("scope_id", sa.Integer(), nullable=True),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("availability", sa.Float(), nullable=True),
        sa.Column("mttr_seconds", sa.Integer(), nullable=True),
        sa.Column("mtbf_seconds", sa.Integer(), nullable=True),
        sa.Column("incident_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("alert_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("report", jsonb, nullable=True),
        *audit_columns(),
    )
    op.create_index("ix_monitor_sla_scope_period", "monitor_sla", ["scope_type", "scope_id", "period_start", "period_end"])
    for column in ("created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_sla_{column}", "monitor_sla", [column])

    op.create_table(
        "monitor_history",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("datasource_id", sa.Integer(), sa.ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("monitor_target.id", ondelete="SET NULL"), nullable=True),
        sa.Column("metric_name", sa.String(256), nullable=False),
        sa.Column("sample_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("labels", jsonb, nullable=True),
        sa.Column("raw_data", jsonb, nullable=True),
        *audit_columns(),
    )
    op.create_index("ix_monitor_history_metric_time", "monitor_history", ["metric_name", "sample_time"])
    op.create_index("ix_monitor_history_target_time", "monitor_history", ["target_id", "sample_time"])
    for column in ("datasource_id", "target_id", "created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_history_{column}", "monitor_history", [column])

    op.create_table(
        "monitor_annotation",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("scope_type", sa.String(64), nullable=True),
        sa.Column("scope_id", sa.Integer(), nullable=True),
        sa.Column("payload", jsonb, nullable=True),
        *audit_columns(),
    )
    op.create_index("ix_monitor_annotation_time_scope", "monitor_annotation", ["event_time", "scope_type", "scope_id"])
    for column in ("created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_annotation_{column}", "monitor_annotation", [column])

    op.create_table(
        "monitor_tag",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("value", sa.String(256), nullable=False),
        sa.Column("color", sa.String(32), nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("key", "value", name="uq_monitor_tag_key_value"),
    )
    op.create_index("ix_monitor_tag_key", "monitor_tag", ["key", "is_deleted"])
    for column in ("created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_monitor_tag_{column}", "monitor_tag", [column])


def downgrade() -> None:
    for table in [
        "monitor_tag",
        "monitor_annotation",
        "monitor_history",
        "monitor_sla",
        "monitor_notification",
        "monitor_alert_rule",
        "monitor_alert",
        "monitor_dashboard_widget",
        "monitor_dashboard",
        "monitor_metric",
        "monitor_target",
        "monitor_datasource",
    ]:
        op.drop_table(table)
