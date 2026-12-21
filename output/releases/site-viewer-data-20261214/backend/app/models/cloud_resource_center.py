"""Cloud Resource Center models.

The Cloud Resource Center reuses ``cloud_resources`` as the single source of
truth for inventory. These tables only store management metadata, async cloud
operation tasks, audit/request logs, cost snapshots, and provider registry
state.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class CloudCenterAuditMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class CloudProviderRegistry(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_provider"
    __table_args__ = (
        UniqueConstraint("provider_type", "name", name="uq_cloud_provider_type_name"),
        Index("ix_cloud_provider_type_enabled", "provider_type", "enabled", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    sdk_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    config: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    health_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CloudRegion(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_region"
    __table_args__ = (
        UniqueConstraint("provider_type", "region_id", name="uq_cloud_region_provider_region"),
        Index("ix_cloud_region_provider_enabled", "provider_type", "enabled", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    region_id: Mapped[str] = mapped_column(String(64), nullable=False)
    region_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    endpoint: Mapped[str | None] = mapped_column(String(256), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CloudResourceOperation(Base):
    __tablename__ = "cloud_resource_operation"
    __table_args__ = (
        Index("ix_cloud_resource_operation_resource_time", "resource_id", "created_at"),
        Index("ix_cloud_resource_operation_status_time", "status", "created_at"),
        Index("ix_cloud_resource_operation_operator_time", "operator_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resource_task.id", ondelete="SET NULL"), nullable=True, index=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cloud_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_params: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    response_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    source_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CloudResourceTask(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_resource_task"
    __table_args__ = (
        UniqueConstraint("task_no", name="uq_cloud_resource_task_no"),
        Index("ix_cloud_resource_task_status_created", "status", "created_at"),
        Index("ix_cloud_resource_task_action_created", "action", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    task_no: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    cloud_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resource_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class CloudResourceSnapshot(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_resource_snapshot"
    __table_args__ = (
        UniqueConstraint("account_id", "snapshot_id", name="uq_cloud_resource_snapshot_identity"),
        Index("ix_cloud_resource_snapshot_resource_created", "resource_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    snapshot_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    size_gb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class CloudResourceImage(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_resource_image"
    __table_args__ = (
        UniqueConstraint("account_id", "image_id", name="uq_cloud_resource_image_identity"),
        Index("ix_cloud_resource_image_provider_region", "cloud_type", "region", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False)
    image_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    os_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class CloudResourceMonitor(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_resource_monitor"
    __table_args__ = (
        Index("ix_cloud_resource_monitor_metric_time", "resource_id", "metric_name", "collected_at"),
        Index("ix_cloud_resource_monitor_provider_metric", "cloud_type", "metric_name", "collected_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=True, index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    dimensions: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class CloudResourceTag(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_resource_tag"
    __table_args__ = (
        UniqueConstraint("resource_id", "tag_key", name="uq_cloud_resource_tag_key"),
        Index("ix_cloud_resource_tag_key_value", "tag_key", "tag_value", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False, index=True)
    tag_key: Mapped[str] = mapped_column(String(128), nullable=False)
    tag_value: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source: Mapped[str] = mapped_column(String(32), default="cloud", nullable=False)


class CloudResourceCost(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_resource_cost"
    __table_args__ = (
        UniqueConstraint("account_id", "billing_cycle", "product_name", name="uq_cloud_resource_cost_cycle_product"),
        Index("ix_cloud_resource_cost_cycle_account", "billing_cycle", "account_id", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False)
    product_name: Mapped[str] = mapped_column(String(128), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(30, 12), default=Decimal("0"), nullable=False)
    currency: Mapped[str] = mapped_column(String(16), default="CNY", nullable=False)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class CloudResourceDriftFact(Base, TimestampMixin):
    """One current, queryable drift fact for every observed cloud resource."""

    __tablename__ = "cloud_resource_drift_fact"
    __table_args__ = (
        Index("ix_cloud_drift_fact_status_observed", "status", "observed_at"),
        Index("ix_cloud_drift_fact_scope_status", "cloud_type", "resource_type", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    account_id: Mapped[int] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    drift_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actual_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    difference: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    scan_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class CloudResourceDriftObservation(Base):
    """Append-only evidence behind the current drift fact."""

    __tablename__ = "cloud_resource_drift_observation"
    __table_args__ = (
        Index("ix_cloud_drift_observation_resource_time", "resource_id", "observed_at"),
        Index("ix_cloud_drift_observation_scan", "scan_id", "observed_at"),
        Index("ix_cloud_drift_observation_status_time", "status", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int | None] = mapped_column(
        ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    account_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    instance_id: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    drift_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actual_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    difference: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    scan_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class CloudRequestLog(Base):
    __tablename__ = "cloud_request_log"
    __table_args__ = (
        Index("ix_cloud_request_log_account_time", "account_id", "created_at"),
        Index("ix_cloud_request_log_status_time", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    provider_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    request_params: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    response_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CloudResourceHistory(Base, CloudCenterAuditMixin):
    __tablename__ = "cloud_resource_history"
    __table_args__ = (
        Index("ix_cloud_resource_history_resource_time", "resource_id", "created_at"),
        Index("ix_cloud_resource_history_event_time", "event_type", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    before_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    after_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
