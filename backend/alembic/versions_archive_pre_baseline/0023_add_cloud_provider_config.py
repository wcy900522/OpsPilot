"""add cloud provider configuration

Revision ID: 0023_cloud_provider_config
Revises: 0022_cloud_resource_center
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0023_cloud_provider_config"
down_revision: Union[str, None] = "0022_cloud_resource_center"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("cloud_accounts")}
    if "provider_config" not in columns:
        op.add_column(
            "cloud_accounts",
            sa.Column("provider_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        )


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("cloud_accounts")}
    if "provider_config" in columns:
        op.drop_column("cloud_accounts", "provider_config")
