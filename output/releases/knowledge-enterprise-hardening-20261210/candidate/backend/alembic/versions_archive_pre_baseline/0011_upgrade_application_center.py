"""Upgrade Application Center production schema.

Revision ID: 0011_upgrade_application_center
Revises: 0010_add_system_dictionaries
Create Date: 2026-07-02 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_upgrade_application_center"
down_revision: Union[str, None] = "0010_add_system_dictionaries"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(table_name: str) -> bool:
    bind = op.get_bind()
    return table_name in sa.inspect(bind).get_table_names()


def _column_exists(table_name: str, column_name: str) -> bool:
    bind = op.get_bind()
    if not _table_exists(table_name):
        return False
    columns = sa.inspect(bind).get_columns(table_name)
    return any(c["name"] == column_name for c in columns)


def _index_exists(table_name: str, index_name: str) -> bool:
    bind = op.get_bind()
    if not _table_exists(table_name):
        return False
    indexes = sa.inspect(bind).get_indexes(table_name)
    return any(i["name"] == index_name for i in indexes)


def upgrade() -> None:
    if _table_exists("applications"):
        if not _column_exists("applications", "business_line"):
            op.add_column("applications", sa.Column("business_line", sa.String(128), nullable=True))
            op.create_index("ix_applications_business_line", "applications", ["business_line"])
        if not _column_exists("applications", "access_url"):
            op.add_column("applications", sa.Column("access_url", sa.String(512), nullable=True))
        if not _column_exists("applications", "service_type"):
            op.add_column("applications", sa.Column("service_type", sa.String(64), nullable=True))
        if not _column_exists("applications", "level"):
            op.add_column("applications", sa.Column("level", sa.String(32), nullable=True))
        if not _column_exists("applications", "tags"):
            op.add_column("applications", sa.Column("tags", postgresql.JSONB(), nullable=True))

    if _table_exists("environments"):
        if not _column_exists("environments", "status"):
            op.add_column("environments", sa.Column("status", sa.String(32), nullable=False, server_default="active"))
            op.create_index("ix_environments_status", "environments", ["status"])
        if not _column_exists("environments", "sort_order"):
            op.add_column("environments", sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"))

    if _table_exists("application_resources"):
        if not _column_exists("application_resources", "target_type"):
            op.add_column(
                "application_resources",
                sa.Column("target_type", sa.String(32), nullable=False, server_default="cloud_resource"),
            )
            op.create_index("ix_application_resources_target_type", "application_resources", ["target_type"])
        if not _column_exists("application_resources", "k8s_cluster_id"):
            op.add_column("application_resources", sa.Column("k8s_cluster_id", sa.Integer(), nullable=True))
            op.create_index("ix_application_resources_k8s_cluster_id", "application_resources", ["k8s_cluster_id"])
            op.create_foreign_key(
                "fk_application_resources_k8s_cluster_id",
                "application_resources",
                "k8s_clusters",
                ["k8s_cluster_id"],
                ["id"],
                ondelete="CASCADE",
            )
        if not _column_exists("application_resources", "k8s_deployment_id"):
            op.add_column("application_resources", sa.Column("k8s_deployment_id", sa.Integer(), nullable=True))
            op.create_index("ix_application_resources_k8s_deployment_id", "application_resources", ["k8s_deployment_id"])
            op.create_foreign_key(
                "fk_application_resources_k8s_deployment_id",
                "application_resources",
                "k8s_deployments",
                ["k8s_deployment_id"],
                ["id"],
                ondelete="CASCADE",
            )
        if not _column_exists("application_resources", "namespace"):
            op.add_column("application_resources", sa.Column("namespace", sa.String(128), nullable=True))
        op.alter_column("application_resources", "resource_id", existing_type=sa.Integer(), nullable=True)

    if not _table_exists("application_audit_logs"):
        op.create_table(
            "application_audit_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True),
            sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="SET NULL"), nullable=True),
            sa.Column("operator_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("action", sa.String(64), nullable=False),
            sa.Column("target_type", sa.String(64), nullable=True),
            sa.Column("target_id", sa.String(128), nullable=True),
            sa.Column("summary", sa.String(255), nullable=False),
            sa.Column("detail", postgresql.JSONB(), nullable=True),
            sa.Column("request_id", sa.String(128), nullable=True),
            sa.Column("client_ip", sa.String(64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        )
        op.create_index("ix_application_audit_logs_application_id", "application_audit_logs", ["application_id"])
        op.create_index("ix_application_audit_logs_environment_id", "application_audit_logs", ["environment_id"])
        op.create_index("ix_application_audit_logs_operator_id", "application_audit_logs", ["operator_id"])
        op.create_index("ix_application_audit_logs_action", "application_audit_logs", ["action"])

    # Remove legacy conflicting topology tables and recreate the unified schema.
    if _table_exists("topology_nodes"):
        op.drop_table("topology_nodes")
    if _table_exists("topology_edges"):
        op.drop_table("topology_edges")
    if _table_exists("app_topologies"):
        op.drop_table("app_topologies")

    op.create_table(
        "app_topologies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("topology_name", sa.String(128), nullable=False),
        sa.Column("topology_type", sa.String(32), nullable=False, server_default="runtime"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("graph_data", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("application_id", "environment_id", "topology_name", name="uq_app_env_topology_name"),
    )
    op.create_index("ix_app_topologies_application_id", "app_topologies", ["application_id"])
    op.create_index("ix_app_topologies_environment_id", "app_topologies", ["environment_id"])
    op.create_index("ix_app_topologies_topology_type", "app_topologies", ["topology_type"])
    op.create_index("ix_app_topologies_status", "app_topologies", ["status"])
    op.create_index("ix_app_topologies_created_by", "app_topologies", ["created_by"])

    op.create_table(
        "app_topology_edges",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("topology_id", sa.Integer(), sa.ForeignKey("app_topologies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_node_id", sa.String(256), nullable=False),
        sa.Column("target_node_id", sa.String(256), nullable=False),
        sa.Column("edge_type", sa.String(32), nullable=False),
        sa.Column("relationship_type", sa.String(32), nullable=False, server_default="contains"),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("topology_id", "source_node_id", "target_node_id", "edge_type", name="uq_app_topology_edge"),
    )
    op.create_index("ix_app_topology_edges_topology_id", "app_topology_edges", ["topology_id"])
    op.create_index("ix_app_topology_edges_source_node_id", "app_topology_edges", ["source_node_id"])
    op.create_index("ix_app_topology_edges_target_node_id", "app_topology_edges", ["target_node_id"])
    op.create_index("ix_app_topology_edges_edge_type", "app_topology_edges", ["edge_type"])


def downgrade() -> None:
    if _table_exists("app_topology_edges"):
        op.drop_table("app_topology_edges")
    if _table_exists("app_topologies"):
        op.drop_table("app_topologies")
    if _table_exists("application_audit_logs"):
        op.drop_table("application_audit_logs")

    if _table_exists("application_resources"):
        if _column_exists("application_resources", "namespace"):
            op.drop_column("application_resources", "namespace")
        if _column_exists("application_resources", "k8s_deployment_id"):
            op.drop_constraint("fk_application_resources_k8s_deployment_id", "application_resources", type_="foreignkey")
            if _index_exists("application_resources", "ix_application_resources_k8s_deployment_id"):
                op.drop_index("ix_application_resources_k8s_deployment_id", table_name="application_resources")
            op.drop_column("application_resources", "k8s_deployment_id")
        if _column_exists("application_resources", "k8s_cluster_id"):
            op.drop_constraint("fk_application_resources_k8s_cluster_id", "application_resources", type_="foreignkey")
            if _index_exists("application_resources", "ix_application_resources_k8s_cluster_id"):
                op.drop_index("ix_application_resources_k8s_cluster_id", table_name="application_resources")
            op.drop_column("application_resources", "k8s_cluster_id")
        if _column_exists("application_resources", "target_type"):
            if _index_exists("application_resources", "ix_application_resources_target_type"):
                op.drop_index("ix_application_resources_target_type", table_name="application_resources")
            op.drop_column("application_resources", "target_type")
        op.alter_column("application_resources", "resource_id", existing_type=sa.Integer(), nullable=False)

    if _table_exists("environments"):
        if _column_exists("environments", "sort_order"):
            op.drop_column("environments", "sort_order")
        if _column_exists("environments", "status"):
            if _index_exists("environments", "ix_environments_status"):
                op.drop_index("ix_environments_status", table_name="environments")
            op.drop_column("environments", "status")

    if _table_exists("applications"):
        for column in ["tags", "level", "service_type", "access_url", "business_line"]:
            if _column_exists("applications", column):
                if column == "business_line" and _index_exists("applications", "ix_applications_business_line"):
                    op.drop_index("ix_applications_business_line", table_name="applications")
                op.drop_column("applications", column)
