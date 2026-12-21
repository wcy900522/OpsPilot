"""Add user profile columns

Revision ID: 0017_add_user_profile_columns
Revises: 0016_application_monitoring
Create Date: 2026-07-02 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0017_add_user_profile_columns"
down_revision: Union[str, None] = "0016_application_monitoring"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table_name: str) -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return {column["name"] for column in inspector.get_columns(table_name)}


def _indexes(table_name: str) -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return {index["name"] for index in inspector.get_indexes(table_name)}


def upgrade() -> None:
    columns = _columns("users")
    if "full_name" not in columns:
        op.add_column("users", sa.Column("full_name", sa.String(128), nullable=True))
    if "email" not in columns:
        op.add_column("users", sa.Column("email", sa.String(255), nullable=True))

    if "ix_users_email" not in _indexes("users"):
        op.create_index("ix_users_email", "users", ["email"])


def downgrade() -> None:
    columns = _columns("users")
    indexes = _indexes("users")
    if "ix_users_email" in indexes:
        op.drop_index("ix_users_email", table_name="users")
    if "email" in columns:
        op.drop_column("users", "email")
    if "full_name" in columns:
        op.drop_column("users", "full_name")
