"""add independent Argo CD servers and audited operations

Revision ID: 0039_k8s_argocd
Revises: 0038_k8s_credentials
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0039_k8s_argocd"
down_revision: Union[str, None] = "0038_k8s_credentials"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kubernetes_argocd_servers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("base_url", sa.String(512), nullable=False),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("verify_tls", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("ca_cert", sa.Text(), nullable=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("version", sa.String(64), nullable=True),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("credential_fingerprint", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("name", name="uq_kubernetes_argocd_server_name"),
    )
    op.create_index("ix_kubernetes_argocd_servers_name", "kubernetes_argocd_servers", ["name"])
    op.create_index("ix_kubernetes_argocd_servers_cluster_id", "kubernetes_argocd_servers", ["cluster_id"])

    op.create_table(
        "kubernetes_argocd_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("operation_id", sa.String(64), nullable=False, unique=True),
        sa.Column("server_id", sa.Integer(), sa.ForeignKey("kubernetes_argocd_servers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application", sa.String(253), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="running"),
        sa.Column("dry_run", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("request_summary", postgresql.JSONB(), nullable=True),
        sa.Column("result_summary", postgresql.JSONB(), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    for column in ("operation_id", "server_id", "cluster_id", "action", "status", "user_id"):
        op.create_index(f"ix_kubernetes_argocd_operations_{column}", "kubernetes_argocd_operations", [column])
    op.create_index("ix_k8s_argocd_operation_server_app", "kubernetes_argocd_operations", ["server_id", "application"])
    op.create_index("ix_k8s_argocd_operation_server_started", "kubernetes_argocd_operations", ["server_id", "started_at"])


def downgrade() -> None:
    op.drop_table("kubernetes_argocd_operations")
    op.drop_table("kubernetes_argocd_servers")
