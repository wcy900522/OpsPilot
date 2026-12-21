"""Kubernetes management models."""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Any
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, DateTime, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.helm_management import HelmRelease


class K8sCluster(Base, TimestampMixin):
    __tablename__ = "k8s_clusters"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    cluster_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cloud_account_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    api_server: Mapped[str] = mapped_column(String(255), nullable=False)
    auth_type: Mapped[str] = mapped_column(String(32), nullable=False, default="token", server_default="token")
    token: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_cert: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    credential_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    credential_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    credential_last_rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ca_cert: Mapped[str | None] = mapped_column(Text, nullable=True)
    verify_tls: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )
    namespace_filter: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    environment_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discovery_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    discovery_interval_minutes: Mapped[int] = mapped_column(Integer, default=360, server_default="360", nullable=False)
    discovery_timeout_seconds: Mapped[int] = mapped_column(Integer, default=300, server_default="300", nullable=False)
    discovery_maintenance_start: Mapped[str | None] = mapped_column(String(5), nullable=True)
    discovery_maintenance_end: Mapped[str | None] = mapped_column(String(5), nullable=True)

    deployments: Mapped[List["K8sDeployment"]] = relationship(
        back_populates="cluster",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    namespaces: Mapped[List["K8sNamespace"]] = relationship(
        back_populates="cluster",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    services: Mapped[List["K8sServiceResource"]] = relationship(
        back_populates="cluster",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    ingresses: Mapped[List["K8sIngressResource"]] = relationship(
        back_populates="cluster",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    helm_releases: Mapped[List["HelmRelease"]] = relationship(
        back_populates="cluster",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<K8sCluster id={self.id} name={self.name!r} type={self.cluster_type}>"


class KubernetesCredentialAudit(Base, TimestampMixin):
    __tablename__ = "kubernetes_credential_audits"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    auth_type: Mapped[str] = mapped_column(String(32), nullable=False)
    credential_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class K8sDeployment(Base, TimestampMixin):
    __tablename__ = "k8s_deployments"
    __table_args__ = (
        UniqueConstraint("cluster_id", "namespace", "name", name="uq_k8s_deployment"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    namespace: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    replicas: Mapped[int | None] = mapped_column(nullable=True)
    ready_replicas: Mapped[int | None] = mapped_column(nullable=True)
    image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    cluster: Mapped["K8sCluster"] = relationship(back_populates="deployments")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<K8sDeployment id={self.id} cluster_id={self.cluster_id} ns={self.namespace}/{self.name}>"


class K8sNamespace(Base, TimestampMixin):
    """Persisted Kubernetes Namespace discovered from or managed for a cluster."""

    __tablename__ = "k8s_namespaces"
    __table_args__ = (
        UniqueConstraint("cluster_id", "name", name="uq_k8s_namespace"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    cluster: Mapped["K8sCluster"] = relationship(back_populates="namespaces")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<K8sNamespace id={self.id} cluster_id={self.cluster_id} name={self.name}>"


class K8sServiceResource(Base, TimestampMixin):
    """Persisted Kubernetes Service discovered from a cluster."""

    __tablename__ = "k8s_services"
    __table_args__ = (
        UniqueConstraint("cluster_id", "namespace", "name", name="uq_k8s_service"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    namespace: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    service_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cluster_ip: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_ip: Mapped[str | None] = mapped_column(String(256), nullable=True)
    ports: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    selector: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    cluster: Mapped["K8sCluster"] = relationship(back_populates="services")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<K8sServiceResource id={self.id} cluster_id={self.cluster_id} ns={self.namespace}/{self.name}>"


class K8sIngressResource(Base, TimestampMixin):
    """Persisted Kubernetes Ingress discovered from a cluster."""

    __tablename__ = "k8s_ingresses"
    __table_args__ = (
        UniqueConstraint("cluster_id", "namespace", "name", name="uq_k8s_ingress"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    namespace: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    ingress_class: Mapped[str | None] = mapped_column(String(128), nullable=True)
    hosts: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    paths: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    address: Mapped[str | None] = mapped_column(String(256), nullable=True)
    tls: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    cluster: Mapped["K8sCluster"] = relationship(back_populates="ingresses")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<K8sIngressResource id={self.id} cluster_id={self.cluster_id} ns={self.namespace}/{self.name}>"


class ArgoCDApplication(Base, TimestampMixin):
    __tablename__ = "argocd_applications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    repo_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    target_revision: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sync_policy: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    health_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sync_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ArgoCDApplication id={self.id} name={self.name!r}>"


# Backwards-compatible import path for older tests and callers that imported
# HelmRelease from app.models.k8s before Helm models were split out.
from app.models.helm_management import HelmRelease  # noqa: E402
