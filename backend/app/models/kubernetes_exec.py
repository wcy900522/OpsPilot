"""Auditable Kubernetes Pod exec sessions and commands."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class KubernetesExecSession(Base):
    __tablename__ = "kubernetes_exec_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    cluster_id: Mapped[int] = mapped_column(ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=False, index=True)
    namespace: Mapped[str] = mapped_column(String(253), nullable=False)
    pod: Mapped[str] = mapped_column(String(253), nullable=False)
    container: Mapped[str | None] = mapped_column(String(253), nullable=True)
    shell: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="connecting", index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    commands: Mapped[list["KubernetesExecCommand"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )


class KubernetesExecCommand(Base):
    __tablename__ = "kubernetes_exec_commands"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    exec_session_id: Mapped[int] = mapped_column(
        ForeignKey("kubernetes_exec_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    command: Mapped[str] = mapped_column(Text, nullable=False)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    session: Mapped[KubernetesExecSession] = relationship(back_populates="commands")

