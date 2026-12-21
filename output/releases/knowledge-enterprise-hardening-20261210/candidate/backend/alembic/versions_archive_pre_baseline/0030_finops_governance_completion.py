"""finish FinOps governance facts and lifecycle metadata

Revision ID: 0030_finops_governance
Revises: 0029_finops_completion
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0030_finops_governance"
down_revision: Union[str, None] = "0029_finops_completion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "applications",
        sa.Column("lifecycle_status", sa.String(32), nullable=False, server_default="active"),
    )
    op.create_index("ix_applications_lifecycle_status", "applications", ["lifecycle_status"])

    op.add_column(
        "application_resource_requirements",
        sa.Column("capacity_baseline", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "application_resource_bindings",
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "cloud_cost_line_items",
        sa.Column("source_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_cloud_cost_line_items_source_synced_at",
        "cloud_cost_line_items",
        ["source_synced_at"],
    )
    op.create_table(
        "finops_business_metrics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("business_system_id", sa.Integer(), sa.ForeignKey("business_systems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("billing_cycle", sa.String(16), nullable=False),
        sa.Column("metric_name", sa.String(128), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(32), nullable=False),
        sa.Column("source", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("business_system_id", "billing_cycle", "metric_name", name="uq_finops_business_metric_cycle"),
    )
    op.create_index("ix_finops_business_metrics_system_cycle", "finops_business_metrics", ["business_system_id", "billing_cycle"])
    op.create_index(
        "uq_finops_tasks_active_dedupe",
        "finops_tasks",
        ["dedupe_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_index("uq_finops_tasks_active_dedupe", table_name="finops_tasks")
    op.drop_table("finops_business_metrics")
    op.drop_index("ix_cloud_cost_line_items_source_synced_at", table_name="cloud_cost_line_items")
    op.drop_column("cloud_cost_line_items", "source_synced_at")
    op.drop_column("application_resource_bindings", "confirmed_at")
    op.drop_column("application_resource_requirements", "capacity_baseline")
    op.drop_index("ix_applications_lifecycle_status", table_name="applications")
    op.drop_column("applications", "lifecycle_status")
