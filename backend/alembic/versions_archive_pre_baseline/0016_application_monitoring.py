"""Add application monitoring integrations.

Revision ID: 0016_application_monitoring
Revises: 0015_k8s_namespaces
Create Date: 2026-07-02 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_application_monitoring"
down_revision: Union[str, None] = "0015_k8s_namespaces"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(table_name: str) -> bool:
    return table_name in sa.inspect(op.get_bind()).get_table_names()


def _index_exists(table_name: str, index_name: str) -> bool:
    if not _table_exists(table_name):
        return False
    return any(i["name"] == index_name for i in sa.inspect(op.get_bind()).get_indexes(table_name))


def upgrade() -> None:
    if not _table_exists("application_monitoring_integrations"):
        op.create_table(
            "application_monitoring_integrations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
            sa.Column("provider_type", sa.String(32), nullable=False),
            sa.Column("name", sa.String(128), nullable=False),
            sa.Column("base_url", sa.String(512), nullable=False),
            sa.Column("api_token", sa.Text(), nullable=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),
            sa.Column("config", postgresql.JSONB(), nullable=True),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.UniqueConstraint("application_id", "provider_type", "name", name="uq_app_monitoring_provider_name"),
        )
        op.create_index("ix_app_monitoring_application_id", "application_monitoring_integrations", ["application_id"])
        op.create_index("ix_app_monitoring_provider_type", "application_monitoring_integrations", ["provider_type"])
        op.create_index("ix_app_monitoring_name", "application_monitoring_integrations", ["name"])
        op.create_index("ix_app_monitoring_status", "application_monitoring_integrations", ["status"])


def downgrade() -> None:
    if _table_exists("application_monitoring_integrations"):
        for index_name in [
            "ix_app_monitoring_status",
            "ix_app_monitoring_name",
            "ix_app_monitoring_provider_type",
            "ix_app_monitoring_application_id",
        ]:
            if _index_exists("application_monitoring_integrations", index_name):
                op.drop_index(index_name, table_name="application_monitoring_integrations")
        op.drop_table("application_monitoring_integrations")
