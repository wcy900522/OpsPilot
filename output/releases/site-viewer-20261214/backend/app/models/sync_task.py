"""Synchronisation task / run log model."""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import SyncStatus, SyncTrigger

if TYPE_CHECKING:
    from app.models.cloud_account import CloudAccount


class SyncTask(Base):
    __tablename__ = "sync_tasks"
    __table_args__ = (
        Index(
            "uq_sync_task_account_active",
            "account_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
            sqlite_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    trigger_type: Mapped[str] = mapped_column(
        String(16), default=SyncTrigger.MANUAL.value, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), default=SyncStatus.RUNNING.value, nullable=False, index=True
    )

    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    end_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    resource_count: Mapped[int] = mapped_column(default=0, nullable=False)
    success_count: Mapped[int] = mapped_column(default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(default=0, nullable=False)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    account: Mapped["CloudAccount"] = relationship(back_populates="sync_tasks")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<SyncTask id={self.id} account={self.account_id} status={self.status}>"
