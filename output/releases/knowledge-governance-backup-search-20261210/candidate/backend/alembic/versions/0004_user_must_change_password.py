"""Track administrative password resets that require self-service change.

Revision ID: 0004_user_must_change_password
Revises: 0003_audit_log_details
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_user_must_change_password"
down_revision = "0003_audit_log_details"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    with op.batch_alter_table("users") as batch:
        batch.alter_column("must_change_password", server_default=None)


def downgrade() -> None:
    op.drop_column("users", "must_change_password")
