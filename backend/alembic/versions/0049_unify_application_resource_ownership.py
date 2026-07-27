"""unify cloud ownership and Kubernetes runtime bindings

Revision ID: 0049_app_resource_unify
Revises: 0048_cloud_resource_drift_facts
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0049_app_resource_unify"
down_revision: Union[str, None] = "0048_cloud_resource_drift_facts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("application_resource_bindings", sa.Column("legacy_application_resource_id", sa.Integer(), nullable=True))
    op.create_index(
        "ix_application_resource_bindings_legacy_application_resource_id",
        "application_resource_bindings",
        ["legacy_application_resource_id"],
        unique=True,
    )

    op.create_table(
        "application_runtime_bindings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("environment_id", sa.Integer(), sa.ForeignKey("environments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=False),
        sa.Column("k8s_cluster_id", sa.Integer(), sa.ForeignKey("k8s_clusters.id", ondelete="CASCADE"), nullable=True),
        sa.Column("k8s_deployment_id", sa.Integer(), sa.ForeignKey("k8s_deployments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("k8s_service_id", sa.Integer(), sa.ForeignKey("k8s_services.id", ondelete="CASCADE"), nullable=True),
        sa.Column("k8s_ingress_id", sa.Integer(), sa.ForeignKey("k8s_ingresses.id", ondelete="CASCADE"), nullable=True),
        sa.Column("namespace", sa.String(128), nullable=True),
        sa.Column("relation_type", sa.String(32), nullable=True),
        sa.Column("mapping_source", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("legacy_application_resource_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for name, columns, unique in (
        ("ix_application_runtime_bindings_application_id", ["application_id"], False),
        ("ix_application_runtime_bindings_environment_id", ["environment_id"], False),
        ("ix_application_runtime_bindings_target_type", ["target_type"], False),
        ("ix_application_runtime_bindings_k8s_cluster_id", ["k8s_cluster_id"], False),
        ("ix_application_runtime_bindings_k8s_deployment_id", ["k8s_deployment_id"], False),
        ("ix_application_runtime_bindings_k8s_service_id", ["k8s_service_id"], False),
        ("ix_application_runtime_bindings_k8s_ingress_id", ["k8s_ingress_id"], False),
        ("ix_application_runtime_bindings_mapping_source", ["mapping_source"], False),
        ("ix_application_runtime_bindings_legacy_application_resource_id", ["legacy_application_resource_id"], True),
        ("ix_app_runtime_binding_application_env", ["application_id", "environment_id"], False),
        ("ix_app_runtime_binding_target", ["target_type", "k8s_cluster_id", "namespace"], False),
    ):
        op.create_index(name, "application_runtime_bindings", columns, unique=unique)

    # Link exact legacy cloud relationships to an existing canonical row first.
    op.execute(sa.text("""
        UPDATE application_resource_bindings canonical
        SET legacy_application_resource_id = legacy.id
        FROM application_resources legacy
        JOIN environments env ON env.id = legacy.environment_id
        WHERE legacy.target_type = 'cloud_resource'
          AND legacy.resource_id IS NOT NULL
          AND canonical.application_id = env.application_id
          AND canonical.environment_id = legacy.environment_id
          AND canonical.cloud_resource_id = legacy.resource_id
          AND canonical.valid_to IS NULL
          AND canonical.legacy_application_resource_id IS NULL
    """))
    # Backfill only legacy cloud rows that do not already have an active exact mapping.
    op.execute(sa.text("""
        INSERT INTO application_resource_bindings (
            application_id, environment_id, cloud_resource_id, relation_role,
            ownership_type, mapping_source, confidence, allocation_ratio,
            valid_from, confirmed_at, note, legacy_application_resource_id,
            created_at, updated_at
        )
        SELECT
            env.application_id, legacy.environment_id, legacy.resource_id, legacy.relation_type,
            'dedicated', 'legacy_migration', 'confirmed', 1.0,
            to_char(CURRENT_DATE, 'YYYY-MM'), now(), '由 application_resources 无损迁移', legacy.id,
            legacy.created_at, legacy.updated_at
        FROM application_resources legacy
        JOIN environments env ON env.id = legacy.environment_id
        WHERE legacy.target_type = 'cloud_resource'
          AND legacy.resource_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM application_resource_bindings canonical
              WHERE canonical.application_id = env.application_id
                AND canonical.environment_id = legacy.environment_id
                AND canonical.cloud_resource_id = legacy.resource_id
                AND canonical.valid_to IS NULL
          )
    """))
    op.execute(sa.text("""
        INSERT INTO application_runtime_bindings (
            application_id, environment_id, target_type, k8s_cluster_id,
            k8s_deployment_id, k8s_service_id, k8s_ingress_id, namespace,
            relation_type, mapping_source, legacy_application_resource_id,
            created_at, updated_at
        )
        SELECT
            env.application_id, legacy.environment_id, legacy.target_type, legacy.k8s_cluster_id,
            legacy.k8s_deployment_id, legacy.k8s_service_id, legacy.k8s_ingress_id, legacy.namespace,
            legacy.relation_type, 'legacy_migration', legacy.id,
            legacy.created_at, legacy.updated_at
        FROM application_resources legacy
        JOIN environments env ON env.id = legacy.environment_id
        WHERE legacy.target_type <> 'cloud_resource'
    """))


def downgrade() -> None:
    op.drop_table("application_runtime_bindings")
    op.drop_index(
        "ix_application_resource_bindings_legacy_application_resource_id",
        table_name="application_resource_bindings",
    )
    op.drop_column("application_resource_bindings", "legacy_application_resource_id")
