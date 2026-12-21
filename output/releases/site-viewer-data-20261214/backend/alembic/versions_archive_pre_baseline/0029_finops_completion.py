"""complete FinOps finance, audit and recommendation evidence

Revision ID: 0029_finops_completion
Revises: 0028_finops_tasks
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0029_finops_completion"
down_revision: Union[str, None] = "0028_finops_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("original_amount", "coupon_amount", "refund_amount", "arrears_amount"):
        op.add_column("cloud_cost_line_items", sa.Column(name, sa.Float(), nullable=True))
    op.add_column("cloud_cost_line_items", sa.Column("billing_status", sa.String(32), nullable=True))
    op.create_index("ix_cloud_cost_line_items_billing_status", "cloud_cost_line_items", ["billing_status"])

    op.create_table(
        "cloud_bill_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cloud_type", sa.String(32), nullable=False),
        sa.Column("billing_cycle", sa.String(16), nullable=False),
        sa.Column("sync_batch_no", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="success"),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(16), nullable=False, server_default="CNY"),
        sa.Column("raw_payload", postgresql.JSONB()),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("account_id", "billing_cycle", "sync_batch_no", name="uq_cloud_bill_snapshot_batch"),
    )
    op.create_index("ix_cloud_bill_snapshots_account_id", "cloud_bill_snapshots", ["account_id"])
    op.create_index("ix_cloud_bill_snapshots_cloud_type", "cloud_bill_snapshots", ["cloud_type"])
    op.create_index("ix_cloud_bill_snapshots_billing_cycle", "cloud_bill_snapshots", ["billing_cycle"])
    op.create_index("ix_cloud_bill_snapshots_status", "cloud_bill_snapshots", ["status"])
    op.create_index("ix_cloud_bill_snapshot_cycle_account", "cloud_bill_snapshots", ["billing_cycle", "account_id", "created_at"])

    op.add_column("finops_recommendations", sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("finops_recommendations", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("finops_recommendations", sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("finops_recommendations", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("finops_recommendations", sa.Column("execution_reference", sa.String(255), nullable=True))
    op.add_column("finops_recommendations", sa.Column("rollback_plan", sa.Text(), nullable=True))
    op.create_index("ix_finops_recommendations_due_at", "finops_recommendations", ["due_at"])

    op.create_table(
        "finops_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("operator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(64)),
        sa.Column("target_id", sa.String(128)),
        sa.Column("summary", sa.String(255), nullable=False),
        sa.Column("detail", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_finops_audit_logs_operator_id", "finops_audit_logs", ["operator_id"])
    op.create_index("ix_finops_audit_logs_action", "finops_audit_logs", ["action"])
    op.create_index("ix_finops_audit_action_created", "finops_audit_logs", ["action", "created_at"])
    op.create_index("ix_finops_audit_target", "finops_audit_logs", ["target_type", "target_id"])


def downgrade() -> None:
    op.drop_table("finops_audit_logs")
    op.drop_index("ix_finops_recommendations_due_at", table_name="finops_recommendations")
    for name in ("rollback_plan", "execution_reference", "verified_at", "executed_at", "approved_at", "due_at"):
        op.drop_column("finops_recommendations", name)
    op.drop_table("cloud_bill_snapshots")
    op.drop_index("ix_cloud_cost_line_items_billing_status", table_name="cloud_cost_line_items")
    for name in ("billing_status", "arrears_amount", "refund_amount", "coupon_amount", "original_amount"):
        op.drop_column("cloud_cost_line_items", name)
