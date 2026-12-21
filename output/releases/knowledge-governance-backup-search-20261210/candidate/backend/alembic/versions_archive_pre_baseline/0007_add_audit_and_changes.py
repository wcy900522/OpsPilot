"""Add audit and resource change tracking tables

Revision ID: 0007_add_audit_and_changes
Revises: 0006_add_k8s_management
Create Date: 2026-06-29 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_add_audit_and_changes"
down_revision: Union[str, None] = "0006_add_k8s_management"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # resource_changes table (track cloud resource changes)
    op.create_table(
        "resource_changes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("change_type", sa.String(32), nullable=False),  # created, updated, deleted
        sa.Column("old_data", postgresql.JSONB(), nullable=True),
        sa.Column("new_data", postgresql.JSONB(), nullable=True),
        sa.Column("changed_fields", postgresql.JSONB(), nullable=True),  # array of changed field names
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_resource_changes_resource_id", "resource_changes", ["resource_id"])
    op.create_index("ix_resource_changes_change_type", "resource_changes", ["change_type"])
    op.create_index("ix_resource_changes_created_at", "resource_changes", ["created_at"])

    # audit_logs table (extended operation audit)
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("operation_type", sa.String(32), nullable=False),  # create, read, update, delete, execute, approve
        sa.Column("resource_type", sa.String(128), nullable=True),  # application, pipeline, release, cluster, etc.
        sa.Column("resource_id", sa.Integer(), nullable=True),
        sa.Column("resource_name", sa.String(255), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),  # success, failure
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(512), nullable=True),
        sa.Column("details", postgresql.JSONB(), nullable=True),  # additional context
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_operation_type", "audit_logs", ["operation_type"])
    op.create_index("ix_audit_logs_resource_type", "audit_logs", ["resource_type"])
    op.create_index("ix_audit_logs_status", "audit_logs", ["status"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_status", table_name="audit_logs")
    op.drop_index("ix_audit_logs_resource_type", table_name="audit_logs")
    op.drop_index("ix_audit_logs_operation_type", table_name="audit_logs")
    op.drop_index("ix_audit_logs_user_id", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_resource_changes_created_at", table_name="resource_changes")
    op.drop_index("ix_resource_changes_change_type", table_name="resource_changes")
    op.drop_index("ix_resource_changes_resource_id", table_name="resource_changes")
    op.drop_table("resource_changes")
