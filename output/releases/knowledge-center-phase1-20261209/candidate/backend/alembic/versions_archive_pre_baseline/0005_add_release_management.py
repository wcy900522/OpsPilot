"""Add release management tables (release_strategies, release_processes, release_history)

Revision ID: 0005_add_release_management
Revises: 0004_add_ci_platforms
Create Date: 2026-06-29 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_add_release_management"
down_revision: Union[str, None] = "0004_add_ci_platforms"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # release_strategies table
    op.create_table(
        "release_strategies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("strategy_type", sa.String(32), nullable=False),  # normal, rolling, blue_green, canary, grayscale
        sa.Column("config", postgresql.JSONB(), nullable=True),  # strategy-specific config
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_release_strategies_name", "release_strategies", ["name"])
    op.create_index("ix_release_strategies_type", "release_strategies", ["strategy_type"])

    # release_processes table
    op.create_table(
        "release_processes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pipeline_id", sa.Integer(), sa.ForeignKey("pipelines.id", ondelete="SET NULL"), nullable=True),
        sa.Column("release_type", sa.String(32), nullable=True),  # code, image, host, k8s, helm, argocd
        sa.Column("strategy_id", sa.Integer(), sa.ForeignKey("release_strategies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),  # pending, executing, success, failed, cancelled
        sa.Column("approval_status", sa.String(32), nullable=False, server_default="pending"),  # pending, approved, rejected
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("release_notes", sa.Text(), nullable=True),
        sa.Column("build_number", sa.String(128), nullable=True),
        sa.Column("version", sa.String(64), nullable=True),
        sa.Column("branch", sa.String(128), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("config", postgresql.JSONB(), nullable=True),  # release-specific config
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_release_processes_application_id", "release_processes", ["application_id"])
    op.create_index("ix_release_processes_environment_id", "release_processes", ["environment_id"])
    op.create_index("ix_release_processes_pipeline_id", "release_processes", ["pipeline_id"])
    op.create_index("ix_release_processes_status", "release_processes", ["status"])
    op.create_index("ix_release_processes_approval_status", "release_processes", ["approval_status"])
    op.create_index("ix_release_processes_created_by", "release_processes", ["created_by"])

    # release_history table (audit trail for releases)
    op.create_table(
        "release_history",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("release_process_id", sa.Integer(), sa.ForeignKey("release_processes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),  # execute, approve, reject, cancel, rollback, log_update
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=True),  # action result status
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("details", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_release_history_release_process_id", "release_history", ["release_process_id"])
    op.create_index("ix_release_history_actor_id", "release_history", ["actor_id"])
    op.create_index("ix_release_history_action", "release_history", ["action"])


def downgrade() -> None:
    op.drop_index("ix_release_history_action", table_name="release_history")
    op.drop_index("ix_release_history_actor_id", table_name="release_history")
    op.drop_index("ix_release_history_release_process_id", table_name="release_history")
    op.drop_table("release_history")

    op.drop_index("ix_release_processes_created_by", table_name="release_processes")
    op.drop_index("ix_release_processes_approval_status", table_name="release_processes")
    op.drop_index("ix_release_processes_status", table_name="release_processes")
    op.drop_index("ix_release_processes_pipeline_id", table_name="release_processes")
    op.drop_index("ix_release_processes_environment_id", table_name="release_processes")
    op.drop_index("ix_release_processes_application_id", table_name="release_processes")
    op.drop_table("release_processes")

    op.drop_index("ix_release_strategies_type", table_name="release_strategies")
    op.drop_index("ix_release_strategies_name", table_name="release_strategies")
    op.drop_table("release_strategies")
