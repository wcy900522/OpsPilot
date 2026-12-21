"""add per-cluster Kubernetes TLS verification setting

Revision ID: 0031_k8s_verify_tls
Revises: 0030_finops_governance
"""
from typing import Union

from alembic import op
import sqlalchemy as sa


revision: str = "0031_k8s_verify_tls"
down_revision: Union[str, None] = "0030_finops_governance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "k8s_clusters",
        sa.Column(
            "verify_tls",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("k8s_clusters", "verify_tls")
