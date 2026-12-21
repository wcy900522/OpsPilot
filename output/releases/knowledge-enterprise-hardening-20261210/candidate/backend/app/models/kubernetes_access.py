"""Cluster and Namespace data-scope grants for Kubernetes access."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class KubernetesAccessGrant(Base, TimestampMixin):
    __tablename__ = "kubernetes_access_grants"
    __table_args__ = (
        CheckConstraint(
            "(user_id IS NOT NULL AND role_id IS NULL) OR (user_id IS NULL AND role_id IS NOT NULL)",
            name="ck_k8s_access_exactly_one_subject",
        ),
        Index(
            "uq_k8s_access_user_scope",
            "user_id", "cluster_id", "namespace",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
            sqlite_where=text("user_id IS NOT NULL"),
        ),
        Index(
            "uq_k8s_access_role_scope",
            "role_id", "cluster_id", "namespace",
            unique=True,
            postgresql_where=text("role_id IS NOT NULL"),
            sqlite_where=text("role_id IS NOT NULL"),
        ),
        Index("ix_k8s_access_cluster_namespace", "cluster_id", "namespace"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # ``*`` grants cluster-scoped resources and every Namespace. A concrete
    # value grants only resources inside that Namespace.
    namespace: Mapped[str] = mapped_column(String(253), nullable=False, default="*")
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    role_id: Mapped[int | None] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
