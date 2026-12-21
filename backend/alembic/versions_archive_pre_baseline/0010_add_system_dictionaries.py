"""Add system dictionaries

Revision ID: 0010_add_system_dictionaries
Revises: 0009_server_management_v1_1
Create Date: 2026-07-01 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_add_system_dictionaries"
down_revision: Union[str, None] = "0009_server_management_v1_1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "system_dictionaries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("description", sa.String(512), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("key", name="uq_system_dictionary_key"),
    )
    op.create_index("ix_system_dictionary_name", "system_dictionaries", ["name"])
    op.create_index("ix_system_dictionary_key", "system_dictionaries", ["key"])
    op.create_index("ix_system_dictionary_enabled", "system_dictionaries", ["enabled"])


def downgrade() -> None:
    op.drop_index("ix_system_dictionary_enabled", table_name="system_dictionaries")
    op.drop_index("ix_system_dictionary_key", table_name="system_dictionaries")
    op.drop_index("ix_system_dictionary_name", table_name="system_dictionaries")
    op.drop_table("system_dictionaries")
