"""Audited Helm lifecycle operations executed by the controlled runner."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class KubernetesHelmOperation(Base):
    __tablename__ = "kubernetes_helm_operations"
    __table_args__ = (
        Index("ix_k8s_helm_operation_cluster_started", "cluster_id", "started_at"),
        Index("ix_k8s_helm_operation_release", "cluster_id", "namespace", "release_name"),
        Index(
            "uq_k8s_helm_operation_running_release",
            "cluster_id", "namespace", "release_name",
            unique=True,
            postgresql_where=text("status = 'running'"),
            sqlite_where=text("status = 'running'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    operation_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    namespace: Mapped[str] = mapped_column(String(63), nullable=False)
    release_name: Mapped[str] = mapped_column(String(53), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    chart: Mapped[str | None] = mapped_column(String(512), nullable=True)
    chart_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    requested_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", index=True)
    dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    values_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    command: Mapped[list[Any] | None] = mapped_column(JSONB, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
