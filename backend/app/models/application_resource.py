"""Application-Resource association model."""
from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.cloud_resource import CloudResource
    from app.models.environment import Environment
    from app.models.k8s import K8sCluster, K8sDeployment, K8sIngressResource, K8sServiceResource


class ApplicationResource(Base, TimestampMixin):
    __tablename__ = "application_resources"
    __table_args__ = (
        UniqueConstraint("environment_id", "resource_id", name="uq_env_resource"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    environment_id: Mapped[int] = mapped_column(
        ForeignKey("environments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resource_id: Mapped[int | None] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    target_type: Mapped[str] = mapped_column(
        String(32), default="cloud_resource", nullable=False, index=True
    )
    k8s_cluster_id: Mapped[int | None] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    k8s_deployment_id: Mapped[int | None] = mapped_column(
        ForeignKey("k8s_deployments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    k8s_service_id: Mapped[int | None] = mapped_column(
        ForeignKey("k8s_services.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    k8s_ingress_id: Mapped[int | None] = mapped_column(
        ForeignKey("k8s_ingresses.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    namespace: Mapped[str | None] = mapped_column(String(128), nullable=True)
    relation_type: Mapped[str | None] = mapped_column(String(32), nullable=True)

    environment: Mapped["Environment"] = relationship(back_populates="application_resources")
    resource: Mapped["CloudResource"] = relationship()
    k8s_cluster: Mapped["K8sCluster"] = relationship(foreign_keys=[k8s_cluster_id])
    k8s_deployment: Mapped["K8sDeployment"] = relationship(foreign_keys=[k8s_deployment_id])
    k8s_service: Mapped["K8sServiceResource"] = relationship(foreign_keys=[k8s_service_id])
    k8s_ingress: Mapped["K8sIngressResource"] = relationship(foreign_keys=[k8s_ingress_id])

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ApplicationResource env_id={self.environment_id} res_id={self.resource_id}>"


class ApplicationRuntimeBinding(Base, TimestampMixin):
    """Canonical application ownership for Kubernetes runtime targets."""

    __tablename__ = "application_runtime_bindings"
    __table_args__ = (
        Index("ix_app_runtime_binding_application_env", "application_id", "environment_id"),
        Index("ix_app_runtime_binding_target", "target_type", "k8s_cluster_id", "namespace"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    environment_id: Mapped[int] = mapped_column(
        ForeignKey("environments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    k8s_cluster_id: Mapped[int | None] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=True, index=True
    )
    k8s_deployment_id: Mapped[int | None] = mapped_column(
        ForeignKey("k8s_deployments.id", ondelete="CASCADE"), nullable=True, index=True
    )
    k8s_service_id: Mapped[int | None] = mapped_column(
        ForeignKey("k8s_services.id", ondelete="CASCADE"), nullable=True, index=True
    )
    k8s_ingress_id: Mapped[int | None] = mapped_column(
        ForeignKey("k8s_ingresses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    namespace: Mapped[str | None] = mapped_column(String(128), nullable=True)
    relation_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    mapping_source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual", index=True)
    legacy_application_resource_id: Mapped[int | None] = mapped_column(Integer, nullable=True, unique=True, index=True)

    environment: Mapped["Environment"] = relationship()
    k8s_cluster: Mapped["K8sCluster"] = relationship(foreign_keys=[k8s_cluster_id])
    k8s_deployment: Mapped["K8sDeployment"] = relationship(foreign_keys=[k8s_deployment_id])
    k8s_service: Mapped["K8sServiceResource"] = relationship(foreign_keys=[k8s_service_id])
    k8s_ingress: Mapped["K8sIngressResource"] = relationship(foreign_keys=[k8s_ingress_id])
