"""Business ownership and FinOps governance models.

Cloud resources remain owned by the CMDB. These models add the business and
financial context needed to allocate cost, evaluate efficiency and retain an
auditable history of how a resource was mapped to an application.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.cloud_resource import CloudResource
    from app.models.environment import Environment
    from app.models.user import User


class BusinessSystem(Base, TimestampMixin):
    __tablename__ = "business_systems"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    department: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    business_line: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    cost_center_code: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    criticality: Mapped[str] = mapped_column(String(32), nullable=False, default="standard")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    owner: Mapped["User | None"] = relationship(foreign_keys=[owner_id])


class ApplicationComponent(Base, TimestampMixin):
    __tablename__ = "application_services"
    __table_args__ = (UniqueConstraint("application_id", "code", name="uq_application_service_code"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    component_type: Mapped[str] = mapped_column(String(64), nullable=False, default="service", index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    application: Mapped["Application"] = relationship(foreign_keys=[application_id])
    owner: Mapped["User | None"] = relationship(foreign_keys=[owner_id])


class ApplicationResourceRequirement(Base, TimestampMixin):
    __tablename__ = "application_resource_requirements"
    __table_args__ = (
        Index("ix_app_resource_requirement_env_type", "environment_id", "resource_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True)
    application_service_id: Mapped[int | None] = mapped_column(ForeignKey("application_services.id", ondelete="SET NULL"), nullable=True, index=True)
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id", ondelete="CASCADE"), nullable=True, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    shared_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    desired_spec: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    capacity_baseline: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class ApplicationResourceBinding(Base, TimestampMixin):
    __tablename__ = "application_resource_bindings"
    __table_args__ = (
        Index("ix_app_resource_binding_resource_active", "cloud_resource_id", "valid_to"),
        Index("ix_app_resource_binding_application_env", "application_id", "environment_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True)
    application_service_id: Mapped[int | None] = mapped_column(ForeignKey("application_services.id", ondelete="SET NULL"), nullable=True, index=True)
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id", ondelete="SET NULL"), nullable=True, index=True)
    cloud_resource_id: Mapped[int] = mapped_column(ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False, index=True)
    relation_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ownership_type: Mapped[str] = mapped_column(String(32), nullable=False, default="dedicated", index=True)
    mapping_source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual", index=True)
    confidence: Mapped[str] = mapped_column(String(32), nullable=False, default="confirmed", index=True)
    allocation_ratio: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False, default=Decimal("1"))
    valid_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    valid_to: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    legacy_application_resource_id: Mapped[int | None] = mapped_column(Integer, nullable=True, unique=True, index=True)

    application: Mapped["Application"] = relationship(foreign_keys=[application_id])
    cloud_resource: Mapped["CloudResource"] = relationship(foreign_keys=[cloud_resource_id])
    environment: Mapped["Environment | None"] = relationship(foreign_keys=[environment_id])
    confirmed_user: Mapped["User | None"] = relationship(foreign_keys=[confirmed_by])


class CostAllocationRule(Base, TimestampMixin):
    __tablename__ = "cost_allocation_rules"
    __table_args__ = (Index("ix_cost_allocation_rule_scope", "status", "cloud_type", "account_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    allocation_method: Mapped[str] = mapped_column(String(32), nullable=False, default="fixed_ratio")
    business_system_id: Mapped[int | None] = mapped_column(ForeignKey("business_systems.id", ondelete="SET NULL"), nullable=True, index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=True, index=True)
    cloud_type: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    product_name: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    allocation_ratio: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False, default=Decimal("1"))
    valid_from: Mapped[str | None] = mapped_column(String(16), nullable=True)
    valid_to: Mapped[str | None] = mapped_column(String(16), nullable=True)
    rule_definition: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class CloudCostLineItem(Base, TimestampMixin):
    """Immutable normalized resource bill line used by allocation jobs."""

    __tablename__ = "cloud_cost_line_items"
    __table_args__ = (
        UniqueConstraint("account_id", "billing_cycle", "provider_bill_id", name="uq_cost_line_item_provider_bill"),
        Index("ix_cost_line_item_cycle_resource", "billing_cycle", "cloud_resource_id"),
        Index("ix_cost_line_item_cycle_unmatched", "billing_cycle", "cloud_resource_id", "resource_identifier"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    provider_bill_id: Mapped[str] = mapped_column(String(256), nullable=False)
    cloud_resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    resource_identifier: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    product_name: Mapped[str] = mapped_column(String(128), nullable=False)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    billing_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False, default=Decimal("0"))
    original_amount: Mapped[Decimal | None] = mapped_column(Numeric(30, 12), nullable=True)
    payable_amount: Mapped[Decimal | None] = mapped_column(Numeric(30, 12), nullable=True)
    paid_amount: Mapped[Decimal | None] = mapped_column(Numeric(30, 12), nullable=True)
    discount_amount: Mapped[Decimal | None] = mapped_column(Numeric(30, 12), nullable=True)
    coupon_amount: Mapped[Decimal | None] = mapped_column(Numeric(30, 12), nullable=True)
    refund_amount: Mapped[Decimal | None] = mapped_column(Numeric(30, 12), nullable=True)
    arrears_amount: Mapped[Decimal | None] = mapped_column(Numeric(30, 12), nullable=True)
    billing_status: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    source_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="CNY")
    raw_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class CloudBillSnapshot(Base, TimestampMixin):
    """Append-only provider response snapshot used for finance reconciliation."""

    __tablename__ = "cloud_bill_snapshots"
    __table_args__ = (
        UniqueConstraint("account_id", "billing_cycle", "sync_batch_no", name="uq_cloud_bill_snapshot_batch"),
        Index("ix_cloud_bill_snapshot_cycle_account", "billing_cycle", "account_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    cloud_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    sync_batch_no: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="success", index=True)
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False, default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="CNY")
    raw_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class FinOpsAllocationRun(Base, TimestampMixin):
    """Immutable calculation batch for a billing-cycle allocation snapshot."""

    __tablename__ = "finops_allocation_runs"
    __table_args__ = (
        UniqueConstraint("billing_cycle", "calculation_version", name="uq_finops_allocation_run_cycle_version"),
        Index("ix_finops_allocation_run_cycle", "billing_cycle", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    # Null marks historical snapshots whose source currency cannot be proven.
    currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    calculation_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_product_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False, default=Decimal("0"))
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False, default=Decimal("0"))
    unallocated_amount: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False, default=Decimal("0"))
    calculation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)


class FinOpsAllocationResult(Base, TimestampMixin):
    """Business-system allocation output belonging to one immutable run."""

    __tablename__ = "finops_allocation_results"
    __table_args__ = (
        Index("ix_finops_allocation_result_run_system", "allocation_run_id", "business_system_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    allocation_run_id: Mapped[int] = mapped_column(ForeignKey("finops_allocation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    business_system_id: Mapped[int | None] = mapped_column(ForeignKey("business_systems.id", ondelete="SET NULL"), nullable=True, index=True)
    allocation_scope: Mapped[str] = mapped_column(String(32), nullable=False, default="business_system")
    amount: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False, default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="CNY")
    source_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class FinOpsTask(Base, TimestampMixin):
    """Durable background work for financial sync and governance calculations."""

    __tablename__ = "finops_tasks"
    __table_args__ = (
        UniqueConstraint("task_no", name="uq_finops_task_no"),
        Index("ix_finops_task_status_created", "status", "created_at"),
        Index("ix_finops_task_action_created", "action", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    task_no: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lease_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ended_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class FinOpsBudget(Base, TimestampMixin):
    __tablename__ = "finops_budgets"
    __table_args__ = (UniqueConstraint("scope_type", "scope_id", "billing_cycle", name="uq_finops_budget_scope_cycle"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False, default="business_system")
    scope_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="CNY")
    alert_threshold: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False, default=Decimal("0.8"))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class FinOpsBusinessMetric(Base, TimestampMixin):
    __tablename__ = "finops_business_metrics"
    __table_args__ = (
        UniqueConstraint("business_system_id", "billing_cycle", "metric_name", name="uq_finops_business_metric_cycle"),
        Index("ix_finops_business_metrics_system_cycle", "business_system_id", "billing_cycle"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    business_system_id: Mapped[int] = mapped_column(ForeignKey("business_systems.id", ondelete="CASCADE"), nullable=False, index=True)
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class FinOpsRecommendation(Base, TimestampMixin):
    __tablename__ = "finops_recommendations"
    __table_args__ = (
        Index("ix_finops_recommendation_status_priority", "status", "priority"),
        Index("ix_finops_recommendation_resource", "cloud_resource_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recommendation_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open", index=True)
    priority: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, default="low")
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True)
    cloud_resource_id: Mapped[int | None] = mapped_column(ForeignKey("cloud_resources.id", ondelete="SET NULL"), nullable=True, index=True)
    estimated_monthly_saving: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False, default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="CNY")
    evidence: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    recommended_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    executed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_saving: Mapped[Decimal | None] = mapped_column(Numeric(30, 12), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rollback_plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class FinOpsAuditLog(Base, TimestampMixin):
    """Immutable audit trail for global finance and governance operations."""

    __tablename__ = "finops_audit_logs"
    __table_args__ = (
        Index("ix_finops_audit_action_created", "action", "created_at"),
        Index("ix_finops_audit_target", "target_type", "target_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
