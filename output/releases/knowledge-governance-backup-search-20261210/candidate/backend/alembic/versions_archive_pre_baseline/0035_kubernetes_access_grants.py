"""add Kubernetes cluster and Namespace access grants

Revision ID: 0035_k8s_access_grants
Revises: 0034_k8s_event_history
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0035_k8s_access_grants"
down_revision: Union[str, None] = "0034_k8s_event_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kubernetes_access_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("namespace", sa.String(253), nullable=False, server_default="*"),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint(
            "(user_id IS NOT NULL AND role_id IS NULL) OR (user_id IS NULL AND role_id IS NOT NULL)",
            name="ck_k8s_access_exactly_one_subject",
        ),
    )
    for column in ("cluster_id", "user_id", "role_id", "expires_at"):
        op.create_index(f"ix_kubernetes_access_grants_{column}", "kubernetes_access_grants", [column])
    op.create_index("ix_k8s_access_cluster_namespace", "kubernetes_access_grants", ["cluster_id", "namespace"])
    op.create_index(
        "uq_k8s_access_user_scope", "kubernetes_access_grants", ["user_id", "cluster_id", "namespace"],
        unique=True, postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_k8s_access_role_scope", "kubernetes_access_grants", ["role_id", "cluster_id", "namespace"],
        unique=True, postgresql_where=sa.text("role_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("kubernetes_access_grants")
