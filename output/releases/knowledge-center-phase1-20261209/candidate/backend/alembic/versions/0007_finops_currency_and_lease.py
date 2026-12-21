"""Record allocation currency and fence FinOps task ownership.

Revision ID: 0007_finops_currency_lease
Revises: 0006_strategy_tables
"""
from alembic import op
import sqlalchemy as sa


revision = "0007_finops_currency_lease"
down_revision = "0006_strategy_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Historical mixed-currency snapshots cannot be safely assigned a currency.
    op.add_column("finops_allocation_runs", sa.Column("currency", sa.String(16), nullable=True))
    op.add_column("finops_tasks", sa.Column("lease_id", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("finops_tasks", "lease_id")
    op.drop_column("finops_allocation_runs", "currency")
