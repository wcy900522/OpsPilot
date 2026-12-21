"""Observed TLS certificates served by domain endpoints (no private keys)."""
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class SslCertificate(Base, TimestampMixin):
    __tablename__ = "ssl_certificates"
    __table_args__ = (UniqueConstraint("domain", "port", name="uq_ssl_certificate_endpoint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    domain: Mapped[str] = mapped_column(String(253), nullable=False)
    port: Mapped[int] = mapped_column(Integer, default=443, nullable=False)
    name: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    owner: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    notes: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    warning_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    critical_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    check_interval_hours: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    probe_status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    subject: Mapped[str | None] = mapped_column(Text)
    issuer: Mapped[str | None] = mapped_column(Text)
    serial_number: Mapped[str | None] = mapped_column(String(128))
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    san_domains: Mapped[list[str] | None] = mapped_column(JSONB)
    not_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    not_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    verified: Mapped[bool | None] = mapped_column(Boolean)
    verification_error: Mapped[str | None] = mapped_column(Text)
    last_error: Mapped[str | None] = mapped_column(Text)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notification_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    notification_error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
