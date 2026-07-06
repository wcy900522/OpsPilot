"""Add application delivery controls.

Revision ID: 0014_app_delivery_controls
Revises: 0013_k8s_svc_ing
Create Date: 2026-07-02 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0014_app_delivery_controls"
down_revision: Union[str, None] = "0013_k8s_svc_ing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(table_name: str) -> bool:
    return table_name in sa.inspect(op.get_bind()).get_table_names()


def _column_exists(table_name: str, column_name: str) -> bool:
    if not _table_exists(table_name):
        return False
    return any(c["name"] == column_name for c in sa.inspect(op.get_bind()).get_columns(table_name))


def _index_exists(table_name: str, index_name: str) -> bool:
    if not _table_exists(table_name):
        return False
    return any(i["name"] == index_name for i in sa.inspect(op.get_bind()).get_indexes(table_name))


def _constraint_exists(table_name: str, constraint_name: str) -> bool:
    if not _table_exists(table_name):
        return False
    inspector = sa.inspect(op.get_bind())
    return any(c["name"] == constraint_name for c in inspector.get_unique_constraints(table_name))


def upgrade() -> None:
    if _table_exists("pipelines"):
        if not _column_exists("pipelines", "project_key"):
            op.add_column("pipelines", sa.Column("project_key", sa.String(255), nullable=True))
            op.execute("UPDATE pipelines SET project_key = pipeline_key WHERE project_key IS NULL")
            op.create_index("ix_pipelines_project_key", "pipelines", ["project_key"])
        if not _constraint_exists("pipelines", "uq_pipeline_platform_project_key"):
            op.create_unique_constraint(
                "uq_pipeline_platform_project_key",
                "pipelines",
                ["ci_platform_id", "project_key", "pipeline_key"],
            )

    if _table_exists("release_processes"):
        if not _column_exists("release_processes", "rollback_status"):
            op.add_column(
                "release_processes",
                sa.Column("rollback_status", sa.String(32), nullable=False, server_default="none"),
            )
            op.create_index("ix_release_processes_rollback_status", "release_processes", ["rollback_status"])
            op.alter_column("release_processes", "rollback_status", server_default=None)


def downgrade() -> None:
    if _table_exists("release_processes") and _column_exists("release_processes", "rollback_status"):
        if _index_exists("release_processes", "ix_release_processes_rollback_status"):
            op.drop_index("ix_release_processes_rollback_status", table_name="release_processes")
        op.drop_column("release_processes", "rollback_status")

    if _table_exists("pipelines"):
        if _constraint_exists("pipelines", "uq_pipeline_platform_project_key"):
            op.drop_constraint("uq_pipeline_platform_project_key", "pipelines", type_="unique")
        if _column_exists("pipelines", "project_key"):
            if _index_exists("pipelines", "ix_pipelines_project_key"):
                op.drop_index("ix_pipelines_project_key", table_name="pipelines")
            op.drop_column("pipelines", "project_key")
