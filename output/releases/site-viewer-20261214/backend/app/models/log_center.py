"""Log Center models.

The original ``LogEntry`` / ``LogAggregate`` tables are kept for compatibility
with earlier CI/CD logging. The V4 Log Center tables below provide provider
configuration, source mapping, searches, archives and statistics without
embedding any sample log data.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Enum as SQLEnum, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
import enum

from app.database.base import Base

class LogLevel(str, enum.Enum):
    """日志级别"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"

class LogSource(str, enum.Enum):
    """日志来源"""
    JENKINS = "jenkins"
    GITLAB = "gitlab"
    GITHUB = "github"
    KUBERNETES = "kubernetes"
    HELM = "helm"
    ARGOCD = "argocd"

class LogEntry(Base):
    """日志条目"""
    __tablename__ = "log_entries"

    id = Column(String(36), primary_key=True, index=True)
    source = Column(SQLEnum(LogSource), nullable=False)
    level = Column(SQLEnum(LogLevel), default=LogLevel.INFO)
    module = Column(String(100))  # 日志来源模块
    message = Column(Text, nullable=False)
    context = Column(Text)  # JSON 格式上下文
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class LogAggregate(Base):
    """日志聚合"""
    __tablename__ = "log_aggregates"

    id = Column(String(36), primary_key=True, index=True)
    release_id = Column(String(36), index=True)  # 关联发布
    source = Column(SQLEnum(LogSource), nullable=False)
    log_type = Column(String(50))  # build, deploy, sync
    log_url = Column(String(500))  # 原始日志 URL
    status = Column(String(20))  # success, failed, running
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class LogAuditMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class LogProviderConfig(Base, LogAuditMixin):
    __tablename__ = "log_provider"
    __table_args__ = (
        UniqueConstraint("name", "provider_type", name="uq_log_provider_name_type"),
        Index("ix_log_provider_type_enabled", "provider_type", "enabled", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    auth_type: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    index_pattern: Mapped[str | None] = mapped_column(String(256), nullable=True)
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False, index=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LogSourceConfig(Base, LogAuditMixin):
    __tablename__ = "log_source"
    __table_args__ = (
        Index("ix_log_source_type_enabled", "source_type", "enabled", "is_deleted"),
        Index("ix_log_source_relations", "resource_id", "application_id", "cluster_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("log_provider.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    collection_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="provider")
    path_pattern: Mapped[str | None] = mapped_column(String(512), nullable=True)
    query_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True)
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id", ondelete="SET NULL"), nullable=True, index=True)
    cluster_id: Mapped[int | None] = mapped_column(ForeignKey("k8s_clusters.id", ondelete="SET NULL"), nullable=True, index=True)
    namespace: Mapped[str | None] = mapped_column(String(128), nullable=True)
    workload: Mapped[str | None] = mapped_column(String(256), nullable=True)
    pod: Mapped[str | None] = mapped_column(String(256), nullable=True)
    container: Mapped[str | None] = mapped_column(String(256), nullable=True)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LogArchive(Base, LogAuditMixin):
    __tablename__ = "log_archive"
    __table_args__ = (
        Index("ix_log_archive_status_period", "status", "period_start", "period_end"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("log_provider.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    scope: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    compression: Mapped[str] = mapped_column(String(32), nullable=False, default="tar.gz")
    storage_type: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)


class LogFavorite(Base, LogAuditMixin):
    __tablename__ = "log_favorite"
    __table_args__ = (UniqueConstraint("created_by", "name", name="uq_log_favorite_owner_name"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    query: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class LogHistory(Base, LogAuditMixin):
    __tablename__ = "log_history"
    __table_args__ = (Index("ix_log_history_user_created", "created_by", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    query: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("log_provider.id", ondelete="SET NULL"), nullable=True)
    result_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class LogSavedQuery(Base, LogAuditMixin):
    __tablename__ = "log_saved_query"
    __table_args__ = (UniqueConstraint("created_by", "name", name="uq_log_saved_query_owner_name"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    query: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class LogAlert(Base, LogAuditMixin):
    __tablename__ = "log_alert"
    __table_args__ = (Index("ix_log_alert_enabled_level", "enabled", "severity", "is_deleted"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    query: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="warning", nullable=False)
    threshold: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    window_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_eval_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_eval_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class LogStatistics(Base, LogAuditMixin):
    __tablename__ = "log_statistics"
    __table_args__ = (
        UniqueConstraint("stat_date", "scope_type", "scope_id", "metric_name", name="uq_log_statistics_scope_metric"),
        Index("ix_log_statistics_date_scope", "stat_date", "scope_type", "scope_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    stat_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    metric_value: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
