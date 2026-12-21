"""System dictionary model for configurable key/value entries."""
from __future__ import annotations

from sqlalchemy import Boolean, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class SystemDictionary(Base, TimestampMixin):
    __tablename__ = "system_dictionaries"
    __table_args__ = (
        UniqueConstraint("key", name="uq_system_dictionary_key"),
        Index("ix_system_dictionary_name", "name"),
        Index("ix_system_dictionary_key", "key"),
        Index("ix_system_dictionary_enabled", "enabled"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
