"""add immutable FinOps allocation calculation history

Revision ID: 0027_finops_allocation_history
Revises: 0026_cost_line_items
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0027_finops_allocation_history"
down_revision: Union[str, None] = "0026_cost_line_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "finops_allocation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("billing_cycle", sa.String(16), nullable=False),
        sa.Column("calculation_version", sa.Integer(), nullable=False),
        sa.Column("source_line_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_product_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("allocated_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("unallocated_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("calculation_note", sa.Text()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("billing_cycle", "calculation_version", name="uq_finops_allocation_run_cycle_version"),
    )
    op.create_index("ix_finops_allocation_run_cycle", "finops_allocation_runs", ["billing_cycle", "created_at"])
    op.create_table(
        "finops_allocation_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("allocation_run_id", sa.Integer(), sa.ForeignKey("finops_allocation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("business_system_id", sa.Integer(), sa.ForeignKey("business_systems.id", ondelete="SET NULL")),
        sa.Column("allocation_scope", sa.String(32), nullable=False, server_default="business_system"),
        sa.Column("amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(16), nullable=False, server_default="CNY"),
        sa.Column("source_summary", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_finops_allocation_results_allocation_run_id", "finops_allocation_results", ["allocation_run_id"])
    op.create_index("ix_finops_allocation_results_business_system_id", "finops_allocation_results", ["business_system_id"])
    op.create_index("ix_finops_allocation_result_run_system", "finops_allocation_results", ["allocation_run_id", "business_system_id"])


def downgrade() -> None:
    op.drop_table("finops_allocation_results")
    op.drop_table("finops_allocation_runs")
