"""Unified cloud resource model.

Every asset discovered from any cloud (Aliyun, Tencent, and future providers)
is normalised into this single table. Provider-specific payloads are preserved
verbatim in ``raw_data`` so nothing is lost, while the normalised columns make
the data searchable, filterable and chartable across clouds.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    column,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.cloud_account import CloudAccount
    from app.models.operations import OpsHostCredential, OpsSession, OpsCommandLog, OpsLoginLog


class CloudResource(Base):
    __tablename__ = "cloud_resources"
    __table_args__ = (
        # A resource is unique per (account, type, native instance id) and we
        # upsert on this during sync.
        UniqueConstraint(
            "account_id",
            "resource_type",
            "instance_id",
            name="uq_resource_identity",
        ),
        Index("ix_resource_cloud_type", "cloud_type"),
        Index("ix_resource_type", "resource_type"),
        # Existing inventory can contain historical mixed-case values.  Keep
        # the compatibility predicates in resource_service while making them
        # indexable on PostgreSQL and SQLite.
        Index("ix_resource_cloud_type_lower", func.lower(column("cloud_type"))),
        Index("ix_resource_type_upper", func.upper(column("resource_type"))),
        Index("ix_resource_os_type", "os_type"),
        Index("ix_resource_region", "region"),
        Index("ix_resource_status", "status"),
        Index("ix_resource_name", "instance_name"),
        Index(
            "ix_resource_filter_sync_time",
            "cloud_type",
            "resource_type",
            "status",
            "sync_time",
        ),
        Index("ix_resource_account_type_sync_time", "account_id", "resource_type", "sync_time"),
        Index("ix_resource_region_status_sync_time", "region", "status", "sync_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    os_type: Mapped[str | None] = mapped_column(String(32), nullable=True, default="linux")

    instance_id: Mapped[str] = mapped_column(String(128), nullable=False)
    instance_name: Mapped[str | None] = mapped_column(String(256), nullable=True)

    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    zone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    public_ip: Mapped[str | None] = mapped_column(String(256), nullable=True)
    private_ip: Mapped[str | None] = mapped_column(String(256), nullable=True)

    tags: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    # ``created_time`` = the resource's creation time on the cloud provider.
    created_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # ``sync_time`` = when OpsPilot last refreshed this record.
    # ``first_seen_at`` = when OpsPilot first discovered this resource. It is
    # intentionally different from the provider-side ``created_time``.
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    sync_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Retain missing inventory so related credentials, sessions and audit data
    # are never destroyed by a transient provider failure.
    inventory_state: Mapped[str] = mapped_column(
        String(16), default="active", server_default="active", nullable=False, index=True
    )
    missing_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    account: Mapped["CloudAccount"] = relationship(back_populates="resources")

    # Operations center relationships
    credentials: Mapped[list["OpsHostCredential"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )
    sessions: Mapped[list["OpsSession"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<CloudResource id={self.id} type={self.resource_type} "
            f"instance={self.instance_id!r}>"
        )
