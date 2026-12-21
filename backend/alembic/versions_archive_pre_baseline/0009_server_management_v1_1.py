"""Upgrade operations center for unified server management V1.1

Revision ID: 0009_server_management_v1_1
Revises: 0008_add_windows_management
Create Date: 2026-07-01 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_server_management_v1_1"
down_revision: Union[str, None] = "0008_add_windows_management"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add custom port fields to OpsHostCredential for SSH and RDP
    op.add_column(
        "ops_host_credentials",
        sa.Column("ssh_port", sa.Integer(), nullable=True, default=22),
    )
    op.add_column(
        "ops_host_credentials",
        sa.Column("rdp_port", sa.Integer(), nullable=True, default=3389),
    )

    # Ensure os_type field exists in cloud_resources (might already exist from 0008)
    # Check if column already exists before adding
    inspector = op.get_context().bind.inspector
    if "os_type" not in [col["name"] for col in inspector.get_columns("cloud_resources")]:
        op.add_column("cloud_resources", sa.Column("os_type", sa.String(32), nullable=True, default="linux"))
        op.create_index("ix_cloud_resources_os_type", "cloud_resources", ["os_type"])

    # Create unified session table for both SSH and RDP
    op.create_table(
        "ops_sessions_unified",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(64), unique=True, nullable=False, index=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("credential_id", sa.Integer(), sa.ForeignKey("ops_host_credentials.id", ondelete="SET NULL"), nullable=True),
        sa.Column("session_type", sa.String(32), nullable=False),  # ssh, rdp
        sa.Column("protocol", sa.String(32), nullable=False, default="ssh"),  # ssh, rdp, winrm
        sa.Column("status", sa.String(32), nullable=False, default="online"),  # online, offline, suspended
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, default=0),
        sa.Column("terminal_rows", sa.Integer(), nullable=True),
        sa.Column("terminal_cols", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ops_sessions_unified_user_id", "ops_sessions_unified", ["user_id"])
    op.create_index("ix_ops_sessions_unified_resource_id", "ops_sessions_unified", ["resource_id"])
    op.create_index("ix_ops_sessions_unified_session_type", "ops_sessions_unified", ["session_type"])
    op.create_index("ix_ops_sessions_unified_status", "ops_sessions_unified", ["status"])
    op.create_index("ix_ops_sessions_unified_started_at", "ops_sessions_unified", ["started_at"])

    # Create unified command audit for both SSH and system commands
    op.create_table(
        "ops_command_audit_unified",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("ops_sessions_unified.id", ondelete="CASCADE"), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_type", sa.String(32), nullable=False),  # shell, powershell, etc.
        sa.Column("command", sa.Text(), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("execution_time_ms", sa.Integer(), nullable=True),
        sa.Column("risk_level", sa.String(32), nullable=False, default="normal"),  # low, normal, high, critical
        sa.Column("risk_reason", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ops_command_audit_unified_user_id", "ops_command_audit_unified", ["user_id"])
    op.create_index("ix_ops_command_audit_unified_resource_id", "ops_command_audit_unified", ["resource_id"])
    op.create_index("ix_ops_command_audit_unified_risk_level", "ops_command_audit_unified", ["risk_level"])
    op.create_index("ix_ops_command_audit_unified_created_at", "ops_command_audit_unified", ["created_at"])


def downgrade() -> None:
    # Drop unified command audit
    op.drop_index("ix_ops_command_audit_unified_created_at", table_name="ops_command_audit_unified")
    op.drop_index("ix_ops_command_audit_unified_risk_level", table_name="ops_command_audit_unified")
    op.drop_index("ix_ops_command_audit_unified_resource_id", table_name="ops_command_audit_unified")
    op.drop_index("ix_ops_command_audit_unified_user_id", table_name="ops_command_audit_unified")
    op.drop_table("ops_command_audit_unified")

    # Drop unified sessions
    op.drop_index("ix_ops_sessions_unified_started_at", table_name="ops_sessions_unified")
    op.drop_index("ix_ops_sessions_unified_status", table_name="ops_sessions_unified")
    op.drop_index("ix_ops_sessions_unified_session_type", table_name="ops_sessions_unified")
    op.drop_index("ix_ops_sessions_unified_resource_id", table_name="ops_sessions_unified")
    op.drop_index("ix_ops_sessions_unified_user_id", table_name="ops_sessions_unified")
    op.drop_table("ops_sessions_unified")

    # Drop custom port fields
    op.drop_column("ops_host_credentials", "rdp_port")
    op.drop_column("ops_host_credentials", "ssh_port")

    # Drop os_type if it was added in this migration
    # Note: we don't drop it here since it might be used by other migrations
