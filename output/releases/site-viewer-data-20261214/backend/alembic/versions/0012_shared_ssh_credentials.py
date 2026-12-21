"""Share one encrypted SSH identity across explicit host bindings."""
from alembic import op
import sqlalchemy as sa

revision = "0012_shared_ssh_credentials"
down_revision = "0011_cloud_product_catalog"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ops_shared_ssh_credentials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("username", sa.String(128), nullable=False),
        sa.Column("auth_type", sa.String(32), nullable=False),
        sa.Column("password_encrypted", sa.Text()),
        sa.Column("private_key_encrypted", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("owner_id", "name", name="uq_ops_shared_ssh_owner_name"),
    )
    with op.batch_alter_table("ops_host_credentials") as batch:
        batch.add_column(sa.Column("shared_ssh_id", sa.Integer()))
        batch.create_foreign_key("fk_ops_host_shared_ssh", "ops_shared_ssh_credentials",
                                 ["shared_ssh_id"], ["id"], ondelete="RESTRICT")
        batch.create_index("ix_ops_host_credentials_shared_ssh_id", ["shared_ssh_id"])


def downgrade():
    # Preserve the original SSH behavior when a deployment is rolled back.
    op.execute("""UPDATE ops_host_credentials SET
        password_encrypted=(SELECT s.password_encrypted FROM ops_shared_ssh_credentials s WHERE s.id=shared_ssh_id),
        private_key_encrypted=(SELECT s.private_key_encrypted FROM ops_shared_ssh_credentials s WHERE s.id=shared_ssh_id)
        WHERE shared_ssh_id IS NOT NULL""")
    with op.batch_alter_table("ops_host_credentials") as batch:
        batch.drop_index("ix_ops_host_credentials_shared_ssh_id")
        batch.drop_constraint("fk_ops_host_shared_ssh", type_="foreignkey")
        batch.drop_column("shared_ssh_id")
    op.drop_table("ops_shared_ssh_credentials")
