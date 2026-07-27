"""add FinOps governance and application ownership foundation

Revision ID: 0025_finops_foundation
Revises: 0024_cmdb_sync_safety
"""
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0025_finops_foundation"
down_revision: Union[str, None] = "0024_cmdb_sync_safety"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "business_systems",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(128), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("department", sa.String(128)),
        sa.Column("business_line", sa.String(128)),
        sa.Column("cost_center_code", sa.String(128)),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("criticality", sa.String(32), nullable=False, server_default="standard"),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("description", sa.Text()),
        sa.Column("tags", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    for name, columns in (
        ("ix_business_systems_code", ["code"]),
        ("ix_business_systems_name", ["name"]),
        ("ix_business_systems_department", ["department"]),
        ("ix_business_systems_business_line", ["business_line"]),
        ("ix_business_systems_cost_center_code", ["cost_center_code"]),
        ("ix_business_systems_owner_id", ["owner_id"]),
        ("ix_business_systems_status", ["status"]),
    ):
        op.create_index(name, "business_systems", columns)

    op.add_column("applications", sa.Column("business_system_id", sa.Integer(), nullable=True))
    op.add_column("applications", sa.Column("cost_center_code", sa.String(128), nullable=True))
    op.add_column("applications", sa.Column("criticality", sa.String(32), nullable=False, server_default="standard"))
    op.create_foreign_key("fk_applications_business_system", "applications", "business_systems", ["business_system_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_applications_business_system_id", "applications", ["business_system_id"])
    op.create_index("ix_applications_cost_center_code", "applications", ["cost_center_code"])

    op.create_table(
        "application_services",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(128), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("component_type", sa.String(64), nullable=False, server_default="service"),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("description", sa.Text()),
        sa.Column("tags", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("application_id", "code", name="uq_application_service_code"),
    )
    op.create_index("ix_application_services_application_id", "application_services", ["application_id"])
    op.create_index("ix_application_services_component_type", "application_services", ["component_type"])
    op.create_index("ix_application_services_owner_id", "application_services", ["owner_id"])

    op.create_table(
        "application_resource_requirements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_service_id", sa.Integer(), sa.ForeignKey("application_services.id", ondelete="SET NULL")),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="CASCADE")),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("role", sa.String(64)),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("shared_allowed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("desired_spec", postgresql.JSONB()),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("description", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_application_resource_requirements_application_id", "application_resource_requirements", ["application_id"])
    op.create_index("ix_application_resource_requirements_application_service_id", "application_resource_requirements", ["application_service_id"])
    op.create_index("ix_application_resource_requirements_environment_id", "application_resource_requirements", ["environment_id"])
    op.create_index("ix_app_resource_requirement_env_type", "application_resource_requirements", ["environment_id", "resource_type"])

    op.create_table(
        "application_resource_bindings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_service_id", sa.Integer(), sa.ForeignKey("application_services.id", ondelete="SET NULL")),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="SET NULL")),
        sa.Column("cloud_resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_role", sa.String(64)),
        sa.Column("ownership_type", sa.String(32), nullable=False, server_default="dedicated"),
        sa.Column("mapping_source", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("confidence", sa.String(32), nullable=False, server_default="confirmed"),
        sa.Column("allocation_ratio", sa.Float(), nullable=False, server_default="1"),
        sa.Column("valid_from", sa.String(32)),
        sa.Column("valid_to", sa.String(32)),
        sa.Column("confirmed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    for name, columns in (
        ("ix_application_resource_bindings_application_id", ["application_id"]),
        ("ix_application_resource_bindings_application_service_id", ["application_service_id"]),
        ("ix_application_resource_bindings_environment_id", ["environment_id"]),
        ("ix_application_resource_bindings_cloud_resource_id", ["cloud_resource_id"]),
        ("ix_application_resource_bindings_ownership_type", ["ownership_type"]),
        ("ix_application_resource_bindings_mapping_source", ["mapping_source"]),
        ("ix_application_resource_bindings_confidence", ["confidence"]),
        ("ix_app_resource_binding_resource_active", ["cloud_resource_id", "valid_to"]),
        ("ix_app_resource_binding_application_env", ["application_id", "environment_id"]),
    ):
        op.create_index(name, "application_resource_bindings", columns)

    op.create_table(
        "cost_allocation_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("allocation_method", sa.String(32), nullable=False, server_default="fixed_ratio"),
        sa.Column("business_system_id", sa.Integer(), sa.ForeignKey("business_systems.id", ondelete="SET NULL")),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="SET NULL")),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("cloud_accounts.id", ondelete="CASCADE")),
        sa.Column("cloud_type", sa.String(32)),
        sa.Column("product_name", sa.String(128)),
        sa.Column("allocation_ratio", sa.Float(), nullable=False, server_default="1"),
        sa.Column("valid_from", sa.String(16)),
        sa.Column("valid_to", sa.String(16)),
        sa.Column("rule_definition", postgresql.JSONB()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_cost_allocation_rule_scope", "cost_allocation_rules", ["status", "cloud_type", "account_id"])

    op.create_table(
        "finops_budgets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scope_type", sa.String(32), nullable=False, server_default="business_system"),
        sa.Column("scope_id", sa.Integer(), nullable=False),
        sa.Column("billing_cycle", sa.String(16), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(16), nullable=False, server_default="CNY"),
        sa.Column("alert_threshold", sa.Float(), nullable=False, server_default="0.8"),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("scope_type", "scope_id", "billing_cycle", name="uq_finops_budget_scope_cycle"),
    )
    op.create_index("ix_finops_budgets_scope_id", "finops_budgets", ["scope_id"])
    op.create_index("ix_finops_budgets_billing_cycle", "finops_budgets", ["billing_cycle"])

    op.create_table(
        "finops_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recommendation_type", sa.String(64), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
        sa.Column("priority", sa.String(32), nullable=False, server_default="medium"),
        sa.Column("risk_level", sa.String(32), nullable=False, server_default="low"),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="SET NULL")),
        sa.Column("cloud_resource_id", sa.Integer(), sa.ForeignKey("cloud_resources.id", ondelete="SET NULL")),
        sa.Column("estimated_monthly_saving", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(16), nullable=False, server_default="CNY"),
        sa.Column("evidence", postgresql.JSONB()),
        sa.Column("recommended_action", sa.Text()),
        sa.Column("assignee_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("executed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("verified_saving", sa.Float()),
        sa.Column("note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_finops_recommendation_status_priority", "finops_recommendations", ["status", "priority"])
    op.create_index("ix_finops_recommendation_resource", "finops_recommendations", ["cloud_resource_id", "status"])


def downgrade() -> None:
    for table, indexes in (
        ("finops_recommendations", ["ix_finops_recommendation_resource", "ix_finops_recommendation_status_priority"]),
        ("finops_budgets", ["ix_finops_budgets_billing_cycle", "ix_finops_budgets_scope_id"]),
        ("cost_allocation_rules", ["ix_cost_allocation_rule_scope"]),
        ("application_resource_bindings", ["ix_app_resource_binding_application_env", "ix_app_resource_binding_resource_active"]),
    ):
        for index in indexes:
            op.drop_index(index, table_name=table)
    op.drop_table("finops_recommendations")
    op.drop_table("finops_budgets")
    op.drop_table("cost_allocation_rules")
    op.drop_table("application_resource_bindings")
    op.drop_index("ix_app_resource_requirement_env_type", table_name="application_resource_requirements")
    op.drop_table("application_resource_requirements")
    op.drop_table("application_services")
    op.drop_index("ix_applications_cost_center_code", table_name="applications")
    op.drop_index("ix_applications_business_system_id", table_name="applications")
    op.drop_constraint("fk_applications_business_system", "applications", type_="foreignkey")
    op.drop_column("applications", "criticality")
    op.drop_column("applications", "cost_center_code")
    op.drop_column("applications", "business_system_id")
    op.drop_table("business_systems")
