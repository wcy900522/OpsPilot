"""Persist the policy and progress for sequential release approvals.

Revision ID: 0008_release_approval
Revises: 0007_finops_currency_lease
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0008_release_approval"
down_revision = "0007_finops_currency_lease"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # NULL distinguishes historical releases whose policy at creation time
    # cannot be reconstructed safely from the current mutable strategy.
    op.add_column("release_processes", sa.Column("approval_policy_snapshot", JSONB(), nullable=True))
    op.add_column("release_processes", sa.Column("approval_step_index", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("release_processes", sa.Column("approval_decisions", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("release_processes", "approval_decisions")
    op.drop_column("release_processes", "approval_step_index")
    op.drop_column("release_processes", "approval_policy_snapshot")
