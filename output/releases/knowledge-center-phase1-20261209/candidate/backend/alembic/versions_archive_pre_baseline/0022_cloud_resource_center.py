"""Add Cloud Resource Center tables

Revision ID: 0022_cloud_resource_center
Revises: 0021_log_automation_centers
Create Date: 2026-07-07 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0022_cloud_resource_center"
down_revision: Union[str, None] = "0021_log_automation_centers"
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


def audit_indexes(table: str) -> None:
    for column in ("created_by", "updated_by", "is_deleted"):
        op.create_index(f"ix_{table}_{column}", table, [column])


def upgrade() -> None:
    jsonb = postgresql.JSONB(astext_type=sa.Text())

    op.create_table(
        "cloud_provider",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("provider_type", sa.String(32), nullable=False),
        sa.Column("sdk_version", sa.String(128), nullable=True),
        sa.Column("config", jsonb, nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("health_message", sa.Text(), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        *audit_columns(),
        sa.UniqueConstraint("provider_type", "name", name="uq_cloud_provider_type_name"),
    )
    op.create_index("ix_cloud_provider_type_enabled", "cloud_provider", ["provider_type", "enabled", "is_deleted"])
    audit_indexes("cloud_provider")

    op.create_table(
        "cloud_region",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("provider_type", sa.String(32), nullable=False),
        sa.Column("region_id", sa.String(64), nullable=False),
        sa.Column("region_name", sa.String(128), nullable=True),
        sa.Column("endpoint", sa.String(256), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        *audit_columns(),
        sa.UniqueConstraint("provider_type", "region_id", name="uq_cloud_region_provider_region"),
    )
    op.create_index("ix_cloud_region_provider_enabled", "cloud_region", ["provider_type", "enabled", "is_deleted"])
    audit_indexes("cloud_region")

    op.create_table(
        "cloud_resource_task",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("task_no", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cloud_type", sa.String(32), nullable=True),
        sa.Column("resource_type", sa.String(32), nullable=True),
        sa.Column("region", sa.String(64), nullable=True),
        sa.Column("payload", jsonb, nullable=True),
        sa.Column("result", jsonb, nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        *audit_columns(),
        sa.UniqueConstraint("task_no", name="uq_cloud_resource_task_no"),
    )
    op.create_index("ix_cloud_resource_task_status_created", "cloud_resource_task", ["status", "created_at"])
    op.create_index("ix_cloud_resource_task_action_created", "cloud_resource_task", ["action", "created_at"])
    for col in ("resource_id", "account_id"):
        op.create_index(f"ix_cloud_resource_task_{col}", "cloud_resource_task", [col])
    audit_indexes("cloud_resource_task")

    op.create_table(
        "cloud_resource_operation",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("task_id", sa.Integer(), sa.ForeignKey("cloud_resource_task.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("resource_type", sa.String(32), nullable=True),
        sa.Column("cloud_type", sa.String(32), nullable=True),
        sa.Column("region", sa.String(64), nullable=True),
        sa.Column("request_params", jsonb, nullable=True),
        sa.Column("response_data", jsonb, nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("request_id", sa.String(128), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("operator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_ip", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_cloud_resource_operation_resource_time", "cloud_resource_operation", ["resource_id", "created_at"])
    op.create_index("ix_cloud_resource_operation_status_time", "cloud_resource_operation", ["status", "created_at"])
    op.create_index("ix_cloud_resource_operation_operator_time", "cloud_resource_operation", ["operator_id", "created_at"])
    for col in ("task_id", "resource_id", "account_id"):
        op.create_index(f"ix_cloud_resource_operation_{col}", "cloud_resource_operation", [col])

    op.create_table("cloud_resource_snapshot", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False), sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True), sa.Column("snapshot_id", sa.String(128), nullable=False), sa.Column("name", sa.String(256), nullable=True), sa.Column("status", sa.String(32), nullable=True), sa.Column("size_gb", sa.Integer(), nullable=True), sa.Column("region", sa.String(64), nullable=True), sa.Column("raw_data", jsonb, nullable=True), *audit_columns(), sa.UniqueConstraint("account_id", "snapshot_id", name="uq_cloud_resource_snapshot_identity"))
    op.create_index("ix_cloud_resource_snapshot_resource_created", "cloud_resource_snapshot", ["resource_id", "created_at"])
    for col in ("account_id", "resource_id"):
        op.create_index(f"ix_cloud_resource_snapshot_{col}", "cloud_resource_snapshot", [col])
    audit_indexes("cloud_resource_snapshot")

    op.create_table("cloud_resource_image", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False), sa.Column("cloud_type", sa.String(32), nullable=False), sa.Column("image_id", sa.String(128), nullable=False), sa.Column("name", sa.String(256), nullable=True), sa.Column("os_type", sa.String(64), nullable=True), sa.Column("status", sa.String(32), nullable=True), sa.Column("region", sa.String(64), nullable=True), sa.Column("raw_data", jsonb, nullable=True), *audit_columns(), sa.UniqueConstraint("account_id", "image_id", name="uq_cloud_resource_image_identity"))
    op.create_index("ix_cloud_resource_image_provider_region", "cloud_resource_image", ["cloud_type", "region", "is_deleted"])
    op.create_index("ix_cloud_resource_image_account_id", "cloud_resource_image", ["account_id"])
    audit_indexes("cloud_resource_image")

    op.create_table("cloud_resource_monitor", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=True), sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True), sa.Column("cloud_type", sa.String(32), nullable=False), sa.Column("metric_name", sa.String(128), nullable=False), sa.Column("metric_value", sa.Float(), nullable=True), sa.Column("unit", sa.String(32), nullable=True), sa.Column("dimensions", jsonb, nullable=True), sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False), *audit_columns())
    op.create_index("ix_cloud_resource_monitor_metric_time", "cloud_resource_monitor", ["resource_id", "metric_name", "collected_at"])
    op.create_index("ix_cloud_resource_monitor_provider_metric", "cloud_resource_monitor", ["cloud_type", "metric_name", "collected_at"])
    for col in ("resource_id", "account_id", "collected_at"):
        op.create_index(f"ix_cloud_resource_monitor_{col}", "cloud_resource_monitor", [col])
    audit_indexes("cloud_resource_monitor")

    op.create_table("cloud_resource_tag", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False), sa.Column("tag_key", sa.String(128), nullable=False), sa.Column("tag_value", sa.String(512), nullable=True), sa.Column("source", sa.String(32), nullable=False, server_default="cloud"), *audit_columns(), sa.UniqueConstraint("resource_id", "tag_key", name="uq_cloud_resource_tag_key"))
    op.create_index("ix_cloud_resource_tag_key_value", "cloud_resource_tag", ["tag_key", "tag_value", "is_deleted"])
    op.create_index("ix_cloud_resource_tag_resource_id", "cloud_resource_tag", ["resource_id"])
    audit_indexes("cloud_resource_tag")

    op.create_table("cloud_resource_cost", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False), sa.Column("cloud_type", sa.String(32), nullable=False), sa.Column("billing_cycle", sa.String(16), nullable=False), sa.Column("product_name", sa.String(128), nullable=False), sa.Column("amount", sa.Float(), nullable=False, server_default="0"), sa.Column("currency", sa.String(16), nullable=False, server_default="CNY"), sa.Column("raw_data", jsonb, nullable=True), *audit_columns(), sa.UniqueConstraint("account_id", "billing_cycle", "product_name", name="uq_cloud_resource_cost_cycle_product"))
    op.create_index("ix_cloud_resource_cost_cycle_account", "cloud_resource_cost", ["billing_cycle", "account_id", "is_deleted"])
    op.create_index("ix_cloud_resource_cost_account_id", "cloud_resource_cost", ["account_id"])
    audit_indexes("cloud_resource_cost")

    op.create_table("cloud_request_log", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True), sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True), sa.Column("provider_type", sa.String(32), nullable=True), sa.Column("region", sa.String(64), nullable=True), sa.Column("action", sa.String(128), nullable=False), sa.Column("request_params", jsonb, nullable=True), sa.Column("response_data", jsonb, nullable=True), sa.Column("request_id", sa.String(128), nullable=True), sa.Column("status", sa.String(32), nullable=False), sa.Column("error_message", sa.Text(), nullable=True), sa.Column("duration_ms", sa.Integer(), nullable=True), sa.Column("operator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_cloud_request_log_account_time", "cloud_request_log", ["account_id", "created_at"])
    op.create_index("ix_cloud_request_log_status_time", "cloud_request_log", ["status", "created_at"])
    for col in ("account_id", "resource_id", "operator_id"):
        op.create_index(f"ix_cloud_request_log_{col}", "cloud_request_log", [col])

    op.create_table("cloud_resource_history", sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True), sa.Column("event_type", sa.String(64), nullable=False), sa.Column("before_data", jsonb, nullable=True), sa.Column("after_data", jsonb, nullable=True), sa.Column("operator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True), *audit_columns())
    op.create_index("ix_cloud_resource_history_resource_time", "cloud_resource_history", ["resource_id", "created_at"])
    op.create_index("ix_cloud_resource_history_event_time", "cloud_resource_history", ["event_type", "created_at"])
    for col in ("resource_id", "operator_id"):
        op.create_index(f"ix_cloud_resource_history_{col}", "cloud_resource_history", [col])
    audit_indexes("cloud_resource_history")


def downgrade() -> None:
    for table in [
        "cloud_resource_history",
        "cloud_request_log",
        "cloud_resource_cost",
        "cloud_resource_tag",
        "cloud_resource_monitor",
        "cloud_resource_image",
        "cloud_resource_snapshot",
        "cloud_resource_operation",
        "cloud_resource_task",
        "cloud_region",
        "cloud_provider",
    ]:
        op.drop_table(table)
