"""Release History model for audit trail."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, DateTime, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.release_process import ReleaseProcess


class ReleaseHistory(Base):
    __tablename__ = "release_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    release_process_id: Mapped[int] = mapped_column(
        ForeignKey("release_processes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    release_process: Mapped["ReleaseProcess"] = relationship(back_populates="history")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ReleaseHistory id={self.id} release_id={self.release_process_id} action={self.action!r}>"
