"""add Kubernetes resource discovery run history

Revision ID: 0032_k8s_discovery_runs
Revises: 0031_k8s_verify_tls
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0032_k8s_discovery_runs"
down_revision: Union[str, None] = "0031_k8s_verify_tls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kubernetes_discovery_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("trigger", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(32), nullable=False, server_default="running"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("resource_counts", postgresql.JSONB(), nullable=True),
        sa.Column("errors", postgresql.JSONB(), nullable=True),
        sa.Column("initiated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_kubernetes_discovery_runs_cluster_id", "kubernetes_discovery_runs", ["cluster_id"])
    op.create_index("ix_kubernetes_discovery_runs_status", "kubernetes_discovery_runs", ["status"])
    op.create_index("ix_kubernetes_discovery_runs_initiated_by", "kubernetes_discovery_runs", ["initiated_by"])


def downgrade() -> None:
    op.drop_table("kubernetes_discovery_runs")

