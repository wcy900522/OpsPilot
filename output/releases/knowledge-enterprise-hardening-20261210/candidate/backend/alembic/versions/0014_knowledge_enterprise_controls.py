"""Knowledge publication four-eyes review and PostgreSQL substring index."""
from alembic import op
import sqlalchemy as sa

revision = '0014_knowledge_governance'
down_revision = '0013_knowledge_center_phase1'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('knowledge_spaces', sa.Column(
        'require_publish_review', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('knowledge_drafts', sa.Column('contributors', sa.JSON(), nullable=False, server_default='[]'))
    if op.get_bind().dialect.name == 'postgresql':
        op.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
        op.create_index('ix_knowledge_document_search_trgm', 'knowledge_documents', ['search_text'],
            unique=False, postgresql_using='gin', postgresql_ops={'search_text':'gin_trgm_ops'})
    op.create_table('knowledge_publication_reviews',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('document_id', sa.Integer(), sa.ForeignKey('knowledge_documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('draft_revision', sa.Integer(), nullable=False),
        sa.Column('draft_digest', sa.String(64), nullable=False),
        sa.Column('document_revision', sa.Integer(), nullable=False),
        sa.Column('space_revision', sa.Integer(), nullable=False),
        sa.Column('space_id', sa.Integer(), sa.ForeignKey('knowledge_spaces.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('requested_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('status', sa.String(16), nullable=False, server_default='pending'),
        sa.Column('requested_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('reviewed_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decision_note', sa.String(500), nullable=False, server_default=''),
        sa.CheckConstraint("status IN ('pending','approved','rejected')", name='ck_knowledge_review_status'),
        sa.UniqueConstraint('document_id','draft_revision', name='uq_knowledge_review_revision'))
    op.create_index('ix_knowledge_publication_reviews_document_id','knowledge_publication_reviews',['document_id'])
    op.create_index('ix_knowledge_publication_reviews_requested_by','knowledge_publication_reviews',['requested_by'])
    op.create_index('ix_knowledge_review_inbox','knowledge_publication_reviews',['status','requested_at'])
    if op.get_bind().dialect.name == 'postgresql':
        op.execute("""CREATE FUNCTION knowledge_review_decision_immutable() RETURNS trigger AS $$
        BEGIN
          IF OLD.status <> 'pending' THEN
            RAISE EXCEPTION 'knowledge publication review decisions are immutable';
          END IF;
          IF NEW.id <> OLD.id OR NEW.document_id <> OLD.document_id OR
             NEW.draft_revision <> OLD.draft_revision OR NEW.draft_digest <> OLD.draft_digest OR
             NEW.requested_by <> OLD.requested_by OR NEW.requested_at <> OLD.requested_at OR
             NEW.document_revision <> OLD.document_revision OR NEW.space_id <> OLD.space_id OR
             NEW.space_revision <> OLD.space_revision OR
             NEW.status = 'pending' THEN
            RAISE EXCEPTION 'invalid knowledge publication review transition';
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql""")
        op.execute("CREATE TRIGGER knowledge_review_decision_immutable BEFORE UPDATE ON knowledge_publication_reviews FOR EACH ROW EXECUTE FUNCTION knowledge_review_decision_immutable()")


def downgrade():
    raise RuntimeError('Data-preserving rollback: retain publication decisions and search index. Restore prior application artifact; do not downgrade this revision.')
