"""Persist Kubernetes Service and Ingress resources.

Revision ID: 0013_k8s_svc_ing
Revises: 0012_app_res_updated_at
Create Date: 2026-07-02 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013_k8s_svc_ing"
down_revision: Union[str, None] = "0012_app_res_updated_at"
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


def upgrade() -> None:
    if not _table_exists("k8s_services"):
        op.create_table(
            "k8s_services",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
            sa.Column("namespace", sa.String(128), nullable=False),
            sa.Column("name", sa.String(128), nullable=False),
            sa.Column("service_type", sa.String(64), nullable=True),
            sa.Column("cluster_ip", sa.String(128), nullable=True),
            sa.Column("external_ip", sa.String(256), nullable=True),
            sa.Column("ports", postgresql.JSONB(), nullable=True),
            sa.Column("selector", postgresql.JSONB(), nullable=True),
            sa.Column("status", sa.String(32), nullable=True),
            sa.Column("raw_data", postgresql.JSONB(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.UniqueConstraint("cluster_id", "namespace", "name", name="uq_k8s_service"),
        )
        op.create_index("ix_k8s_services_cluster_id", "k8s_services", ["cluster_id"])
        op.create_index("ix_k8s_services_namespace", "k8s_services", ["namespace"])
        op.create_index("ix_k8s_services_name", "k8s_services", ["name"])

    if not _table_exists("k8s_ingresses"):
        op.create_table(
            "k8s_ingresses",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
            sa.Column("namespace", sa.String(128), nullable=False),
            sa.Column("name", sa.String(128), nullable=False),
            sa.Column("ingress_class", sa.String(128), nullable=True),
            sa.Column("hosts", postgresql.JSONB(), nullable=True),
            sa.Column("paths", postgresql.JSONB(), nullable=True),
            sa.Column("address", sa.String(256), nullable=True),
            sa.Column("tls", postgresql.JSONB(), nullable=True),
            sa.Column("status", sa.String(32), nullable=True),
            sa.Column("raw_data", postgresql.JSONB(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.UniqueConstraint("cluster_id", "namespace", "name", name="uq_k8s_ingress"),
        )
        op.create_index("ix_k8s_ingresses_cluster_id", "k8s_ingresses", ["cluster_id"])
        op.create_index("ix_k8s_ingresses_namespace", "k8s_ingresses", ["namespace"])
        op.create_index("ix_k8s_ingresses_name", "k8s_ingresses", ["name"])

    if _table_exists("application_resources"):
        if not _column_exists("application_resources", "k8s_service_id"):
            op.add_column("application_resources", sa.Column("k8s_service_id", sa.Integer(), nullable=True))
            op.create_index("ix_application_resources_k8s_service_id", "application_resources", ["k8s_service_id"])
            op.create_foreign_key(
                "fk_application_resources_k8s_service_id",
                "application_resources",
                "k8s_services",
                ["k8s_service_id"],
                ["id"],
                ondelete="CASCADE",
            )
        if not _column_exists("application_resources", "k8s_ingress_id"):
            op.add_column("application_resources", sa.Column("k8s_ingress_id", sa.Integer(), nullable=True))
            op.create_index("ix_application_resources_k8s_ingress_id", "application_resources", ["k8s_ingress_id"])
            op.create_foreign_key(
                "fk_application_resources_k8s_ingress_id",
                "application_resources",
                "k8s_ingresses",
                ["k8s_ingress_id"],
                ["id"],
                ondelete="CASCADE",
            )


def downgrade() -> None:
    if _table_exists("application_resources"):
        if _column_exists("application_resources", "k8s_ingress_id"):
            op.drop_constraint("fk_application_resources_k8s_ingress_id", "application_resources", type_="foreignkey")
            if _index_exists("application_resources", "ix_application_resources_k8s_ingress_id"):
                op.drop_index("ix_application_resources_k8s_ingress_id", table_name="application_resources")
            op.drop_column("application_resources", "k8s_ingress_id")
        if _column_exists("application_resources", "k8s_service_id"):
            op.drop_constraint("fk_application_resources_k8s_service_id", "application_resources", type_="foreignkey")
            if _index_exists("application_resources", "ix_application_resources_k8s_service_id"):
                op.drop_index("ix_application_resources_k8s_service_id", table_name="application_resources")
            op.drop_column("application_resources", "k8s_service_id")
    if _table_exists("k8s_ingresses"):
        op.drop_table("k8s_ingresses")
    if _table_exists("k8s_services"):
        op.drop_table("k8s_services")
