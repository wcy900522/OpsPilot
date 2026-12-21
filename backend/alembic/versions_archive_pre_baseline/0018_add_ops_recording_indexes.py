"""Add indexes for operations recording playback

Revision ID: 0018_add_ops_recording_indexes
Revises: 0017_add_user_profile_columns
Create Date: 2026-07-03 00:00:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0018_add_ops_recording_indexes"
down_revision: Union[str, None] = "0017_add_user_profile_columns"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_ops_session_created_at",
        "ops_sessions",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_ops_command_session_created",
        "ops_command_logs",
        ["session_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_ops_session_record_session_event",
        "ops_session_records",
        ["session_id", "event_time", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ops_session_record_session_event", table_name="ops_session_records")
    op.drop_index("ix_ops_command_session_created", table_name="ops_command_logs")
    op.drop_index("ix_ops_session_created_at", table_name="ops_sessions")
