"""add OpsPilot first-seen time for cloud resources

Revision ID: 0044_cloud_resource_first_seen
Revises: 0043_k8s_export_queue_control
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0044_cloud_resource_first_seen"
down_revision: Union[str, None] = "0043_k8s_export_queue_control"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cloud_resources",
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_cloud_resources_first_seen_at", "cloud_resources", ["first_seen_at"])


def downgrade() -> None:
    op.drop_index("ix_cloud_resources_first_seen_at", table_name="cloud_resources")
    op.drop_column("cloud_resources", "first_seen_at")
