"""add persistent FinOps work queue

Revision ID: 0028_finops_tasks
Revises: 0027_finops_allocation_history
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0028_finops_tasks"
down_revision: Union[str, None] = "0027_finops_allocation_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "finops_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_no", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("dedupe_key", sa.String(256), nullable=False),
        sa.Column("payload", postgresql.JSONB()),
        sa.Column("result", postgresql.JSONB()),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.String(40)),
        sa.Column("ended_at", sa.String(40)),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("task_no", name="uq_finops_task_no"),
    )
    op.create_index("ix_finops_tasks_dedupe_key", "finops_tasks", ["dedupe_key"])
    op.create_index("ix_finops_task_status_created", "finops_tasks", ["status", "created_at"])
    op.create_index("ix_finops_task_action_created", "finops_tasks", ["action", "created_at"])


def downgrade() -> None:
    op.drop_table("finops_tasks")
