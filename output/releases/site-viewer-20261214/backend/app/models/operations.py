"""Operations Center models.

The operations center consumes CMDB resources as the only host inventory. These
tables store access credentials, sessions, audit records, and resource grants.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.cloud_resource import CloudResource
    from app.models.user import User


# 常量定义
class SessionType:
    SSH = "ssh"
    RDP = "rdp"


class SessionStatus:
    ONLINE = "online"
    OFFLINE = "offline"
    SUSPENDED = "suspended"


class RiskLevel:
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class OpsSharedSshCredential(Base, TimestampMixin):
    __tablename__ = "ops_shared_ssh_credentials"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_ops_shared_ssh_owner_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(128))
    username: Mapped[str] = mapped_column(String(128))
    auth_type: Mapped[str] = mapped_column(String(32))
    password_encrypted: Mapped[str | None] = mapped_column(Text)
    private_key_encrypted: Mapped[str | None] = mapped_column(Text)


class OpsHostCredential(Base, TimestampMixin):
    __tablename__ = "ops_host_credentials"
    __table_args__ = (
        UniqueConstraint("resource_id", "username", name="uq_ops_credential_resource_user"),
        Index("ix_ops_credential_resource_id", "resource_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    username: Mapped[str] = mapped_column(String(128), nullable=False)
    auth_type: Mapped[str] = mapped_column(String(32), nullable=False, default="password")
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    private_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    protocol: Mapped[str] = mapped_column(String(32), nullable=False, default="ssh")
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ssh_port: Mapped[int | None] = mapped_column(Integer, nullable=True, default=22)
    rdp_port: Mapped[int | None] = mapped_column(Integer, nullable=True, default=3389)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    last_used_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remark: Mapped[str | None] = mapped_column(String(512), nullable=True)

    resource: Mapped["CloudResource"] = relationship(back_populates="credentials")
    sessions: Mapped[list["OpsSession"]] = relationship(
        back_populates="credential", cascade="all, delete-orphan"
    )
    shared_ssh_id: Mapped[int | None] = mapped_column(ForeignKey("ops_shared_ssh_credentials.id", ondelete="RESTRICT"), index=True)
    shared_ssh: Mapped[OpsSharedSshCredential | None] = relationship()

    @property
    def secret_source(self):
        return self.shared_ssh if self.shared_ssh_id is not None else self

    def resolve_ssh_port(self, fallback: int = 22) -> int:
        if self.protocol in ("ssh", None) and self.port:
            return self.port
        return self.ssh_port or fallback or 22

    @property
    def connection_port(self) -> int:
        if self.protocol == "rdp":
            return self.port or self.rdp_port or 3389
        if self.protocol == "winrm":
            return self.port or 5986
        return self.resolve_ssh_port()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsHostCredential id={self.id} resource={self.resource_id} "
            f"user={self.username}>"
        )


class OpsSession(Base, TimestampMixin):
    __tablename__ = "ops_sessions"
    __table_args__ = (
        Index("ix_ops_session_user_id", "user_id"),
        Index("ix_ops_session_resource_id", "resource_id"),
        Index("ix_ops_session_status", "status"),
        Index("ix_ops_session_started_at", "started_at"),
        Index("ix_ops_session_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    credential_id: Mapped[int | None] = mapped_column(
        ForeignKey("ops_host_credentials.id", ondelete="SET NULL"), nullable=True
    )
    protocol: Mapped[str] = mapped_column(String(32), nullable=False, default="ssh")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="online")
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    user: Mapped["User"] = relationship()
    resource: Mapped["CloudResource"] = relationship(back_populates="sessions")
    credential: Mapped["OpsHostCredential"] = relationship(back_populates="sessions")
    command_logs: Mapped[list["OpsCommandLog"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    login_logs: Mapped[list["OpsLoginLog"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    session_records: Mapped[list["OpsSessionRecord"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsSession id={self.id} session_id={self.session_id} "
            f"user={self.user_id} resource={self.resource_id} status={self.status}>"
        )


class OpsSessionRecord(Base, TimestampMixin):
    __tablename__ = "ops_session_records"
    __table_args__ = (
        Index("ix_ops_session_record_session_id", "session_id"),
        Index("ix_ops_session_record_session_event", "session_id", "event_time", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("ops_sessions.id", ondelete="CASCADE"), nullable=False
    )
    record_type: Mapped[str] = mapped_column(String(32), nullable=False, default="output")
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    event_time: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    window_size: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    session: Mapped["OpsSession"] = relationship(back_populates="session_records")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<OpsSessionRecord id={self.id} session_id={self.session_id}>"


class OpsCommandLog(Base, TimestampMixin):
    __tablename__ = "ops_command_logs"
    __table_args__ = (
        Index("ix_ops_command_user_id", "user_id"),
        Index("ix_ops_command_resource_id", "resource_id"),
        Index("ix_ops_command_session_id", "session_id"),
        Index("ix_ops_command_session_created", "session_id", "created_at"),
        Index("ix_ops_command_risk_level", "risk_level"),
        Index("ix_ops_command_created_at", "created_at"),
        Index("ix_ops_command_user_created", "user_id", "created_at"),
        Index("ix_ops_command_resource_created", "resource_id", "created_at"),
        Index("ix_ops_command_risk_created", "risk_level", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("ops_sessions.id", ondelete="CASCADE"), nullable=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    command: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, default="normal")
    risk_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)

    session: Mapped["OpsSession"] = relationship(back_populates="command_logs")
    user: Mapped["User"] = relationship()
    resource: Mapped["CloudResource"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsCommandLog id={self.id} session={self.session_id} "
            f"risk={self.risk_level}>"
        )


class OpsLoginLog(Base, TimestampMixin):
    __tablename__ = "ops_login_logs"
    __table_args__ = (
        Index("ix_ops_login_user_id", "user_id"),
        Index("ix_ops_login_resource_id", "resource_id"),
        Index("ix_ops_login_status", "status"),
        Index("ix_ops_login_login_at", "login_at"),
        Index("ix_ops_login_user_login_at", "user_id", "login_at"),
        Index("ix_ops_login_resource_login_at", "resource_id", "login_at"),
        Index("ix_ops_login_status_login_at", "status", "login_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("ops_sessions.id", ondelete="CASCADE"), nullable=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    credential_id: Mapped[int | None] = mapped_column(
        ForeignKey("ops_host_credentials.id", ondelete="SET NULL"), nullable=True
    )
    login_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    logout_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    failure_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    abnormal_type: Mapped[str | None] = mapped_column(String(128), nullable=True)

    session: Mapped["OpsSession"] = relationship(back_populates="login_logs")
    user: Mapped["User"] = relationship()
    resource: Mapped["CloudResource"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsLoginLog id={self.id} user={self.user_id} "
            f"resource={self.resource_id} status={self.status}>"
        )


class OpsFileAuditLog(Base, TimestampMixin):
    __tablename__ = "ops_file_audit_logs"
    __table_args__ = (
        Index("ix_ops_file_user_id", "user_id"),
        Index("ix_ops_file_resource_id", "resource_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    target_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsFileAuditLog id={self.id} resource={self.resource_id} "
            f"operation={self.operation}>"
        )


class OpsResourceGrant(Base, TimestampMixin):
    __tablename__ = "ops_resource_grants"
    __table_args__ = (
        UniqueConstraint("subject_type", "subject_id", "resource_id", "permission", name="uq_ops_resource_grant"),
        Index("ix_ops_grant_subject", "subject_type", "subject_id"),
        Index("ix_ops_grant_resource_id", "resource_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    subject_type: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    permission: Mapped[str] = mapped_column(String(64), nullable=False)
    granted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsResourceGrant id={self.id} subject={self.subject_type}:{self.subject_id} "
            f"resource={self.resource_id} permission={self.permission}>"
        )


class OpsWindowsManagement(Base, TimestampMixin):
    """Windows system management configuration and status."""

    __tablename__ = "ops_windows_management"
    __table_args__ = (
        UniqueConstraint("resource_id", "credential_id", name="uq_ops_windows_resource_credential"),
        Index("ix_ops_windows_resource_id", "resource_id"),
        Index("ix_ops_windows_credential_id", "credential_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    credential_id: Mapped[int] = mapped_column(
        ForeignKey("ops_host_credentials.id", ondelete="CASCADE"), nullable=False
    )
    management_type: Mapped[str] = mapped_column(String(32), nullable=False, default="winrm")
    winrm_port: Mapped[int | None] = mapped_column(Integer, nullable=True, default=5986)
    rdp_port: Mapped[int | None] = mapped_column(Integer, nullable=True, default=3389)
    enable_encryption: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auth_method: Mapped[str] = mapped_column(String(32), nullable=False, default="basic")
    kerberos_realm: Mapped[str | None] = mapped_column(String(255), nullable=True)
    certificate_thumbprint: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_tested_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_tested_status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    resource: Mapped["CloudResource"] = relationship()
    credential: Mapped["OpsHostCredential"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<OpsWindowsManagement id={self.id} resource={self.resource_id} type={self.management_type}>"


class OpsWindowsCommandLog(Base, TimestampMixin):
    """Windows PowerShell/CMD command execution logs."""

    __tablename__ = "ops_windows_command_logs"
    __table_args__ = (
        Index("ix_ops_windows_command_user_id", "user_id"),
        Index("ix_ops_windows_command_resource_id", "resource_id"),
        Index("ix_ops_windows_command_risk_level", "risk_level"),
        Index("ix_ops_windows_command_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    command: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    execution_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, default="normal")
    risk_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)

    user: Mapped["User"] = relationship()
    resource: Mapped["CloudResource"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<OpsWindowsCommandLog id={self.id} resource={self.resource_id} risk={self.risk_level}>"


class OpsWindowsFileAuditLog(Base, TimestampMixin):
    """Windows file operations audit logs."""

    __tablename__ = "ops_windows_file_audit_logs"
    __table_args__ = (
        Index("ix_ops_windows_file_user_id", "user_id"),
        Index("ix_ops_windows_file_resource_id", "resource_id"),
        Index("ix_ops_windows_file_operation", "operation"),
        Index("ix_ops_windows_file_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    target_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user: Mapped["User"] = relationship()
    resource: Mapped["CloudResource"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsWindowsFileAuditLog id={self.id} resource={self.resource_id} "
            f"operation={self.operation}>"
        )


class OpsWindowsServiceLog(Base, TimestampMixin):
    """Windows service management logs."""

    __tablename__ = "ops_windows_service_logs"
    __table_args__ = (
        Index("ix_ops_windows_service_resource_id", "resource_id"),
        Index("ix_ops_windows_service_user_id", "user_id"),
        Index("ix_ops_windows_service_service_name", "service_name"),
        Index("ix_ops_windows_service_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    service_name: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    result: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user: Mapped["User"] = relationship()
    resource: Mapped["CloudResource"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsWindowsServiceLog id={self.id} resource={self.resource_id} "
            f"service={self.service_name} action={self.action}>"
        )


# ============================================================================
# Unified Server Management V1.1 - Sessions and Audit
# ============================================================================


class OpsSessionUnified(Base, TimestampMixin):
    """Unified session management for both SSH and RDP."""

    __tablename__ = "ops_sessions_unified"
    __table_args__ = (
        UniqueConstraint("session_id", name="uq_ops_session_unified_id"),
        Index("ix_ops_sessions_unified_user_id", "user_id"),
        Index("ix_ops_sessions_unified_resource_id", "resource_id"),
        Index("ix_ops_sessions_unified_session_type", "session_type"),
        Index("ix_ops_sessions_unified_status", "status"),
        Index("ix_ops_sessions_unified_started_at", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    credential_id: Mapped[int | None] = mapped_column(
        ForeignKey("ops_host_credentials.id", ondelete="SET NULL"), nullable=True
    )
    session_type: Mapped[str] = mapped_column(String(32), nullable=False)  # ssh, rdp
    protocol: Mapped[str] = mapped_column(String(32), nullable=False, default="ssh")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="online")
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    terminal_rows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    terminal_cols: Mapped[int | None] = mapped_column(Integer, nullable=True)

    user: Mapped["User"] = relationship()
    resource: Mapped["CloudResource"] = relationship()
    credential: Mapped["OpsHostCredential"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return (
            f"<OpsSessionUnified id={self.id} session_id={self.session_id} "
            f"type={self.session_type} status={self.status}>"
        )


class OpsCommandAuditUnified(Base, TimestampMixin):
    """Unified command audit for both SSH and system commands."""

    __tablename__ = "ops_command_audit_unified"
    __table_args__ = (
        Index("ix_ops_command_audit_unified_user_id", "user_id"),
        Index("ix_ops_command_audit_unified_resource_id", "resource_id"),
        Index("ix_ops_command_audit_unified_risk_level", "risk_level"),
        Index("ix_ops_command_audit_unified_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("ops_sessions_unified.id", ondelete="CASCADE"), nullable=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False
    )
    command_type: Mapped[str] = mapped_column(String(32), nullable=False)
    command: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    execution_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, default="normal")
    risk_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)

    user: Mapped["User"] = relationship()
    resource: Mapped["CloudResource"] = relationship()
    session: Mapped["OpsSessionUnified"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<OpsCommandAuditUnified id={self.id} resource={self.resource_id} risk={self.risk_level}>"
