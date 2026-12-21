"""Monitoring Center domain models."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class MonitorAuditMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class MonitorDatasource(Base, MonitorAuditMixin):
    __tablename__ = "monitor_datasource"
    __table_args__ = (
        UniqueConstraint("name", "datasource_type", name="uq_monitor_datasource_name_type"),
        Index("ix_monitor_datasource_type_enabled", "datasource_type", "enabled", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    datasource_type: Mapped[str] = mapped_column(String(32), nullable=False, default="prometheus")
    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    auth_type: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False, index=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MonitorTarget(Base, MonitorAuditMixin):
    __tablename__ = "monitor_target"
    __table_args__ = (
        UniqueConstraint("datasource_id", "external_id", name="uq_monitor_target_external"),
        Index("ix_monitor_target_type_status", "target_type", "status", "is_deleted"),
        Index("ix_monitor_target_resource", "resource_id", "application_id", "cluster_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    datasource_id: Mapped[int | None] = mapped_column(ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True, index=True)
    external_id: Mapped[str] = mapped_column(String(512), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    address: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False, index=True)
    health: Mapped[str | None] = mapped_column(String(32), nullable=True)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    last_scrape_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True)
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id", ondelete="SET NULL"), nullable=True, index=True)
    cluster_id: Mapped[int | None] = mapped_column(ForeignKey("k8s_clusters.id", ondelete="SET NULL"), nullable=True, index=True)


class MonitorMetric(Base, MonitorAuditMixin):
    __tablename__ = "monitor_metric"
    __table_args__ = (
        UniqueConstraint("datasource_id", "metric_name", name="uq_monitor_metric_datasource_name"),
        Index("ix_monitor_metric_name_type", "metric_name", "metric_type", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    datasource_id: Mapped[int | None] = mapped_column(ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True, index=True)
    metric_name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    metric_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    help_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class MonitorDashboard(Base, MonitorAuditMixin):
    __tablename__ = "monitor_dashboard"
    __table_args__ = (
        UniqueConstraint("name", "created_by", name="uq_monitor_dashboard_owner_name"),
        Index("ix_monitor_dashboard_scope", "scope", "is_public", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope: Mapped[str] = mapped_column(String(64), default="global", nullable=False)
    layout: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    refresh_interval: Mapped[int] = mapped_column(Integer, default=60, nullable=False)

    widgets: Mapped[list["MonitorDashboardWidget"]] = relationship(
        back_populates="dashboard", cascade="all, delete-orphan", passive_deletes=True
    )


class MonitorDashboardWidget(Base, MonitorAuditMixin):
    __tablename__ = "monitor_dashboard_widget"
    __table_args__ = (
        Index("ix_monitor_widget_dashboard_order", "dashboard_id", "sort_order", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    dashboard_id: Mapped[int] = mapped_column(ForeignKey("monitor_dashboard.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    widget_type: Mapped[str] = mapped_column(String(64), nullable=False)
    datasource_id: Mapped[int | None] = mapped_column(ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True, index=True)
    promql: Mapped[str | None] = mapped_column(Text, nullable=True)
    options: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    layout: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    dashboard: Mapped["MonitorDashboard"] = relationship(back_populates="widgets")


class MonitorAlert(Base, MonitorAuditMixin):
    __tablename__ = "monitor_alert"
    __table_args__ = (
        UniqueConstraint("fingerprint", name="uq_monitor_alert_fingerprint"),
        Index("ix_monitor_alert_status_severity", "status", "severity", "starts_at"),
        Index("ix_monitor_alert_relations", "resource_id", "application_id", "cluster_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    datasource_id: Mapped[int | None] = mapped_column(ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True, index=True)
    alertmanager_id: Mapped[int | None] = mapped_column(ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True, index=True)
    fingerprint: Mapped[str] = mapped_column(String(256), nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), default="warning", nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="firing", nullable=False, index=True)
    source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    annotations: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True)
    cluster_id: Mapped[int | None] = mapped_column(ForeignKey("k8s_clusters.id", ondelete="SET NULL"), nullable=True, index=True)


class MonitorAlertRule(Base, MonitorAuditMixin):
    __tablename__ = "monitor_alert_rule"
    __table_args__ = (
        UniqueConstraint("name", "datasource_id", name="uq_monitor_alert_rule_name_ds"),
        Index("ix_monitor_alert_rule_enabled_type", "enabled", "rule_type", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    datasource_id: Mapped[int | None] = mapped_column(ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    rule_type: Mapped[str] = mapped_column(String(64), nullable=False, default="custom")
    promql: Mapped[str] = mapped_column(Text, nullable=False)
    duration: Mapped[str | None] = mapped_column(String(32), nullable=True)
    severity: Mapped[str] = mapped_column(String(32), default="warning", nullable=False)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    annotations: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    last_eval_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_eval_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class MonitorNotification(Base, MonitorAuditMixin):
    __tablename__ = "monitor_notification"
    __table_args__ = (
        UniqueConstraint("name", "channel_type", name="uq_monitor_notification_name_type"),
        Index("ix_monitor_notification_enabled_type", "enabled", "channel_type", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    policy: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class MonitorSla(Base, MonitorAuditMixin):
    __tablename__ = "monitor_sla"
    __table_args__ = (
        Index("ix_monitor_sla_scope_period", "scope_type", "scope_id", "period_start", "period_end"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    scope_type: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    availability: Mapped[float | None] = mapped_column(Float, nullable=True)
    mttr_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mtbf_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    incident_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    alert_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class MonitorHistory(Base, MonitorAuditMixin):
    __tablename__ = "monitor_history"
    __table_args__ = (
        Index("ix_monitor_history_metric_time", "metric_name", "sample_time"),
        Index("ix_monitor_history_target_time", "target_id", "sample_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    datasource_id: Mapped[int | None] = mapped_column(ForeignKey("monitor_datasource.id", ondelete="SET NULL"), nullable=True, index=True)
    target_id: Mapped[int | None] = mapped_column(ForeignKey("monitor_target.id", ondelete="SET NULL"), nullable=True, index=True)
    metric_name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    sample_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    labels: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class MonitorAnnotation(Base, MonitorAuditMixin):
    __tablename__ = "monitor_annotation"
    __table_args__ = (
        Index("ix_monitor_annotation_time_scope", "event_time", "scope_type", "scope_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class MonitorTag(Base, MonitorAuditMixin):
    __tablename__ = "monitor_tag"
    __table_args__ = (
        UniqueConstraint("key", "value", name="uq_monitor_tag_key_value"),
        Index("ix_monitor_tag_key", "key", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[str] = mapped_column(String(256), nullable=False)
    color: Mapped[str | None] = mapped_column(String(32), nullable=True)
