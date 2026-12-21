"""Pipeline Build (history) model."""
from __future__ import annotations

from typing import TYPE_CHECKING
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, DateTime, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.ci_platform import Pipeline


class PipelineBuild(Base):
    __tablename__ = "pipeline_builds"
    __table_args__ = (
        UniqueConstraint("pipeline_id", "build_number", name="uq_pipeline_build_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    pipeline_id: Mapped[int] = mapped_column(
        ForeignKey("pipelines.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    build_number: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    branch: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    commit_sha: Mapped[str | None] = mapped_column(String(128), nullable=True)
    commit_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    triggered_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    log_url: Mapped[str | None] = mapped_column(String(255), nullable=True)

    pipeline: Mapped["Pipeline"] = relationship(back_populates="builds")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<PipelineBuild id={self.id} pipeline_id={self.pipeline_id} number={self.build_number!r}>"
