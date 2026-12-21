"""Add Windows system management support

Revision ID: 0008_add_windows_management
Revises: 0007_add_audit_and_changes
Create Date: 2026-07-01 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_add_windows_management"
down_revision: Union[str, None] = "0007_add_audit_and_changes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add os_type field to cloud_resources
    op.add_column("cloud_resources", sa.Column("os_type", sa.String(32), nullable=True, default="linux"))
    op.create_index("ix_cloud_resources_os_type", "cloud_resources", ["os_type"])

    # Extend ops_host_credentials to support Windows
    op.add_column("ops_host_credentials", sa.Column("protocol", sa.String(32), nullable=False, server_default="ssh"))
    op.add_column("ops_host_credentials", sa.Column("domain", sa.String(255), nullable=True))
    op.add_column("ops_host_credentials", sa.Column("port", sa.Integer(), nullable=True, default=None))

    # Windows management configuration table
    op.create_table(
        "ops_windows_management",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("credential_id", sa.Integer(), sa.ForeignKey("ops_host_credentials.id", ondelete="CASCADE"), nullable=False),
        sa.Column("management_type", sa.String(32), nullable=False, default="winrm"),  # winrm, rdp, wmi
        sa.Column("winrm_port", sa.Integer(), nullable=True, default=5985),
        sa.Column("rdp_port", sa.Integer(), nullable=True, default=3389),
        sa.Column("enable_encryption", sa.Boolean(), nullable=False, default=True),
        sa.Column("auth_method", sa.String(32), nullable=False, default="basic"),  # basic, kerberos, certificate
        sa.Column("kerberos_realm", sa.String(255), nullable=True),
        sa.Column("certificate_thumbprint", sa.String(255), nullable=True),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_tested_status", sa.String(32), nullable=True),  # success, failed
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ops_windows_resource_id", "ops_windows_management", ["resource_id"])
    op.create_index("ix_ops_windows_credential_id", "ops_windows_management", ["credential_id"])
    op.create_unique_constraint("uq_ops_windows_resource_credential", "ops_windows_management", ["resource_id", "credential_id"])

    # Windows command execution logs (separate from Linux)
    op.create_table(
        "ops_windows_command_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("command", sa.Text(), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("execution_time_ms", sa.Integer(), nullable=True),
        sa.Column("risk_level", sa.String(32), nullable=False, default="normal"),  # low, normal, high, critical
        sa.Column("risk_reason", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ops_windows_command_user_id", "ops_windows_command_logs", ["user_id"])
    op.create_index("ix_ops_windows_command_resource_id", "ops_windows_command_logs", ["resource_id"])
    op.create_index("ix_ops_windows_command_risk_level", "ops_windows_command_logs", ["risk_level"])
    op.create_index("ix_ops_windows_command_created_at", "ops_windows_command_logs", ["created_at"])

    # Windows file operations audit logs
    op.create_table(
        "ops_windows_file_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("operation", sa.String(64), nullable=False),  # read, write, delete, rename, etc.
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("target_path", sa.Text(), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("result", sa.String(32), nullable=False, default="success"),  # success, failed
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ops_windows_file_user_id", "ops_windows_file_audit_logs", ["user_id"])
    op.create_index("ix_ops_windows_file_resource_id", "ops_windows_file_audit_logs", ["resource_id"])
    op.create_index("ix_ops_windows_file_operation", "ops_windows_file_audit_logs", ["operation"])
    op.create_index("ix_ops_windows_file_created_at", "ops_windows_file_audit_logs", ["created_at"])

    # Windows service management logs
    op.create_table(
        "ops_windows_service_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("service_name", sa.String(255), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),  # start, stop, restart, install, uninstall
        sa.Column("previous_state", sa.String(32), nullable=True),  # Running, Stopped, etc.
        sa.Column("new_state", sa.String(32), nullable=True),
        sa.Column("result", sa.String(32), nullable=False, default="success"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ops_windows_service_resource_id", "ops_windows_service_logs", ["resource_id"])
    op.create_index("ix_ops_windows_service_user_id", "ops_windows_service_logs", ["user_id"])
    op.create_index("ix_ops_windows_service_service_name", "ops_windows_service_logs", ["service_name"])
    op.create_index("ix_ops_windows_service_created_at", "ops_windows_service_logs", ["created_at"])


def downgrade() -> None:
    # Drop Windows service logs
    op.drop_index("ix_ops_windows_service_created_at", table_name="ops_windows_service_logs")
    op.drop_index("ix_ops_windows_service_service_name", table_name="ops_windows_service_logs")
    op.drop_index("ix_ops_windows_service_user_id", table_name="ops_windows_service_logs")
    op.drop_index("ix_ops_windows_service_resource_id", table_name="ops_windows_service_logs")
    op.drop_table("ops_windows_service_logs")

    # Drop Windows file audit logs
    op.drop_index("ix_ops_windows_file_created_at", table_name="ops_windows_file_audit_logs")
    op.drop_index("ix_ops_windows_file_operation", table_name="ops_windows_file_audit_logs")
    op.drop_index("ix_ops_windows_file_resource_id", table_name="ops_windows_file_audit_logs")
    op.drop_index("ix_ops_windows_file_user_id", table_name="ops_windows_file_audit_logs")
    op.drop_table("ops_windows_file_audit_logs")

    # Drop Windows command logs
    op.drop_index("ix_ops_windows_command_created_at", table_name="ops_windows_command_logs")
    op.drop_index("ix_ops_windows_command_risk_level", table_name="ops_windows_command_logs")
    op.drop_index("ix_ops_windows_command_resource_id", table_name="ops_windows_command_logs")
    op.drop_index("ix_ops_windows_command_user_id", table_name="ops_windows_command_logs")
    op.drop_table("ops_windows_command_logs")

    # Drop Windows management
    op.drop_constraint("uq_ops_windows_resource_credential", table_name="ops_windows_management", type_="unique")
    op.drop_index("ix_ops_windows_credential_id", table_name="ops_windows_management")
    op.drop_index("ix_ops_windows_resource_id", table_name="ops_windows_management")
    op.drop_table("ops_windows_management")

    # Remove columns from ops_host_credentials
    op.drop_column("ops_host_credentials", "port")
    op.drop_column("ops_host_credentials", "domain")
    op.drop_column("ops_host_credentials", "protocol")

    # Remove os_type from cloud_resources
    op.drop_index("ix_cloud_resources_os_type", table_name="cloud_resources")
    op.drop_column("cloud_resources", "os_type")
