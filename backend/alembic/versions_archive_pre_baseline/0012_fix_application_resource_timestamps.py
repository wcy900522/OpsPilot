"""Add missing updated_at column to application_resources.

Revision ID: 0012_app_res_updated_at
Revises: 0011_upgrade_application_center
Create Date: 2026-07-02 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012_app_res_updated_at"
down_revision: Union[str, None] = "0011_upgrade_application_center"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(table_name: str, column_name: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if table_name not in inspector.get_table_names():
        return False
    return any(c["name"] == column_name for c in inspector.get_columns(table_name))


def upgrade() -> None:
    if not _column_exists("application_resources", "updated_at"):
        op.add_column(
            "application_resources",
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
        )


def downgrade() -> None:
    if _column_exists("application_resources", "updated_at"):
        op.drop_column("application_resources", "updated_at")
