"""Add indexes for 10k resource scale

Revision ID: 0019_resource_10k_perf
Revises: 0018_add_ops_recording_indexes
Create Date: 2026-07-06 00:00:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0019_resource_10k_perf"
down_revision: Union[str, None] = "0018_add_ops_recording_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # Resource list filters sort by sync_time and search by contains keyword.
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_resource_filter_sync_time
        ON cloud_resources (cloud_type, resource_type, status, sync_time DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_resource_account_type_sync_time
        ON cloud_resources (account_id, resource_type, sync_time DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_resource_region_status_sync_time
        ON cloud_resources (region, status, sync_time DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_resource_instance_name_trgm
        ON cloud_resources USING gin (instance_name gin_trgm_ops)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_resource_instance_id_trgm
        ON cloud_resources USING gin (instance_id gin_trgm_ops)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_resource_public_ip_trgm
        ON cloud_resources USING gin (public_ip gin_trgm_ops)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_resource_private_ip_trgm
        ON cloud_resources USING gin (private_ip gin_trgm_ops)
        """
    )

    # Audit pages commonly filter by user/resource/risk and sort by time.
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_ops_command_user_created
        ON ops_command_logs (user_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_ops_command_resource_created
        ON ops_command_logs (resource_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_ops_command_risk_created
        ON ops_command_logs (risk_level, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_ops_login_user_login_at
        ON ops_login_logs (user_id, login_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_ops_login_resource_login_at
        ON ops_login_logs (resource_id, login_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_ops_login_status_login_at
        ON ops_login_logs (status, login_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_operation_logs_user_created
        ON operation_logs (username, created_at DESC)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_operation_logs_user_created")
    op.execute("DROP INDEX IF EXISTS ix_ops_login_status_login_at")
    op.execute("DROP INDEX IF EXISTS ix_ops_login_resource_login_at")
    op.execute("DROP INDEX IF EXISTS ix_ops_login_user_login_at")
    op.execute("DROP INDEX IF EXISTS ix_ops_command_risk_created")
    op.execute("DROP INDEX IF EXISTS ix_ops_command_resource_created")
    op.execute("DROP INDEX IF EXISTS ix_ops_command_user_created")
    op.execute("DROP INDEX IF EXISTS ix_resource_private_ip_trgm")
    op.execute("DROP INDEX IF EXISTS ix_resource_public_ip_trgm")
    op.execute("DROP INDEX IF EXISTS ix_resource_instance_id_trgm")
    op.execute("DROP INDEX IF EXISTS ix_resource_instance_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_resource_region_status_sync_time")
    op.execute("DROP INDEX IF EXISTS ix_resource_account_type_sync_time")
    op.execute("DROP INDEX IF EXISTS ix_resource_filter_sync_time")
