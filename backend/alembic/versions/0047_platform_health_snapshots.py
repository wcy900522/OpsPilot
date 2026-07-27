"""add active platform health snapshots

Revision ID: 0047_platform_health_snapshots
Revises: 0046_product_cost_decimal
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0047_platform_health_snapshots"
down_revision: Union[str, None] = "0046_product_cost_decimal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_health_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("service_key", sa.String(64), nullable=False),
        sa.Column("service_name", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("source", sa.String(128), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("service_key", name="uq_platform_health_service_key"),
    )
    op.create_index("ix_platform_health_snapshots_service_key", "platform_health_snapshots", ["service_key"], unique=True)
    op.create_index("ix_platform_health_snapshots_status", "platform_health_snapshots", ["status"])
    op.create_index("ix_platform_health_snapshots_observed_at", "platform_health_snapshots", ["observed_at"])
    op.create_index("ix_platform_health_snapshots_expires_at", "platform_health_snapshots", ["expires_at"])
    op.create_index("ix_platform_health_status_expires", "platform_health_snapshots", ["status", "expires_at"])


def downgrade() -> None:
    op.drop_table("platform_health_snapshots")
