"""Add applications, environments, and application_resources tables

Revision ID: 0002_add_applications
Revises: 0001_initial
Create Date: 2026-06-29 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_add_applications"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # applications table
    op.create_table(
        "applications",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("code", sa.String(128), nullable=False, unique=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("department", sa.String(128), nullable=True),
        sa.Column("git_repo", sa.String(255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_applications_name", "applications", ["name"])
    op.create_index("ix_applications_code", "applications", ["code"])
    op.create_index("ix_applications_owner_id", "applications", ["owner_id"])

    # environments table
    op.create_table(
        "environments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("env_type", sa.String(32), nullable=True),  # DEV, TEST, UAT, PRE, PROD, CUSTOM
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("application_id", "name", name="uq_app_env_name"),
    )
    op.create_index("ix_environments_application_id", "environments", ["application_id"])

    # application_resources table (associating apps/envs with cloud resources)
    op.create_table(
        "application_resources",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(32), nullable=True),  # compute, database, storage, network, etc.
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("environment_id", "resource_id", name="uq_env_resource"),
    )
    op.create_index("ix_application_resources_environment_id", "application_resources", ["environment_id"])
    op.create_index("ix_application_resources_resource_id", "application_resources", ["resource_id"])


def downgrade() -> None:
    op.drop_index("ix_application_resources_resource_id", table_name="application_resources")
    op.drop_index("ix_application_resources_environment_id", table_name="application_resources")
    op.drop_table("application_resources")

    op.drop_index("ix_environments_application_id", table_name="environments")
    op.drop_table("environments")

    op.drop_index("ix_applications_owner_id", table_name="applications")
    op.drop_index("ix_applications_code", table_name="applications")
    op.drop_index("ix_applications_name", table_name="applications")
    op.drop_table("applications")
