"""Published provider product metadata, independent of accounts and inventory."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, Index, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class CloudCatalogRelease(Base):
    __tablename__ = "cloud_catalog_releases"
    __table_args__ = (
        UniqueConstraint("provider", "version", name="uq_cloud_catalog_version"),
        UniqueConstraint("provider", "fingerprint", name="uq_cloud_catalog_fingerprint"),
        UniqueConstraint("provider", "id", name="uq_cloud_catalog_release_owner"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(32))
    version: Mapped[str] = mapped_column(String(64))
    fingerprint: Mapped[str] = mapped_column(String(64))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sources: Mapped[list[dict]] = mapped_column(JSON)
    official_total: Mapped[int | None]


class CloudCatalogPublication(Base):
    __tablename__ = "cloud_catalog_publications"
    __table_args__ = (
        ForeignKeyConstraint(
            ("provider", "release_id"), ("cloud_catalog_releases.provider", "cloud_catalog_releases.id"),
            name="fk_cloud_catalog_publication_release",
        ),
    )

    provider: Mapped[str] = mapped_column(String(32), primary_key=True)
    release_id: Mapped[int]
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CloudCatalogProduct(Base):
    __tablename__ = "cloud_catalog_products"
    __table_args__ = (
        UniqueConstraint("release_id", "product_code", name="uq_cloud_catalog_product_code"),
        Index("ix_cloud_catalog_product_category", "release_id", "category"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    release_id: Mapped[int] = mapped_column(ForeignKey("cloud_catalog_releases.id", ondelete="CASCADE"))
    product_code: Mapped[str] = mapped_column(String(128))
    name: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(24))
    search_text: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON)


class CloudCatalogResourceType(Base):
    __tablename__ = "cloud_catalog_resource_types"
    __table_args__ = (UniqueConstraint("product_id", "resource_type_code", name="uq_cloud_catalog_resource_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("cloud_catalog_products.id", ondelete="CASCADE"))
    resource_type_code: Mapped[str] = mapped_column(String(128))
    adapter_status: Mapped[str] = mapped_column(String(24))
    details: Mapped[dict] = mapped_column(JSON)
