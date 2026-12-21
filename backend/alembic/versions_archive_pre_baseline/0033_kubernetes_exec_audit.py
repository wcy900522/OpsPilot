"""add Kubernetes Pod exec session and command audit

Revision ID: 0033_k8s_exec_audit
Revises: 0032_k8s_discovery_runs
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0033_k8s_exec_audit"
down_revision: Union[str, None] = "0032_k8s_discovery_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kubernetes_exec_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.String(64), nullable=False, unique=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("namespace", sa.String(253), nullable=False),
        sa.Column("pod", sa.String(253), nullable=False),
        sa.Column("container", sa.String(253), nullable=True),
        sa.Column("shell", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="connecting"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
    )
    for column in ("session_id", "cluster_id", "user_id", "status"):
        op.create_index(f"ix_kubernetes_exec_sessions_{column}", "kubernetes_exec_sessions", [column])
    op.create_table(
        "kubernetes_exec_commands",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exec_session_id", sa.Integer(), sa.ForeignKey("kubernetes_exec_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command", sa.Text(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_kubernetes_exec_commands_exec_session_id", "kubernetes_exec_commands", ["exec_session_id"])
    op.create_index("ix_kubernetes_exec_commands_executed_at", "kubernetes_exec_commands", ["executed_at"])


def downgrade() -> None:
    op.drop_table("kubernetes_exec_commands")
    op.drop_table("kubernetes_exec_sessions")

