"""Add versioned provider products and resource-type metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0011_cloud_product_catalog"
down_revision = "0010_ssl_certificates"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cloud_catalog_releases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=False),
        sa.Column("official_total", sa.Integer()),
        sa.UniqueConstraint("provider", "version", name="uq_cloud_catalog_version"),
        sa.UniqueConstraint("provider", "fingerprint", name="uq_cloud_catalog_fingerprint"),
        sa.UniqueConstraint("provider", "id", name="uq_cloud_catalog_release_owner"),
    )
    op.create_table(
        "cloud_catalog_publications",
        sa.Column("provider", sa.String(32), primary_key=True),
        sa.Column("release_id", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ("provider", "release_id"), ("cloud_catalog_releases.provider", "cloud_catalog_releases.id"),
            name="fk_cloud_catalog_publication_release",
        ),
    )
    op.create_table(
        "cloud_catalog_products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("release_id", sa.Integer(), sa.ForeignKey("cloud_catalog_releases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_code", sa.String(128), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.UniqueConstraint("release_id", "product_code", name="uq_cloud_catalog_product_code"),
    )
    op.create_index("ix_cloud_catalog_product_category", "cloud_catalog_products", ["release_id", "category"])
    op.create_table(
        "cloud_catalog_resource_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("cloud_catalog_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_type_code", sa.String(128), nullable=False),
        sa.Column("adapter_status", sa.String(24), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.UniqueConstraint("product_id", "resource_type_code", name="uq_cloud_catalog_resource_type"),
    )


def downgrade():
    op.drop_table("cloud_catalog_resource_types")
    op.drop_table("cloud_catalog_products")
    op.drop_table("cloud_catalog_publications")
    op.drop_table("cloud_catalog_releases")
