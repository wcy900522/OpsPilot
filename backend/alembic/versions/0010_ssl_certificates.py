"""Add domain SSL certificate monitoring."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010_ssl_certificates"
down_revision = "0009_resource_type_catalog"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ssl_certificates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("domain", sa.String(253), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False, server_default="443"),
        sa.Column("name", sa.String(128), nullable=False, server_default=""),
        sa.Column("owner", sa.String(128), nullable=False, server_default=""),
        sa.Column("notes", sa.String(1024), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("warning_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("critical_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("check_interval_hours", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("probe_status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("subject", sa.Text()),
        sa.Column("issuer", sa.Text()),
        sa.Column("serial_number", sa.String(128)),
        sa.Column("fingerprint", sa.String(64)),
        sa.Column("san_domains", postgresql.JSONB()),
        sa.Column("not_before", sa.DateTime(timezone=True)),
        sa.Column("not_after", sa.DateTime(timezone=True)),
        sa.Column("verified", sa.Boolean()),
        sa.Column("verification_error", sa.Text()),
        sa.Column("last_error", sa.Text()),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("next_check_at", sa.DateTime(timezone=True)),
        sa.Column("last_notified_at", sa.DateTime(timezone=True)),
        sa.Column("notification_state", postgresql.JSONB()),
        sa.Column("notification_error", sa.Text()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("domain", "port", name="uq_ssl_certificate_endpoint"),
    )
    for column in ("enabled", "not_after", "last_checked_at", "next_check_at"):
        op.create_index(f"ix_ssl_certificates_{column}", "ssl_certificates", [column])


def downgrade():
    op.drop_table("ssl_certificates")
