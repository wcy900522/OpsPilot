"""add normalized resource-level cloud bill line items

Revision ID: 0026_cost_line_items
Revises: 0025_finops_foundation
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0026_cost_line_items"
down_revision: Union[str, None] = "0025_finops_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cloud_cost_line_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cloud_type", sa.String(32), nullable=False),
        sa.Column("billing_cycle", sa.String(16), nullable=False),
        sa.Column("provider_bill_id", sa.String(256), nullable=False),
        sa.Column("cloud_resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL")),
        sa.Column("resource_identifier", sa.String(256)),
        sa.Column("product_name", sa.String(128), nullable=False),
        sa.Column("region", sa.String(64)),
        sa.Column("billing_date", sa.String(32)),
        sa.Column("amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("payable_amount", sa.Float()),
        sa.Column("paid_amount", sa.Float()),
        sa.Column("discount_amount", sa.Float()),
        sa.Column("currency", sa.String(16), nullable=False, server_default="CNY"),
        sa.Column("raw_data", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("account_id", "billing_cycle", "provider_bill_id", name="uq_cost_line_item_provider_bill"),
    )
    for name, columns in (
        ("ix_cloud_cost_line_items_account_id", ["account_id"]),
        ("ix_cloud_cost_line_items_cloud_type", ["cloud_type"]),
        ("ix_cloud_cost_line_items_billing_cycle", ["billing_cycle"]),
        ("ix_cloud_cost_line_items_cloud_resource_id", ["cloud_resource_id"]),
        ("ix_cloud_cost_line_items_resource_identifier", ["resource_identifier"]),
        ("ix_cost_line_item_cycle_resource", ["billing_cycle", "cloud_resource_id"]),
        ("ix_cost_line_item_cycle_unmatched", ["billing_cycle", "cloud_resource_id", "resource_identifier"]),
    ):
        op.create_index(name, "cloud_cost_line_items", columns)


def downgrade() -> None:
    op.drop_table("cloud_cost_line_items")
