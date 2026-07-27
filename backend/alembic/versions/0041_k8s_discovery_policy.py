"""add per-cluster Kubernetes discovery policy

Revision ID: 0041_k8s_discovery_policy
Revises: 0040_k8s_argocd_reliability
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0041_k8s_discovery_policy"
down_revision: Union[str, None] = "0040_k8s_argocd_reliability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "k8s_clusters",
        sa.Column("discovery_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "k8s_clusters",
        sa.Column("discovery_interval_minutes", sa.Integer(), nullable=False, server_default="360"),
    )
    op.add_column(
        "k8s_clusters",
        sa.Column("discovery_timeout_seconds", sa.Integer(), nullable=False, server_default="300"),
    )
    op.add_column("k8s_clusters", sa.Column("discovery_maintenance_start", sa.String(5), nullable=True))
    op.add_column("k8s_clusters", sa.Column("discovery_maintenance_end", sa.String(5), nullable=True))
    op.create_index("ix_k8s_clusters_discovery_enabled", "k8s_clusters", ["discovery_enabled"])
    op.create_check_constraint(
        "ck_k8s_clusters_discovery_interval",
        "k8s_clusters",
        "discovery_interval_minutes BETWEEN 5 AND 10080",
    )
    op.create_check_constraint(
        "ck_k8s_clusters_discovery_timeout",
        "k8s_clusters",
        "discovery_timeout_seconds BETWEEN 30 AND 1800",
    )
    op.create_check_constraint(
        "ck_k8s_clusters_discovery_window_pair",
        "k8s_clusters",
        "(discovery_maintenance_start IS NULL) = (discovery_maintenance_end IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_k8s_clusters_discovery_window_pair", "k8s_clusters", type_="check")
    op.drop_constraint("ck_k8s_clusters_discovery_timeout", "k8s_clusters", type_="check")
    op.drop_constraint("ck_k8s_clusters_discovery_interval", "k8s_clusters", type_="check")
    op.drop_index("ix_k8s_clusters_discovery_enabled", table_name="k8s_clusters")
    for column in (
        "discovery_maintenance_end",
        "discovery_maintenance_start",
        "discovery_timeout_seconds",
        "discovery_interval_minutes",
        "discovery_enabled",
    ):
        op.drop_column("k8s_clusters", column)
