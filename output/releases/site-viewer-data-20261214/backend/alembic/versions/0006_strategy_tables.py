"""Add the release strategy rule and history tables omitted by the baseline.

Revision ID: 0006_strategy_tables
Revises: 0005_resource_filter_idx

Some installations already have these tables because an old API startup ran
``create_all``. Preserve those rows and add only absent indexes.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0006_strategy_tables"
down_revision = "0005_resource_filter_idx"
branch_labels = None
depends_on = None


def _ensure_indexes(table_name: str, definitions: tuple[tuple[str, str], ...]) -> None:
    existing = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes(table_name)}
    for name, column in definitions:
        if name not in existing:
            op.create_index(name, table_name, [column])


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("strategy_rules"):
        op.create_table(
            "strategy_rules",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("strategy_id", sa.Integer(), sa.ForeignKey("release_strategies.id", ondelete="CASCADE"), nullable=False),
            sa.Column("rule_name", sa.String(128), nullable=False),
            sa.Column("rule_type", sa.String(32), nullable=False),
            sa.Column("condition", JSONB(), nullable=False),
            sa.Column("action", JSONB(), nullable=False),
            sa.Column("priority", sa.Integer(), nullable=False),
            sa.Column("is_enabled", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
    else:
        actual = {item["name"] for item in inspector.get_columns("strategy_rules")}
        expected = {"id", "strategy_id", "rule_name", "rule_type", "condition", "action", "priority", "is_enabled", "created_at", "updated_at"}
        if expected - actual:
            raise RuntimeError("Existing strategy_rules table has missing columns; repair schema before upgrading")
    _ensure_indexes("strategy_rules", (
        ("ix_strategy_rules_strategy_id", "strategy_id"),
        ("ix_strategy_rules_rule_type", "rule_type"),
        ("ix_strategy_rules_priority", "priority"),
        ("ix_strategy_rules_is_enabled", "is_enabled"),
    ))

    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("strategy_history"):
        op.create_table(
            "strategy_history",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("strategy_id", sa.Integer(), sa.ForeignKey("release_strategies.id", ondelete="CASCADE"), nullable=False),
            sa.Column("action", sa.String(32), nullable=False),
            sa.Column("old_config", JSONB(), nullable=True),
            sa.Column("new_config", JSONB(), nullable=True),
            sa.Column("operator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("result", sa.String(32), nullable=False),
            sa.Column("message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
    else:
        actual = {item["name"] for item in inspector.get_columns("strategy_history")}
        expected = {"id", "strategy_id", "action", "old_config", "new_config", "operator_id", "result", "message", "created_at"}
        if expected - actual:
            raise RuntimeError("Existing strategy_history table has missing columns; repair schema before upgrading")
    _ensure_indexes("strategy_history", (
        ("ix_strategy_history_strategy_id", "strategy_id"),
        ("ix_strategy_history_action", "action"),
        ("ix_strategy_history_operator_id", "operator_id"),
        ("ix_strategy_history_created_at", "created_at"),
    ))


def downgrade() -> None:
    raise RuntimeError("Strategy tables may predate this revision and contain data; downgrade requires an explicit data migration")
