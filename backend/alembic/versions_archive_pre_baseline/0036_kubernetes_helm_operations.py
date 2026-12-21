"""add audited Kubernetes Helm operations

Revision ID: 0036_k8s_helm_operations
Revises: 0035_k8s_access_grants
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0036_k8s_helm_operations"
down_revision: Union[str, None] = "0035_k8s_access_grants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kubernetes_helm_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("operation_id", sa.String(64), nullable=False, unique=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("namespace", sa.String(63), nullable=False),
        sa.Column("release_name", sa.String(53), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("chart", sa.String(512), nullable=True),
        sa.Column("chart_version", sa.String(128), nullable=True),
        sa.Column("requested_revision", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="running"),
        sa.Column("dry_run", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("values_sha256", sa.String(64), nullable=True),
        sa.Column("command", postgresql.JSONB(), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
    )
    for column in ("operation_id", "cluster_id", "action", "status", "user_id"):
        op.create_index(f"ix_kubernetes_helm_operations_{column}", "kubernetes_helm_operations", [column])
    op.create_index("ix_k8s_helm_operation_cluster_started", "kubernetes_helm_operations", ["cluster_id", "started_at"])
    op.create_index("ix_k8s_helm_operation_release", "kubernetes_helm_operations", ["cluster_id", "namespace", "release_name"])
    op.create_index(
        "uq_k8s_helm_operation_running_release",
        "kubernetes_helm_operations",
        ["cluster_id", "namespace", "release_name"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )


def downgrade() -> None:
    op.drop_table("kubernetes_helm_operations")
