"""Record audit-log parameters, results, actor and duration.

Revision ID: 0003_audit_log_details
Revises: 0002_schema_drift_repair
Create Date: 2026-08-28

Audit finding P1-05: ``operation_logs`` recorded *that* a change happened but
never *what changed*, which fails 等保 requirements and makes post-incident
investigation impossible. Adds the sanitized request parameters, the failure
detail for non-2xx responses, the acting user's id, and how long the request
took.

``request_params`` is JSONB on PostgreSQL and JSON elsewhere so the SQLite test
path keeps working.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_audit_log_details"
down_revision = "0002_schema_drift_repair"
branch_labels = None
depends_on = None

_JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("operation_logs") as batch:
        batch.add_column(sa.Column("user_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("request_params", _JSON, nullable=True))
        batch.add_column(sa.Column("error_detail", sa.Text(), nullable=True))
        batch.add_column(sa.Column("duration_ms", sa.Integer(), nullable=True))

    op.create_index("ix_operation_logs_user_id", "operation_logs", ["user_id"])
    # ON DELETE SET NULL: deleting a user must not erase what they did.
    op.create_foreign_key(
        "operation_logs_user_id_fkey",
        "operation_logs",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("operation_logs_user_id_fkey", "operation_logs", type_="foreignkey")
    op.drop_index("ix_operation_logs_user_id", table_name="operation_logs")
    with op.batch_alter_table("operation_logs") as batch:
        batch.drop_column("duration_ms")
        batch.drop_column("error_detail")
        batch.drop_column("request_params")
        batch.drop_column("user_id")
