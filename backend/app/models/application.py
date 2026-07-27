"""Application model for application management."""
from __future__ import annotations

from typing import TYPE_CHECKING, List

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.finops import BusinessSystem
    from app.models.environment import Environment
    from app.models.user import User


class Application(Base, TimestampMixin):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    code: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    business_system_id: Mapped[int | None] = mapped_column(
        ForeignKey("business_systems.id", ondelete="SET NULL"), nullable=True, index=True
    )
    business_line: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    department: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cost_center_code: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    git_repo: Mapped[str | None] = mapped_column(String(255), nullable=True)
    access_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    service_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    criticality: Mapped[str] = mapped_column(String(32), nullable=False, default="standard")
    lifecycle_status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    tags: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)

    owner: Mapped["User"] = relationship(foreign_keys=[owner_id])
    business_system: Mapped["BusinessSystem | None"] = relationship(foreign_keys=[business_system_id])
    environments: Mapped[List["Environment"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Application id={self.id} name={self.name!r} code={self.code!r}>"
