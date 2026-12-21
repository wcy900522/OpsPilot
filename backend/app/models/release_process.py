"""Release management models."""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Any
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, DateTime, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.release_history import ReleaseHistory


class ReleaseStrategy(Base, TimestampMixin):
    __tablename__ = "release_strategies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    strategy_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    config: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_builtin: Mapped[bool] = mapped_column(default=False, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ReleaseStrategy id={self.id} name={self.name!r} type={self.strategy_type}>"


class ReleaseProcess(Base, TimestampMixin):
    __tablename__ = "release_processes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    environment_id: Mapped[int] = mapped_column(
        ForeignKey("environments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pipeline_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    release_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    strategy_id: Mapped[int | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    approval_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    approval_policy_snapshot: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    approval_step_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    approval_decisions: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    rollback_status: Mapped[str] = mapped_column(String(32), default="none", nullable=False, index=True)
    created_by: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    approved_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    release_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    build_number: Mapped[str | None] = mapped_column(String(128), nullable=True)
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    branch: Mapped[str | None] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    config: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    history: Mapped[List["ReleaseHistory"]] = relationship(
        back_populates="release_process",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ReleaseProcess id={self.id} app_id={self.application_id} env_id={self.environment_id}>"
