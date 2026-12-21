"""Persist resource type discovery and coverage independently of actual resources."""
from alembic import op
import sqlalchemy as sa
revision='0009_resource_type_catalog'
down_revision='0008_release_approval'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('cloud_resource_type_catalog',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('account_id',sa.Integer(),sa.ForeignKey('cloud_accounts.id',ondelete='CASCADE'),nullable=False),
        sa.Column('cloud_type',sa.String(32),nullable=False),
        sa.Column('native_type',sa.String(256),nullable=False),
        sa.Column('resource_type',sa.String(32),nullable=False),
        sa.Column('label',sa.String(256),nullable=False),
        sa.Column('service',sa.String(128),nullable=False),
        sa.Column('source',sa.String(64),nullable=False),
        sa.Column('status',sa.String(32),nullable=False),
        sa.Column('resource_count',sa.Integer(),nullable=True),
        sa.Column('message',sa.Text(),nullable=True),
        sa.Column('observed_at',sa.DateTime(timezone=True),nullable=False),
        sa.UniqueConstraint('account_id','native_type',name='uq_account_resource_native_type'))
    op.create_index('ix_cloud_resource_type_catalog_account_id','cloud_resource_type_catalog',['account_id'])
    op.create_index('ix_cloud_resource_type_catalog_resource_type','cloud_resource_type_catalog',['resource_type'])

def downgrade():
    op.drop_table('cloud_resource_type_catalog')
