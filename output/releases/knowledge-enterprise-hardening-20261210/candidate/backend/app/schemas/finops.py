"""Request schemas for the Cloud Cost Governance module."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class BusinessSystemCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")
    name: str = Field(..., min_length=1, max_length=128)
    department: str | None = Field(None, max_length=128)
    business_line: str | None = Field(None, max_length=128)
    cost_center_code: str | None = Field(None, max_length=128)
    owner_id: int | None = Field(None, ge=1)
    criticality: Literal["low", "standard", "high", "critical"] = "standard"
    description: str | None = Field(None, max_length=2000)
    tags: dict[str, Any] | None = None

    @field_validator("code", "name", "department", "business_line", "cost_center_code", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class BusinessSystemUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    department: str | None = Field(None, max_length=128)
    business_line: str | None = Field(None, max_length=128)
    cost_center_code: str | None = Field(None, max_length=128)
    owner_id: int | None = Field(None, ge=1)
    criticality: Literal["low", "standard", "high", "critical"] | None = None
    status: Literal["active", "inactive", "archived"] | None = None
    description: str | None = Field(None, max_length=2000)
    tags: dict[str, Any] | None = None


class ApplicationComponentCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")
    name: str = Field(..., min_length=1, max_length=128)
    component_type: str = Field("service", max_length=64)
    owner_id: int | None = Field(None, ge=1)
    description: str | None = Field(None, max_length=2000)
    tags: dict[str, Any] | None = None


class ResourceRequirementCreate(BaseModel):
    application_service_id: int | None = Field(None, ge=1)
    environment_id: int | None = Field(None, ge=1)
    resource_type: str = Field(..., min_length=1, max_length=64)
    role: str | None = Field(None, max_length=64)
    quantity: int = Field(1, ge=1, le=10000)
    required: bool = True
    shared_allowed: bool = False
    desired_spec: dict[str, Any] | None = None
    capacity_baseline: dict[str, Any] | None = None
    description: str | None = Field(None, max_length=2000)


class ResourceRequirementUpdate(BaseModel):
    application_service_id: int | None = Field(None, ge=1)
    environment_id: int | None = Field(None, ge=1)
    resource_type: str | None = Field(None, min_length=1, max_length=64)
    role: str | None = Field(None, max_length=64)
    quantity: int | None = Field(None, ge=1, le=10000)
    required: bool | None = None
    shared_allowed: bool | None = None
    desired_spec: dict[str, Any] | None = None
    capacity_baseline: dict[str, Any] | None = None
    status: Literal["draft", "active", "retired"] | None = None
    description: str | None = Field(None, max_length=2000)


class ResourceBindingCreate(BaseModel):
    cloud_resource_id: int = Field(..., ge=1)
    application_service_id: int | None = Field(None, ge=1)
    environment_id: int | None = Field(None, ge=1)
    relation_role: str | None = Field(None, max_length=64)
    ownership_type: Literal["dedicated", "shared", "platform"] = "dedicated"
    allocation_ratio: Decimal = Field(Decimal("1"), gt=0, le=1, max_digits=12, decimal_places=8)
    note: str | None = Field(None, max_length=2000)


class ResourceBindingUpdate(BaseModel):
    application_service_id: int | None = Field(None, ge=1)
    environment_id: int | None = Field(None, ge=1)
    relation_role: str | None = Field(None, max_length=64)
    ownership_type: Literal["dedicated", "shared", "platform"] | None = None
    allocation_ratio: Decimal | None = Field(None, gt=0, le=1, max_digits=12, decimal_places=8)
    note: str | None = Field(None, max_length=2000)


class CostAllocationRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    business_system_id: int | None = Field(None, ge=1)
    application_id: int | None = Field(None, ge=1)
    account_id: int | None = Field(None, ge=1)
    cloud_type: str | None = Field(None, max_length=32)
    product_name: str | None = Field(None, max_length=128)
    allocation_method: Literal["direct", "fixed_ratio", "tag_ratio", "usage_ratio", "platform", "unallocated"] = "fixed_ratio"
    allocation_ratio: Decimal = Field(..., gt=0, le=1, max_digits=12, decimal_places=8)
    priority: int = Field(100, ge=1, le=10000)
    valid_from: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")
    valid_to: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")
    rule_definition: dict[str, Any] | None = None


class CostAllocationRuleUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    status: Literal["active", "inactive"] | None = None
    priority: int | None = Field(None, ge=1, le=10000)
    allocation_ratio: Decimal | None = Field(None, gt=0, le=1, max_digits=12, decimal_places=8)
    valid_from: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")
    valid_to: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")
    rule_definition: dict[str, Any] | None = None


class BudgetCreate(BaseModel):
    scope_type: Literal["business_system", "application", "department"] = "business_system"
    scope_id: int = Field(..., ge=1)
    billing_cycle: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    amount: Decimal = Field(..., ge=0, max_digits=30, decimal_places=12)
    alert_threshold: Decimal = Field(Decimal("0.8"), gt=0, le=2, max_digits=12, decimal_places=8)
    owner_id: int | None = Field(None, ge=1)
    note: str | None = Field(None, max_length=2000)


class BudgetUpdate(BaseModel):
    amount: Decimal | None = Field(None, ge=0, max_digits=30, decimal_places=12)
    alert_threshold: Decimal | None = Field(None, gt=0, le=2, max_digits=12, decimal_places=8)
    owner_id: int | None = Field(None, ge=1)
    status: Literal["active", "inactive"] | None = None
    note: str | None = Field(None, max_length=2000)


class BusinessMetricUpsert(BaseModel):
    business_system_id: int = Field(..., ge=1)
    billing_cycle: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    metric_name: str = Field(..., min_length=1, max_length=128)
    metric_value: float = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=32)
    source: Literal["manual", "api", "import"] = "manual"
    note: str | None = Field(None, max_length=2000)


class RecommendationAction(BaseModel):
    note: str | None = Field(None, max_length=2000)
    assignee_id: int | None = Field(None, ge=1)
    due_at: datetime | None = None
    execution_reference: str | None = Field(None, max_length=255)
    rollback_plan: str | None = Field(None, max_length=4000)


class RecommendationVerify(RecommendationAction):
    verified_saving: Decimal | None = Field(None, ge=0, max_digits=30, decimal_places=12)
