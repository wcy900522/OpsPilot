"""Risk management models."""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Any
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, DateTime, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class RiskAsset(Base, TimestampMixin):
    """Risk asset - stores assets requiring risk assessment."""
    __tablename__ = "risk_assets"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    asset_type: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # cloud_resource / k8s_resource / application / service
    risk_level: Mapped[str] = mapped_column(
        String(32), default="unknown", nullable=False, index=True
    )  # critical / high / medium / low / unknown
    exposure_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_assessment_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="active", nullable=False, index=True
    )  # active / archived / quarantined / remediated
    tags: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    assessments: Mapped[List["RiskAssessment"]] = relationship(
        back_populates="risk_asset",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    history: Mapped[List["RiskHistory"]] = relationship(
        back_populates="risk_asset",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<RiskAsset id={self.id} asset_id={self.asset_id} risk_level={self.risk_level}>"


class RiskAssessment(Base, TimestampMixin):
    """Risk assessment record - detailed assessment information."""
    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    risk_asset_id: Mapped[int] = mapped_column(
        ForeignKey("risk_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_type: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # vulnerability / compliance / security_config / threat / performance
    severity: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # critical / high / medium / low / info
    description: Mapped[str] = mapped_column(Text, nullable=False)
    remediation_suggestion: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    assessed_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )  # pending / in_progress / completed / remediated

    risk_asset: Mapped["RiskAsset"] = relationship(back_populates="assessments")
    assessed_user: Mapped["User"] = relationship(foreign_keys=[assessed_by])

    def __repr__(self) -> str:  # pragma: no cover
        return f"<RiskAssessment id={self.id} asset_id={self.risk_asset_id} type={self.assessment_type}>"


class RiskHistory(Base):
    """Risk history record - audit trail for risk assets."""
    __tablename__ = "risk_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    risk_asset_id: Mapped[int] = mapped_column(
        ForeignKey("risk_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_id: Mapped[int | None] = mapped_column(
        ForeignKey("risk_assessments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # created / updated / assessed / remediated / escalated / archived
    old_value: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    new_value: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True, server_default="now()"
    )

    risk_asset: Mapped["RiskAsset"] = relationship(back_populates="history")
    actor: Mapped["User"] = relationship(foreign_keys=[actor_id])

    def __repr__(self) -> str:  # pragma: no cover
        return f"<RiskHistory id={self.id} asset_id={self.risk_asset_id} action={self.action}>"
