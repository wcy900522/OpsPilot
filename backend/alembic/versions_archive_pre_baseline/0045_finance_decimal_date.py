"""use fixed precision finance amounts and typed bill dates

Revision ID: 0045_finance_decimal_date
Revises: 0044_cloud_resource_first_seen
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0045_finance_decimal_date"
down_revision: Union[str, None] = "0044_cloud_resource_first_seen"
branch_labels = None
depends_on = None


MONEY_COLUMNS = {
    "cloud_cost_line_items": [
        "amount", "original_amount", "payable_amount", "paid_amount",
        "discount_amount", "coupon_amount", "refund_amount", "arrears_amount",
    ],
    "cloud_bill_snapshots": ["total_amount"],
    "finops_allocation_runs": ["total_amount", "allocated_amount", "unallocated_amount"],
    "finops_allocation_results": ["amount"],
    "finops_budgets": ["amount"],
    "finops_recommendations": ["estimated_monthly_saving", "verified_saving"],
}

RATIO_COLUMNS = {
    "application_resource_bindings": ["allocation_ratio"],
    "cost_allocation_rules": ["allocation_ratio"],
    "finops_budgets": ["alert_threshold"],
}


def upgrade() -> None:
    # Refuse unknown non-empty date formats rather than silently replacing
    # finance evidence with NULL. Current accepted inputs are ISO date/time and
    # 10/13-digit Unix timestamps.
    op.execute(sa.text("""
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM cloud_cost_line_items
            WHERE billing_date IS NOT NULL
              AND btrim(billing_date) <> ''
              AND billing_date !~ '^\\d{4}-\\d{2}-\\d{2}'
              AND billing_date !~ '^\\d{10}$'
              AND billing_date !~ '^\\d{13}$'
          ) THEN
            RAISE EXCEPTION 'cloud_cost_line_items contains unsupported billing_date values';
          END IF;
        END $$;
    """))

    op.alter_column(
        "cloud_cost_line_items",
        "billing_date",
        existing_type=sa.String(32),
        type_=sa.Date(),
        existing_nullable=True,
        postgresql_using="""
          CASE
            WHEN billing_date IS NULL OR btrim(billing_date) = '' THEN NULL
            WHEN billing_date ~ '^\\d{4}-\\d{2}-\\d{2}' THEN substring(billing_date from 1 for 10)::date
            WHEN billing_date ~ '^\\d{10}$' THEN (to_timestamp(billing_date::bigint) AT TIME ZONE 'UTC')::date
            WHEN billing_date ~ '^\\d{13}$' THEN (to_timestamp(billing_date::bigint / 1000.0) AT TIME ZONE 'UTC')::date
          END
        """,
    )
    op.create_index("ix_cloud_cost_line_items_billing_date", "cloud_cost_line_items", ["billing_date"])

    for table, columns in MONEY_COLUMNS.items():
        for column in columns:
            op.alter_column(
                table,
                column,
                existing_type=sa.Float(),
                type_=sa.Numeric(30, 12),
                existing_nullable=column in {
                    "original_amount", "payable_amount", "paid_amount", "discount_amount",
                    "coupon_amount", "refund_amount", "arrears_amount", "verified_saving",
                },
                postgresql_using=f"round({column}::numeric, 12)",
            )

    for table, columns in RATIO_COLUMNS.items():
        for column in columns:
            op.alter_column(
                table,
                column,
                existing_type=sa.Float(),
                type_=sa.Numeric(12, 8),
                existing_nullable=False,
                postgresql_using=f"round({column}::numeric, 8)",
            )


def downgrade() -> None:
    for table, columns in RATIO_COLUMNS.items():
        for column in columns:
            op.alter_column(
                table,
                column,
                existing_type=sa.Numeric(12, 8),
                type_=sa.Float(),
                existing_nullable=False,
                postgresql_using=f"{column}::double precision",
            )

    for table, columns in MONEY_COLUMNS.items():
        for column in columns:
            op.alter_column(
                table,
                column,
                existing_type=sa.Numeric(30, 12),
                type_=sa.Float(),
                existing_nullable=column in {
                    "original_amount", "payable_amount", "paid_amount", "discount_amount",
                    "coupon_amount", "refund_amount", "arrears_amount", "verified_saving",
                },
                postgresql_using=f"{column}::double precision",
            )

    op.drop_index("ix_cloud_cost_line_items_billing_date", table_name="cloud_cost_line_items")
    op.alter_column(
        "cloud_cost_line_items",
        "billing_date",
        existing_type=sa.Date(),
        type_=sa.String(32),
        existing_nullable=True,
        postgresql_using="billing_date::text",
    )
