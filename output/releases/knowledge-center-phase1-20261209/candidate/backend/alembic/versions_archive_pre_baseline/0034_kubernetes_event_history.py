"""add deduplicated Kubernetes Event history

Revision ID: 0034_k8s_event_history
Revises: 0033_k8s_exec_audit
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0034_k8s_event_history"
down_revision: Union[str, None] = "0033_k8s_exec_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kubernetes_event_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_uid", sa.String(128), nullable=False),
        sa.Column("event_name", sa.String(253), nullable=False),
        sa.Column("namespace", sa.String(253), nullable=True),
        sa.Column("resource_version", sa.String(64), nullable=True),
        sa.Column("event_type", sa.String(32), nullable=False, server_default="Normal"),
        sa.Column("reason", sa.String(253), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("regarding_api_version", sa.String(128), nullable=True),
        sa.Column("regarding_kind", sa.String(128), nullable=True),
        sa.Column("regarding_namespace", sa.String(253), nullable=True),
        sa.Column("regarding_name", sa.String(253), nullable=True),
        sa.Column("regarding_uid", sa.String(128), nullable=True),
        sa.Column("source_component", sa.String(253), nullable=True),
        sa.Column("source_host", sa.String(253), nullable=True),
        sa.Column("reporting_controller", sa.String(253), nullable=True),
        sa.Column("reporting_instance", sa.String(253), nullable=True),
        sa.Column("first_event_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_event_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("cluster_id", "event_uid", name="uq_k8s_event_cluster_uid"),
    )
    op.create_index("ix_kubernetes_event_records_cluster_id", "kubernetes_event_records", ["cluster_id"])
    op.create_index("ix_k8s_event_cluster_last_at", "kubernetes_event_records", ["cluster_id", "last_event_at"])
    op.create_index("ix_k8s_event_cluster_type_last_at", "kubernetes_event_records", ["cluster_id", "event_type", "last_event_at"])
    op.create_index("ix_k8s_event_cluster_namespace_last_at", "kubernetes_event_records", ["cluster_id", "namespace", "last_event_at"])
    op.create_index("ix_k8s_event_cluster_regarding_uid", "kubernetes_event_records", ["cluster_id", "regarding_uid"])


def downgrade() -> None:
    op.drop_table("kubernetes_event_records")
