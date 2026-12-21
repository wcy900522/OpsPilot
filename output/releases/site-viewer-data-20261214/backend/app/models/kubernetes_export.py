"""Persistent Kubernetes resource export task metadata."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class KubernetesExportTask(Base, TimestampMixin):
    __tablename__ = "kubernetes_export_tasks"
    __table_args__ = (
        Index("ix_k8s_export_owner_created", "created_by", "created_at"),
        Index("ix_k8s_export_cluster_status", "cluster_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    task_no: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_key: Mapped[str] = mapped_column(String(64), nullable=False)
    namespace: Mapped[str | None] = mapped_column(String(253), nullable=True)
    keyword: Mapped[str | None] = mapped_column(String(256), nullable=True)
    label_selector: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    field_selector: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    retry_of_task_id: Mapped[int | None] = mapped_column(
        ForeignKey("kubernetes_export_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    scanned_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exported_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
