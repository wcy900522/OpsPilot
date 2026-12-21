"""CI Platform and Pipeline models."""
from __future__ import annotations

from typing import TYPE_CHECKING, List
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.pipeline_build import PipelineBuild


class CIPlatform(Base, TimestampMixin):
    __tablename__ = "ci_platforms"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    platform_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    base_url: Mapped[str] = mapped_column(String(255), nullable=False)
    api_token: Mapped[str] = mapped_column(Text, nullable=False)
    webhook_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)

    pipelines: Mapped[List["Pipeline"]] = relationship(
        back_populates="ci_platform",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CIPlatform id={self.id} name={self.name!r} type={self.platform_type}>"


class Pipeline(Base, TimestampMixin):
    __tablename__ = "pipelines"
    __table_args__ = (
        UniqueConstraint("ci_platform_id", "project_key", "pipeline_key", name="uq_pipeline_platform_project_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    application_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    environment_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    ci_platform_id: Mapped[int] = mapped_column(
        ForeignKey("ci_platforms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    project_key: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    pipeline_key: Mapped[str] = mapped_column(String(255), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(128), default="main", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    last_build_number: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_build_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_build_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    ci_platform: Mapped["CIPlatform"] = relationship(back_populates="pipelines")
    builds: Mapped[List["PipelineBuild"]] = relationship(
        back_populates="pipeline",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Pipeline id={self.id} name={self.name!r} platform={self.ci_platform_id}>"
