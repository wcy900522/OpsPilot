"""add CMDB sync safety state and active-task lock

Revision ID: 0024_cmdb_sync_safety
Revises: 0023_cloud_provider_config
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0024_cmdb_sync_safety"
down_revision: Union[str, None] = "0023_cloud_provider_config"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cloud_resources",
        sa.Column("inventory_state", sa.String(16), nullable=False, server_default="active"),
    )
    op.add_column(
        "cloud_resources",
        sa.Column("missing_since", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_cloud_resources_inventory_state", "cloud_resources", ["inventory_state"])
    # Older releases allowed multiple running rows for one account. Retain the
    # newest active row and close older duplicates before adding the lock.
    op.execute(sa.text("""
        WITH ranked AS (
            SELECT id,
                   ROW_NUMBER() OVER (PARTITION BY account_id ORDER BY id DESC) AS row_number
            FROM sync_tasks
            WHERE status IN ('queued', 'running')
        )
        UPDATE sync_tasks
        SET status = 'failed',
            error_message = '升级时关闭重复的活动同步任务',
            end_time = COALESCE(end_time, CURRENT_TIMESTAMP)
        WHERE id IN (SELECT id FROM ranked WHERE row_number > 1)
    """))
    op.create_index(
        "uq_sync_task_account_active",
        "sync_tasks",
        ["account_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_index("uq_sync_task_account_active", table_name="sync_tasks")
    op.drop_index("ix_cloud_resources_inventory_state", table_name="cloud_resources")
    op.drop_column("cloud_resources", "missing_since")
    op.drop_column("cloud_resources", "inventory_state")
