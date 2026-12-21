"""Add CI/CD platform tables (ci_platforms, pipelines)

Revision ID: 0004_add_ci_platforms
Revises: 0003_add_rbac
Create Date: 2026-06-29 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_add_ci_platforms"
down_revision: Union[str, None] = "0003_add_rbac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ci_platforms table
    op.create_table(
        "ci_platforms",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("platform_type", sa.String(32), nullable=False),  # jenkins, gitlab_ci, github_actions
        sa.Column("base_url", sa.String(255), nullable=False),
        sa.Column("api_token", sa.Text(), nullable=False),  # encrypted
        sa.Column("webhook_secret", sa.Text(), nullable=True),  # for github/gitlab
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ci_platforms_name", "ci_platforms", ["name"])
    op.create_index("ix_ci_platforms_type", "ci_platforms", ["platform_type"])

    # pipelines table
    op.create_table(
        "pipelines",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=True),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("ci_platform_id", sa.Integer(), sa.ForeignKey("ci_platforms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("pipeline_key", sa.String(255), nullable=False),  # jenkins job name, gitlab project path, github workflow
        sa.Column("default_branch", sa.String(128), nullable=False, server_default="main"),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("last_build_number", sa.String(128), nullable=True),
        sa.Column("last_build_status", sa.String(32), nullable=True),  # success, failure, running, etc.
        sa.Column("last_build_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_pipelines_application_id", "pipelines", ["application_id"])
    op.create_index("ix_pipelines_environment_id", "pipelines", ["environment_id"])
    op.create_index("ix_pipelines_ci_platform_id", "pipelines", ["ci_platform_id"])
    op.create_index("ix_pipelines_name", "pipelines", ["name"])

    # pipeline_builds table (build history)
    op.create_table(
        "pipeline_builds",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("pipeline_id", sa.Integer(), sa.ForeignKey("pipelines.id", ondelete="CASCADE"), nullable=False),
        sa.Column("build_number", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),  # success, failure, running, cancelled
        sa.Column("branch", sa.String(128), nullable=True),
        sa.Column("commit_sha", sa.String(128), nullable=True),
        sa.Column("commit_message", sa.Text(), nullable=True),
        sa.Column("triggered_by", sa.String(128), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("log_url", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("pipeline_id", "build_number", name="uq_pipeline_build_number"),
    )
    op.create_index("ix_pipeline_builds_pipeline_id", "pipeline_builds", ["pipeline_id"])
    op.create_index("ix_pipeline_builds_status", "pipeline_builds", ["status"])
    op.create_index("ix_pipeline_builds_branch", "pipeline_builds", ["branch"])


def downgrade() -> None:
    op.drop_index("ix_pipeline_builds_branch", table_name="pipeline_builds")
    op.drop_index("ix_pipeline_builds_status", table_name="pipeline_builds")
    op.drop_index("ix_pipeline_builds_pipeline_id", table_name="pipeline_builds")
    op.drop_table("pipeline_builds")

    op.drop_index("ix_pipelines_name", table_name="pipelines")
    op.drop_index("ix_pipelines_ci_platform_id", table_name="pipelines")
    op.drop_index("ix_pipelines_environment_id", table_name="pipelines")
    op.drop_index("ix_pipelines_application_id", table_name="pipelines")
    op.drop_table("pipelines")

    op.drop_index("ix_ci_platforms_type", table_name="ci_platforms")
    op.drop_index("ix_ci_platforms_name", table_name="ci_platforms")
    op.drop_table("ci_platforms")
