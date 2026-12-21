"""persist latest cloud drift facts and observation evidence

Revision ID: 0048_cloud_resource_drift_facts
Revises: 0047_platform_health_snapshots
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0048_cloud_resource_drift_facts"
down_revision: Union[str, None] = "0047_platform_health_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cloud_resource_drift_fact",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cloud_type", sa.String(32), nullable=False),
        sa.Column("resource_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("drift_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expected_hash", sa.String(64), nullable=True),
        sa.Column("actual_hash", sa.String(64), nullable=True),
        sa.Column("difference", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("scan_id", sa.String(64), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("resource_id", name="uq_cloud_resource_drift_fact_resource"),
    )
    for name, columns in (
        ("ix_cloud_resource_drift_fact_resource_id", ["resource_id"]),
        ("ix_cloud_resource_drift_fact_account_id", ["account_id"]),
        ("ix_cloud_resource_drift_fact_cloud_type", ["cloud_type"]),
        ("ix_cloud_resource_drift_fact_resource_type", ["resource_type"]),
        ("ix_cloud_resource_drift_fact_status", ["status"]),
        ("ix_cloud_resource_drift_fact_observed_at", ["observed_at"]),
        ("ix_cloud_resource_drift_fact_scan_id", ["scan_id"]),
        ("ix_cloud_drift_fact_status_observed", ["status", "observed_at"]),
        ("ix_cloud_drift_fact_scope_status", ["cloud_type", "resource_type", "status"]),
    ):
        op.create_index(name, "cloud_resource_drift_fact", columns)

    op.create_table(
        "cloud_resource_drift_observation",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cloud_type", sa.String(32), nullable=False),
        sa.Column("resource_type", sa.String(32), nullable=False),
        sa.Column("instance_id", sa.String(256), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("drift_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expected_hash", sa.String(64), nullable=True),
        sa.Column("actual_hash", sa.String(64), nullable=True),
        sa.Column("difference", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("scan_id", sa.String(64), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
    )
    for name, columns in (
        ("ix_cloud_resource_drift_observation_resource_id", ["resource_id"]),
        ("ix_cloud_resource_drift_observation_account_id", ["account_id"]),
        ("ix_cloud_resource_drift_observation_cloud_type", ["cloud_type"]),
        ("ix_cloud_resource_drift_observation_resource_type", ["resource_type"]),
        ("ix_cloud_resource_drift_observation_instance_id", ["instance_id"]),
        ("ix_cloud_resource_drift_observation_status", ["status"]),
        ("ix_cloud_resource_drift_observation_observed_at", ["observed_at"]),
        ("ix_cloud_resource_drift_observation_scan_id", ["scan_id"]),
        ("ix_cloud_drift_observation_resource_time", ["resource_id", "observed_at"]),
        ("ix_cloud_drift_observation_scan", ["scan_id", "observed_at"]),
        ("ix_cloud_drift_observation_status_time", ["status", "observed_at"]),
    ):
        op.create_index(name, "cloud_resource_drift_observation", columns)


def downgrade() -> None:
    op.drop_table("cloud_resource_drift_observation")
    op.drop_table("cloud_resource_drift_fact")
