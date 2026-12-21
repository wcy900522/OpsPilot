"""Release strategy models."""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Any
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, DateTime, Integer, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class StrategyRule(Base, TimestampMixin):
    """Strategy rule - defines specific release rules."""
    __tablename__ = "strategy_rules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    strategy_id: Mapped[int] = mapped_column(
        ForeignKey("release_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False)
    rule_type: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # validation / timing / rollback / notification / approval_gate
    condition: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    action: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False, index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<StrategyRule id={self.id} name={self.rule_name!r} type={self.rule_type}>"


class StrategyHistory(Base):
    """Strategy history record - audit trail for strategy changes."""
    __tablename__ = "strategy_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    strategy_id: Mapped[int] = mapped_column(
        ForeignKey("release_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # created / updated / tested / deployed / rollback
    old_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    new_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    operator_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    result: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # success / partial / failed
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True, server_default="now()"
    )

    operator: Mapped["User"] = relationship(foreign_keys=[operator_id])

    def __repr__(self) -> str:  # pragma: no cover
        return f"<StrategyHistory id={self.id} strategy_id={self.strategy_id} action={self.action}>"
