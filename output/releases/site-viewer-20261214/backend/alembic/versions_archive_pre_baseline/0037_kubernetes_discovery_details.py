"""add Kubernetes discovery metadata baseline and change audit

Revision ID: 0037_k8s_discovery_details
Revises: 0036_k8s_helm_operations
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0037_k8s_discovery_details"
down_revision: Union[str, None] = "0036_k8s_helm_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kubernetes_discovery_resource_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("kubernetes_discovery_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_key", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("resource_count", sa.Integer(), nullable=True),
        sa.Column("added_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("removed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unchanged_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("api_latency_ms", sa.Integer(), nullable=True),
        sa.Column("pages", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("snapshot_hash", sa.String(64), nullable=True),
        sa.Column("error_category", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("run_id", "resource_key", name="uq_k8s_discovery_result_run_resource"),
    )
    op.create_index("ix_kubernetes_discovery_resource_results_run_id", "kubernetes_discovery_resource_results", ["run_id"])
    op.create_index("ix_kubernetes_discovery_resource_results_cluster_id", "kubernetes_discovery_resource_results", ["cluster_id"])
    op.create_index("ix_kubernetes_discovery_resource_results_status", "kubernetes_discovery_resource_results", ["status"])
    op.create_index("ix_k8s_discovery_result_cluster_resource", "kubernetes_discovery_resource_results", ["cluster_id", "resource_key"])

    op.create_table(
        "kubernetes_resource_inventory_states",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_key", sa.String(64), nullable=False),
        sa.Column("resource_uid", sa.String(128), nullable=False),
        sa.Column("namespace", sa.String(253), nullable=True),
        sa.Column("name", sa.String(253), nullable=False),
        sa.Column("resource_version", sa.String(128), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("cluster_id", "resource_key", "resource_uid", name="uq_k8s_inventory_cluster_resource_uid"),
    )
    op.create_index("ix_kubernetes_resource_inventory_states_cluster_id", "kubernetes_resource_inventory_states", ["cluster_id"])
    op.create_index("ix_kubernetes_resource_inventory_states_last_seen_at", "kubernetes_resource_inventory_states", ["last_seen_at"])
    op.create_index("ix_k8s_inventory_cluster_resource", "kubernetes_resource_inventory_states", ["cluster_id", "resource_key"])

    op.create_table(
        "kubernetes_discovery_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("kubernetes_discovery_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_key", sa.String(64), nullable=False),
        sa.Column("change_type", sa.String(32), nullable=False),
        sa.Column("resource_uid", sa.String(128), nullable=True),
        sa.Column("namespace", sa.String(253), nullable=True),
        sa.Column("name", sa.String(253), nullable=True),
        sa.Column("previous_resource_version", sa.String(128), nullable=True),
        sa.Column("current_resource_version", sa.String(128), nullable=True),
        sa.Column("error_category", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_kubernetes_discovery_changes_run_id", "kubernetes_discovery_changes", ["run_id"])
    op.create_index("ix_kubernetes_discovery_changes_cluster_id", "kubernetes_discovery_changes", ["cluster_id"])
    op.create_index("ix_kubernetes_discovery_changes_change_type", "kubernetes_discovery_changes", ["change_type"])
    op.create_index("ix_k8s_discovery_change_run_type", "kubernetes_discovery_changes", ["run_id", "change_type"])
    op.create_index("ix_k8s_discovery_change_cluster_resource", "kubernetes_discovery_changes", ["cluster_id", "resource_key"])


def downgrade() -> None:
    op.drop_table("kubernetes_discovery_changes")
    op.drop_table("kubernetes_resource_inventory_states")
    op.drop_table("kubernetes_discovery_resource_results")
