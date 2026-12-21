"""add Kubernetes export queue cancellation and retry audit

Revision ID: 0043_k8s_export_queue_control
Revises: 0042_k8s_resource_exports
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0043_k8s_export_queue_control"
down_revision: Union[str, None] = "0042_k8s_resource_exports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "kubernetes_export_tasks",
        sa.Column("retry_of_task_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "kubernetes_export_tasks",
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "kubernetes_export_tasks",
        sa.Column("cancelled_by", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_k8s_export_retry_of_task",
        "kubernetes_export_tasks",
        "kubernetes_export_tasks",
        ["retry_of_task_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_k8s_export_cancelled_by",
        "kubernetes_export_tasks",
        "users",
        ["cancelled_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_kubernetes_export_tasks_retry_of_task_id",
        "kubernetes_export_tasks",
        ["retry_of_task_id"],
    )
    op.drop_index("uq_k8s_export_active_dedupe", table_name="kubernetes_export_tasks")
    op.create_index(
        "uq_k8s_export_active_dedupe",
        "kubernetes_export_tasks",
        ["dedupe_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running', 'cancelling')"),
    )


def downgrade() -> None:
    op.drop_index("uq_k8s_export_active_dedupe", table_name="kubernetes_export_tasks")
    op.create_index(
        "uq_k8s_export_active_dedupe",
        "kubernetes_export_tasks",
        ["dedupe_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.drop_index("ix_kubernetes_export_tasks_retry_of_task_id", table_name="kubernetes_export_tasks")
    op.drop_constraint("fk_k8s_export_cancelled_by", "kubernetes_export_tasks", type_="foreignkey")
    op.drop_constraint("fk_k8s_export_retry_of_task", "kubernetes_export_tasks", type_="foreignkey")
    op.drop_column("kubernetes_export_tasks", "cancelled_by")
    op.drop_column("kubernetes_export_tasks", "cancel_requested_at")
    op.drop_column("kubernetes_export_tasks", "retry_of_task_id")
