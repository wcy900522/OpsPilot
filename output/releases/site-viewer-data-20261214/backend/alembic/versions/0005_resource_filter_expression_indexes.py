"""Index case-insensitive resource type filters without rewriting inventory.

Revision ID: 0005_resource_filter_idx
Revises: 0004_user_must_change_password
"""
from alembic import op
import sqlalchemy as sa


revision = "0005_resource_filter_idx"
down_revision = "0004_user_must_change_password"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_resource_cloud_type_lower",
        "cloud_resources",
        [sa.text("lower(cloud_type)")],
    )
    op.create_index(
        "ix_resource_type_upper",
        "cloud_resources",
        [sa.text("upper(resource_type)")],
    )


def downgrade() -> None:
    op.drop_index("ix_resource_type_upper", table_name="cloud_resources")
    op.drop_index("ix_resource_cloud_type_lower", table_name="cloud_resources")
