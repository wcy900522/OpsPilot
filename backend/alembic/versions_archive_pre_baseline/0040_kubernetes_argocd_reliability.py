"""harden Argo CD audit retention and operation concurrency

Revision ID: 0040_k8s_argocd_reliability
Revises: 0039_k8s_argocd
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0040_k8s_argocd_reliability"
down_revision: Union[str, None] = "0039_k8s_argocd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("kubernetes_argocd_servers", sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.create_index("ix_kubernetes_argocd_servers_enabled", "kubernetes_argocd_servers", ["enabled"])
    op.create_index(
        "uq_k8s_argocd_operation_running_app",
        "kubernetes_argocd_operations",
        ["server_id", "application"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )


def downgrade() -> None:
    op.drop_index("uq_k8s_argocd_operation_running_app", table_name="kubernetes_argocd_operations")
    op.drop_index("ix_kubernetes_argocd_servers_enabled", table_name="kubernetes_argocd_servers")
    op.drop_column("kubernetes_argocd_servers", "enabled")
