"""use fixed precision for product-level cloud costs

Revision ID: 0046_product_cost_decimal
Revises: 0045_finance_decimal_date
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0046_product_cost_decimal"
down_revision: Union[str, None] = "0045_finance_decimal_date"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "cloud_resource_cost",
        "amount",
        existing_type=sa.Float(),
        type_=sa.Numeric(30, 12),
        existing_nullable=False,
        postgresql_using="round(amount::numeric, 12)",
    )


def downgrade() -> None:
    op.alter_column(
        "cloud_resource_cost",
        "amount",
        existing_type=sa.Numeric(30, 12),
        type_=sa.Float(),
        existing_nullable=False,
        postgresql_using="amount::double precision",
    )
