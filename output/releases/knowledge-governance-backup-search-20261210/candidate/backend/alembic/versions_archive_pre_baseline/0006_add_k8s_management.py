"""Add Kubernetes management tables (k8s_clusters, k8s_deployments, helm_releases, argocd_applications)

Revision ID: 0006_add_k8s_management
Revises: 0005_add_release_management
Create Date: 2026-06-29 00:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_add_k8s_management"
down_revision: Union[str, None] = "0005_add_release_management"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # k8s_clusters table
    op.create_table(
        "k8s_clusters",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("cluster_type", sa.String(32), nullable=True),  # ACK, TKE, EKS, SELF
        sa.Column("cloud_account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("api_server", sa.String(255), nullable=False),
        sa.Column("token", sa.Text(), nullable=False),  # encrypted
        sa.Column("ca_cert", sa.Text(), nullable=True),  # encrypted
        sa.Column("namespace_filter", postgresql.JSONB(), nullable=True),  # whitelist/blacklist
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),  # unknown, healthy, unhealthy, disconnected
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_k8s_clusters_name", "k8s_clusters", ["name"])
    op.create_index("ix_k8s_clusters_cloud_account_id", "k8s_clusters", ["cloud_account_id"])
    op.create_index("ix_k8s_clusters_environment_id", "k8s_clusters", ["environment_id"])

    # k8s_deployments table
    op.create_table(
        "k8s_deployments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("namespace", sa.String(128), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("replicas", sa.Integer(), nullable=True),
        sa.Column("ready_replicas", sa.Integer(), nullable=True),
        sa.Column("image", sa.String(255), nullable=True),
        sa.Column("status", sa.String(32), nullable=True),  # available, progressing, etc.
        sa.Column("raw_data", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("cluster_id", "namespace", "name", name="uq_k8s_deployment"),
    )
    op.create_index("ix_k8s_deployments_cluster_id", "k8s_deployments", ["cluster_id"])
    op.create_index("ix_k8s_deployments_namespace", "k8s_deployments", ["namespace"])

    # helm_releases table
    op.create_table(
        "helm_releases",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("namespace", sa.String(128), nullable=False),
        sa.Column("release_name", sa.String(128), nullable=False),
        sa.Column("chart_name", sa.String(128), nullable=True),
        sa.Column("chart_version", sa.String(32), nullable=True),
        sa.Column("values", postgresql.JSONB(), nullable=True),
        sa.Column("status", sa.String(32), nullable=True),  # deployed, failed, superseded, etc.
        sa.Column("raw_data", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("cluster_id", "namespace", "release_name", name="uq_helm_release"),
    )
    op.create_index("ix_helm_releases_cluster_id", "helm_releases", ["cluster_id"])
    op.create_index("ix_helm_releases_namespace", "helm_releases", ["namespace"])

    # argocd_applications table
    op.create_table(
        "argocd_applications",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("repo_url", sa.String(255), nullable=True),
        sa.Column("target_revision", sa.String(128), nullable=True),
        sa.Column("sync_policy", postgresql.JSONB(), nullable=True),
        sa.Column("health_status", sa.String(32), nullable=True),  # healthy, progressing, degraded, unknown
        sa.Column("sync_status", sa.String(32), nullable=True),  # synced, out of sync, unknown
        sa.Column("raw_data", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_argocd_applications_cluster_id", "argocd_applications", ["cluster_id"])
    op.create_index("ix_argocd_applications_name", "argocd_applications", ["name"])


def downgrade() -> None:
    op.drop_index("ix_argocd_applications_name", table_name="argocd_applications")
    op.drop_index("ix_argocd_applications_cluster_id", table_name="argocd_applications")
    op.drop_table("argocd_applications")

    op.drop_index("ix_helm_releases_namespace", table_name="helm_releases")
    op.drop_index("ix_helm_releases_cluster_id", table_name="helm_releases")
    op.drop_table("helm_releases")

    op.drop_index("ix_k8s_deployments_namespace", table_name="k8s_deployments")
    op.drop_index("ix_k8s_deployments_cluster_id", table_name="k8s_deployments")
    op.drop_table("k8s_deployments")

    op.drop_index("ix_k8s_clusters_environment_id", table_name="k8s_clusters")
    op.drop_index("ix_k8s_clusters_cloud_account_id", table_name="k8s_clusters")
    op.drop_index("ix_k8s_clusters_name", table_name="k8s_clusters")
    op.drop_table("k8s_clusters")
