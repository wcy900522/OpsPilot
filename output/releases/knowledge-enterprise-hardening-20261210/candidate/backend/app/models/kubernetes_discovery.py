"""Persistent audit records for Kubernetes discovery runs."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class KubernetesDiscoveryRun(Base, TimestampMixin):
    __tablename__ = "kubernetes_discovery_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trigger: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resource_counts: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    errors: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    initiated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class KubernetesDiscoveryResourceResult(Base, TimestampMixin):
    """Per-resource-type outcome for one discovery run."""

    __tablename__ = "kubernetes_discovery_resource_results"
    __table_args__ = (
        UniqueConstraint("run_id", "resource_key", name="uq_k8s_discovery_result_run_resource"),
        Index("ix_k8s_discovery_result_cluster_resource", "cluster_id", "resource_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("kubernetes_discovery_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    resource_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    added_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    removed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unchanged_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    api_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class KubernetesResourceInventoryState(Base, TimestampMixin):
    """Current identifier/version baseline; never stores Kubernetes object bodies."""

    __tablename__ = "kubernetes_resource_inventory_states"
    __table_args__ = (
        UniqueConstraint(
            "cluster_id", "resource_key", "resource_uid",
            name="uq_k8s_inventory_cluster_resource_uid",
        ),
        Index("ix_k8s_inventory_cluster_resource", "cluster_id", "resource_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_key: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_uid: Mapped[str] = mapped_column(String(128), nullable=False)
    namespace: Mapped[str | None] = mapped_column(String(253), nullable=True)
    name: Mapped[str] = mapped_column(String(253), nullable=False)
    resource_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class KubernetesDiscoveryChange(Base, TimestampMixin):
    """Changed identifier/version records for audit and troubleshooting."""

    __tablename__ = "kubernetes_discovery_changes"
    __table_args__ = (
        Index("ix_k8s_discovery_change_run_type", "run_id", "change_type"),
        Index("ix_k8s_discovery_change_cluster_resource", "cluster_id", "resource_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("kubernetes_discovery_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_key: Mapped[str] = mapped_column(String(64), nullable=False)
    change_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    resource_uid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    namespace: Mapped[str | None] = mapped_column(String(253), nullable=True)
    name: Mapped[str | None] = mapped_column(String(253), nullable=True)
    previous_resource_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    current_resource_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
