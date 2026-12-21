"""add Kubernetes authentication methods and credential audit

Revision ID: 0038_k8s_credentials
Revises: 0037_k8s_discovery_details
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0038_k8s_credentials"
down_revision: Union[str, None] = "0037_k8s_discovery_details"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("k8s_clusters", sa.Column("auth_type", sa.String(32), nullable=False, server_default="token"))
    op.add_column("k8s_clusters", sa.Column("client_cert", sa.Text(), nullable=True))
    op.add_column("k8s_clusters", sa.Column("client_key", sa.Text(), nullable=True))
    op.add_column("k8s_clusters", sa.Column("credential_fingerprint", sa.String(64), nullable=True))
    op.add_column("k8s_clusters", sa.Column("credential_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("k8s_clusters", sa.Column("credential_last_rotated_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column("k8s_clusters", "token", existing_type=sa.Text(), nullable=True)
    op.create_table(
        "kubernetes_credential_audits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("auth_type", sa.String(32), nullable=False),
        sa.Column("credential_fingerprint", sa.String(64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("details", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    for column in ("cluster_id", "action", "user_id"):
        op.create_index(f"ix_kubernetes_credential_audits_{column}", "kubernetes_credential_audits", [column])


def downgrade() -> None:
    op.drop_table("kubernetes_credential_audits")
    op.alter_column("k8s_clusters", "token", existing_type=sa.Text(), nullable=False)
    for column in (
        "credential_last_rotated_at", "credential_expires_at", "credential_fingerprint",
        "client_key", "client_cert", "auth_type",
    ):
        op.drop_column("k8s_clusters", column)
