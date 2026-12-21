"""Persist Kubernetes namespaces.

Revision ID: 0015_k8s_namespaces
Revises: 0014_app_delivery_controls
Create Date: 2026-07-02 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015_k8s_namespaces"
down_revision: Union[str, None] = "0014_app_delivery_controls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(table_name: str) -> bool:
    return table_name in sa.inspect(op.get_bind()).get_table_names()


def _constraint_exists(table_name: str, constraint_name: str) -> bool:
    if not _table_exists(table_name):
        return False
    inspector = sa.inspect(op.get_bind())
    constraints = inspector.get_unique_constraints(table_name) + inspector.get_foreign_keys(table_name)
    return any(c["name"] == constraint_name for c in constraints)


def _index_exists(table_name: str, index_name: str) -> bool:
    if not _table_exists(table_name):
        return False
    return any(i["name"] == index_name for i in sa.inspect(op.get_bind()).get_indexes(table_name))


def _has_duplicate_deployments() -> bool:
    if not _table_exists("k8s_deployments"):
        return False
    result = op.get_bind().execute(
        sa.text(
            """
            SELECT 1
            FROM k8s_deployments
            GROUP BY cluster_id, namespace, name
            HAVING COUNT(*) > 1
            LIMIT 1
            """
        )
    ).first()
    return result is not None


def upgrade() -> None:
    if not _table_exists("k8s_namespaces"):
        op.create_table(
            "k8s_namespaces",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(128), nullable=False),
            sa.Column("labels", postgresql.JSONB(), nullable=True),
            sa.Column("status", sa.String(32), nullable=True),
            sa.Column("raw_data", postgresql.JSONB(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.UniqueConstraint("cluster_id", "name", name="uq_k8s_namespace"),
        )
        op.create_index("ix_k8s_namespaces_cluster_id", "k8s_namespaces", ["cluster_id"])
        op.create_index("ix_k8s_namespaces_name", "k8s_namespaces", ["name"])

    if _table_exists("k8s_clusters"):
        op.execute(
            """
            INSERT INTO k8s_namespaces (cluster_id, name, labels, status, created_at, updated_at)
            SELECT id, 'default', '{}'::jsonb, 'Active', now(), now()
            FROM k8s_clusters
            ON CONFLICT (cluster_id, name) DO NOTHING
            """
        )

    if _table_exists("k8s_deployments"):
        op.execute(
            """
            INSERT INTO k8s_namespaces (cluster_id, name, labels, status, created_at, updated_at)
            SELECT DISTINCT cluster_id, namespace, '{}'::jsonb, 'Active', now(), now()
            FROM k8s_deployments
            WHERE namespace IS NOT NULL
            ON CONFLICT (cluster_id, name) DO NOTHING
            """
        )
        if not _has_duplicate_deployments() and not _constraint_exists("k8s_deployments", "uq_k8s_deployment"):
            op.create_unique_constraint(
                "uq_k8s_deployment",
                "k8s_deployments",
                ["cluster_id", "namespace", "name"],
            )


def downgrade() -> None:
    if _table_exists("k8s_deployments") and _constraint_exists("k8s_deployments", "uq_k8s_deployment"):
        op.drop_constraint("uq_k8s_deployment", "k8s_deployments", type_="unique")
    if _table_exists("k8s_namespaces"):
        if _index_exists("k8s_namespaces", "ix_k8s_namespaces_name"):
            op.drop_index("ix_k8s_namespaces_name", table_name="k8s_namespaces")
        if _index_exists("k8s_namespaces", "ix_k8s_namespaces_cluster_id"):
            op.drop_index("ix_k8s_namespaces_cluster_id", table_name="k8s_namespaces")
        op.drop_table("k8s_namespaces")
