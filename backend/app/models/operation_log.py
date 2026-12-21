"""Operation / audit log model.

Populated by the audit middleware for every authenticated, state-changing
request so administrators have a trail of who did what, from where.
"""
from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import DateTime
from sqlalchemy.types import JSON

from app.database.base import Base

# JSONB on PostgreSQL, plain JSON elsewhere so the SQLite test path still works.
_JSON = JSON().with_variant(JSONB(), "postgresql")


class OperationLog(Base):
    __tablename__ = "operation_logs"
    __table_args__ = (
        Index("ix_operation_logs_user_created", "username", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    operation: Mapped[str | None] = mapped_column(String(128), nullable=True)
    method: Mapped[str | None] = mapped_column(String(8), nullable=True)
    request_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Compliance (等保) requires the trail to answer *what changed*, not just
    # *that something changed*. Values are sanitized before they get here — see
    # ``app.middleware.operation_log.sanitize``.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    request_params: Mapped[dict | None] = mapped_column(_JSON, nullable=True)
    # Only populated for failures: a successful response body is large, often
    # contains unrelated data, and adds nothing the status code does not.
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped["DateTime"] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<OperationLog id={self.id} user={self.username} {self.method} {self.request_path}>"
