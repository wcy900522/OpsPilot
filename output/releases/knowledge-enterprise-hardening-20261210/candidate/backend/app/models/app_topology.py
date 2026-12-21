"""Application topology snapshot models."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, List

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.environment import Environment
    from app.models.user import User


class ApplicationTopology(Base, TimestampMixin):
    """Persisted topology snapshot/layout for an application environment."""

    __tablename__ = "app_topologies"
    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "environment_id",
            "topology_name",
            name="uq_app_env_topology_name",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    environment_id: Mapped[int | None] = mapped_column(
        ForeignKey("environments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    topology_name: Mapped[str] = mapped_column(String(128), nullable=False)
    topology_type: Mapped[str] = mapped_column(String(32), default="runtime", nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    graph_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    edges: Mapped[List["ApplicationTopologyEdge"]] = relationship(
        back_populates="topology",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    application: Mapped["Application"] = relationship(foreign_keys=[application_id])
    environment: Mapped["Environment | None"] = relationship(foreign_keys=[environment_id])
    creator: Mapped["User | None"] = relationship(foreign_keys=[created_by])

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ApplicationTopology id={self.id} app_id={self.application_id}>"


class ApplicationTopologyEdge(Base, TimestampMixin):
    """Persisted explicit edge in a topology snapshot."""

    __tablename__ = "app_topology_edges"
    __table_args__ = (
        UniqueConstraint(
            "topology_id",
            "source_node_id",
            "target_node_id",
            "edge_type",
            name="uq_app_topology_edge",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    topology_id: Mapped[int] = mapped_column(
        ForeignKey("app_topologies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_node_id: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    target_node_id: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    edge_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    relationship_type: Mapped[str] = mapped_column(String(32), default="contains", nullable=False)
    edge_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB, nullable=True)

    topology: Mapped["ApplicationTopology"] = relationship(back_populates="edges")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<ApplicationTopologyEdge id={self.id} "
            f"{self.source_node_id}->{self.target_node_id}>"
        )
