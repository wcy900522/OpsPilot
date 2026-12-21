"""Add independent review gates and low-risk trigram search support.

Revision ID: 0014_knowledge_governance_search
Revises: 0013_knowledge_center_phase1
"""
from alembic import op
import sqlalchemy as sa

revision = '0014_knowledge_governance_search'
down_revision = '0013_knowledge_center_phase1'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'knowledge_spaces',
        sa.Column('review_required', sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        'knowledge_reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('document_id', sa.Integer(), nullable=False),
        sa.Column('draft_revision', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('submitted_by', sa.Integer(), nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('reviewed_by', sa.Integer(), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reviewer_note', sa.String(length=500), nullable=False),
        sa.CheckConstraint("status IN ('pending','approved','rejected','superseded')", name='ck_knowledge_review_status'),
        sa.ForeignKeyConstraint(['document_id'], ['knowledge_documents.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['submitted_by'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('document_id', 'draft_revision', name='uq_knowledge_review_revision'),
    )
    op.create_index('ix_knowledge_reviews_document_id', 'knowledge_reviews', ['document_id'])
    op.create_index('ix_knowledge_reviews_submitted_by', 'knowledge_reviews', ['submitted_by'])
    op.create_index('ix_knowledge_reviews_queue', 'knowledge_reviews', ['status', 'submitted_at'])

    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        op.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
        op.execute(
            'CREATE INDEX IF NOT EXISTS ix_knowledge_documents_search_text_trgm '
            'ON knowledge_documents USING gin (search_text gin_trgm_ops)'
        )
        op.execute("""
            UPDATE knowledge_templates
            SET markdown = markdown || E'\\n\\n## 责任与待办\\n\\n- 负责人：待指定\\n- 待办事项：无；如有，请逐项填写负责人和完成期限\\n',
                revision = revision + 1,
                updated_at = now()
            WHERE code = 'deployment' AND builtin IS TRUE
              AND position('负责人：待指定' in markdown) = 0
        """)
        op.execute("""
            UPDATE knowledge_templates
            SET markdown = markdown || E'\\n\\n## 核验与复核期限\\n\\n- 最后核验日期：待填写（YYYY-MM-DD）\\n- 复核期限：待填写（YYYY-MM-DD）\\n',
                revision = revision + 1,
                updated_at = now()
            WHERE code = 'deployment' AND builtin IS TRUE
              AND position('最后核验日期：待填写' in markdown) = 0
        """)
    else:
        op.execute("""
            UPDATE knowledge_templates
            SET markdown = markdown || char(10) || char(10) ||
                '## 责任与待办' || char(10) || char(10) || '- 负责人：待指定' || char(10) ||
                '- 待办事项：无；如有，请逐项填写负责人和完成期限' || char(10),
                revision = revision + 1
            WHERE code = 'deployment' AND builtin = 1
              AND instr(markdown, '负责人：待指定') = 0
        """)
        op.execute("""
            UPDATE knowledge_templates
            SET markdown = markdown || char(10) || char(10) ||
                '## 核验与复核期限' || char(10) || char(10) || '- 最后核验日期：待填写（YYYY-MM-DD）' || char(10) ||
                '- 复核期限：待填写（YYYY-MM-DD）' || char(10),
                revision = revision + 1
            WHERE code = 'deployment' AND builtin = 1
              AND instr(markdown, '最后核验日期：待填写') = 0
        """)


def downgrade():
    raise RuntimeError(
        'Data-preserving rollback: restore the previous application artifact; '
        'retain governance and search schema. See the knowledge operations runbook.'
    )
