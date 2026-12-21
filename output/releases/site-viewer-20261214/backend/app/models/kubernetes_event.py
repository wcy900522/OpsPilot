"""Short-term Kubernetes Event history for operational investigation."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class KubernetesEventRecord(Base, TimestampMixin):
    """A deduplicated snapshot of a Kubernetes Event object.

    Kubernetes remains the source of truth. This table only preserves the
    short-lived Event stream long enough to support 24-hour and 7-day
    incident investigation after the API server has garbage-collected it.
    """

    __tablename__ = "kubernetes_event_records"
    __table_args__ = (
        UniqueConstraint("cluster_id", "event_uid", name="uq_k8s_event_cluster_uid"),
        Index("ix_k8s_event_cluster_last_at", "cluster_id", "last_event_at"),
        Index("ix_k8s_event_cluster_type_last_at", "cluster_id", "event_type", "last_event_at"),
        Index("ix_k8s_event_cluster_namespace_last_at", "cluster_id", "namespace", "last_event_at"),
        Index("ix_k8s_event_cluster_regarding_uid", "cluster_id", "regarding_uid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_uid: Mapped[str] = mapped_column(String(128), nullable=False)
    event_name: Mapped[str] = mapped_column(String(253), nullable=False)
    namespace: Mapped[str | None] = mapped_column(String(253), nullable=True)
    resource_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, default="Normal")
    reason: Mapped[str | None] = mapped_column(String(253), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    regarding_api_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    regarding_kind: Mapped[str | None] = mapped_column(String(128), nullable=True)
    regarding_namespace: Mapped[str | None] = mapped_column(String(253), nullable=True)
    regarding_name: Mapped[str | None] = mapped_column(String(253), nullable=True)
    regarding_uid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_component: Mapped[str | None] = mapped_column(String(253), nullable=True)
    source_host: Mapped[str | None] = mapped_column(String(253), nullable=True)
    reporting_controller: Mapped[str | None] = mapped_column(String(253), nullable=True)
    reporting_instance: Mapped[str | None] = mapped_column(String(253), nullable=True)

    first_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
