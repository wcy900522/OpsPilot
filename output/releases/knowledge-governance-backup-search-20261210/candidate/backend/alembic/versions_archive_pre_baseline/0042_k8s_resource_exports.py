"""add persistent Kubernetes resource export tasks

Revision ID: 0042_k8s_resource_exports
Revises: 0041_k8s_discovery_policy
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0042_k8s_resource_exports"
down_revision: Union[str, None] = "0041_k8s_discovery_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kubernetes_export_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_no", sa.String(64), nullable=False),
        sa.Column("dedupe_key", sa.String(64), nullable=False),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_key", sa.String(64), nullable=False),
        sa.Column("namespace", sa.String(253), nullable=True),
        sa.Column("keyword", sa.String(256), nullable=True),
        sa.Column("label_selector", sa.String(1024), nullable=True),
        sa.Column("field_selector", sa.String(1024), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("scanned_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("exported_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_name", sa.String(255), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("file_sha256", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    for column in ("task_no", "dedupe_key", "cluster_id", "status", "created_by", "expires_at"):
        op.create_index(f"ix_kubernetes_export_tasks_{column}", "kubernetes_export_tasks", [column], unique=column == "task_no")
    op.create_index("ix_k8s_export_owner_created", "kubernetes_export_tasks", ["created_by", "created_at"])
    op.create_index("ix_k8s_export_cluster_status", "kubernetes_export_tasks", ["cluster_id", "status"])
    op.create_index(
        "uq_k8s_export_active_dedupe",
        "kubernetes_export_tasks",
        ["dedupe_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_table("kubernetes_export_tasks")
