"""Helm management models."""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Any
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, DateTime, Integer, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.environment import Environment
    from app.models.user import User
    from app.models.k8s import K8sCluster


class HelmRepository(Base, TimestampMixin):
    """Helm repository configuration."""
    __tablename__ = "helm_repositories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    repo_name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    repo_url: Mapped[str] = mapped_column(String(512), nullable=False)
    repo_type: Mapped[str] = mapped_column(
        String(32), default="custom", nullable=False, index=True
    )  # stable / incubator / custom / private
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    ca_cert: Mapped[str | None] = mapped_column(Text, nullable=True)
    tls_cert: Mapped[str | None] = mapped_column(Text, nullable=True)
    tls_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    sync_status: Mapped[str] = mapped_column(
        String(32), default="success", nullable=False
    )  # syncing / success / failed
    last_sync_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    charts: Mapped[List["HelmChart"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<HelmRepository id={self.id} name={self.repo_name!r} url={self.repo_url}>"


class HelmChart(Base, TimestampMixin):
    """Helm chart cache."""
    __tablename__ = "helm_charts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("helm_repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chart_name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    chart_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    app_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    keywords: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    maintainers: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    chart_yaml: Mapped[str | None] = mapped_column(Text, nullable=True)
    values_yaml: Mapped[str | None] = mapped_column(Text, nullable=True)
    readme_content: Mapped[str | None] = mapped_column(Text, nullable=True)

    repository: Mapped["HelmRepository"] = relationship(back_populates="charts")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<HelmChart id={self.id} name={self.chart_name!r} version={self.chart_version}>"


class HelmRelease(Base, TimestampMixin):
    """Helm release management."""
    __tablename__ = "helm_releases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    release_name: Mapped[str] = mapped_column(String(128), nullable=False)
    namespace: Mapped[str] = mapped_column(String(128), nullable=False)
    chart_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    chart_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    values: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    cluster: Mapped["K8sCluster"] = relationship(back_populates="helm_releases")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<HelmRelease id={self.id} name={self.release_name!r} status={self.status}>"
