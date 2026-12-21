"""Knowledge content: explicit scope, separate drafts, immutable published snapshots."""
from datetime import date, datetime
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, JSON, Boolean, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base, TimestampMixin


class KnowledgeSpace(Base, TimestampMixin):
    __tablename__ = 'knowledge_spaces'
    __table_args__ = (CheckConstraint("visibility IN ('private','members','platform')", name='ck_knowledge_space_visibility'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default='')
    icon: Mapped[str] = mapped_column(String(32), default='Collection')
    team: Mapped[str] = mapped_column(String(120), default='')
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), index=True)
    visibility: Mapped[str] = mapped_column(String(16), default='private')
    require_publish_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    archived: Mapped[bool] = mapped_column(default=False, index=True)
    revision: Mapped[int] = mapped_column(default=1)


class KnowledgeSpaceMember(Base):
    __tablename__ = 'knowledge_space_members'
    __table_args__ = (CheckConstraint("role IN ('admin','editor','publisher','reader')", name='ck_knowledge_member_role'),)
    space_id: Mapped[int] = mapped_column(ForeignKey('knowledge_spaces.id', ondelete='CASCADE'), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(16))


class KnowledgeFolder(Base, TimestampMixin):
    __tablename__ = 'knowledge_folders'
    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(ForeignKey('knowledge_spaces.id', ondelete='CASCADE'), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey('knowledge_folders.id', ondelete='RESTRICT'), index=True)
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(default=0)
    revision: Mapped[int] = mapped_column(default=1)


class KnowledgeDocument(Base, TimestampMixin):
    __tablename__ = 'knowledge_documents'
    __table_args__ = (
        CheckConstraint("status IN ('draft','published','archived','deleted')", name='ck_knowledge_document_status'),
        Index('ix_knowledge_document_scope_updated', 'space_id', 'status', 'updated_at'),
        Index('ix_knowledge_review', 'status', 'review_due'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(ForeignKey('knowledge_spaces.id', ondelete='RESTRICT'), index=True)
    folder_id: Mapped[int | None] = mapped_column(ForeignKey('knowledge_folders.id', ondelete='RESTRICT'), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    # Only publishing changes these projections. Draft edits cannot leak here.
    title: Mapped[str] = mapped_column(String(240), default='未发布文档')
    markdown: Mapped[str] = mapped_column(Text, default='')
    search_text: Mapped[str] = mapped_column(Text, default='')
    document_type: Mapped[str] = mapped_column(String(40), default='general', index=True)
    environment: Mapped[str] = mapped_column(String(120), default='')
    status: Mapped[str] = mapped_column(String(16), default='draft', index=True)
    previous_status: Mapped[str | None] = mapped_column(String(16))
    published_version: Mapped[int] = mapped_column(default=0)
    revision: Mapped[int] = mapped_column(default=1)
    verified_at: Mapped[date | None] = mapped_column(Date)
    review_due: Mapped[date | None] = mapped_column(Date)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class KnowledgeDraft(Base):
    __tablename__ = 'knowledge_drafts'
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), primary_key=True)
    title: Mapped[str] = mapped_column(String(240))
    markdown: Mapped[str] = mapped_column(Text, default='')
    document_type: Mapped[str] = mapped_column(String(40), default='general')
    environment: Mapped[str] = mapped_column(String(120), default='')
    tags: Mapped[list] = mapped_column(JSON, default=list)
    revision: Mapped[int] = mapped_column(default=1)
    contributors: Mapped[list] = mapped_column(JSON, default=list)
    edited_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeDocumentVersion(Base):
    __tablename__ = 'knowledge_document_versions'
    __table_args__ = (UniqueConstraint('document_id', 'number', name='uq_knowledge_version'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), index=True)
    number: Mapped[int] = mapped_column()
    title: Mapped[str] = mapped_column(String(240))
    markdown: Mapped[str] = mapped_column(Text)
    metadata_snapshot: Mapped[dict] = mapped_column(JSON)
    published_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    change_note: Mapped[str] = mapped_column(String(500), default='')
    digest: Mapped[str] = mapped_column(String(64))
    summary: Mapped[str] = mapped_column(String(500))


class KnowledgePublicationReview(Base):
    __tablename__ = 'knowledge_publication_reviews'
    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected')", name='ck_knowledge_review_status'),
        UniqueConstraint('document_id', 'draft_revision', name='uq_knowledge_review_revision'),
        Index('ix_knowledge_review_inbox', 'status', 'requested_at'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), index=True)
    draft_revision: Mapped[int] = mapped_column(Integer)
    draft_digest: Mapped[str] = mapped_column(String(64))
    document_revision: Mapped[int] = mapped_column(Integer)
    space_revision: Mapped[int] = mapped_column(Integer)
    space_id: Mapped[int] = mapped_column(ForeignKey('knowledge_spaces.id', ondelete='RESTRICT'))
    requested_by: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), index=True)
    status: Mapped[str] = mapped_column(String(16), default='pending', nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str] = mapped_column(String(500), default='')

Index('ix_knowledge_document_search_trgm', KnowledgeDocument.search_text,
    postgresql_using='gin', postgresql_ops={'search_text':'gin_trgm_ops'}).ddl_if(dialect='postgresql')


class KnowledgeAttachment(Base):
    __tablename__ = 'knowledge_attachments'
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), index=True)
    filename: Mapped[str] = mapped_column(String(240))
    content_type: Mapped[str] = mapped_column(String(80))
    size: Mapped[int] = mapped_column()
    digest: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeVersionAttachment(Base):
    __tablename__ = 'knowledge_version_attachments'
    version_id: Mapped[int] = mapped_column(ForeignKey('knowledge_document_versions.id', ondelete='CASCADE'), primary_key=True)
    attachment_id: Mapped[str] = mapped_column(ForeignKey('knowledge_attachments.id', ondelete='RESTRICT'), primary_key=True)


class KnowledgeTag(Base):
    __tablename__ = 'knowledge_tags'
    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(ForeignKey('knowledge_spaces.id', ondelete='CASCADE'), index=True)
    name: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint('space_id', 'name', name='uq_knowledge_tag'),)


class KnowledgeDocumentTag(Base):
    __tablename__ = 'knowledge_document_tags'
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey('knowledge_tags.id', ondelete='CASCADE'), primary_key=True)


class KnowledgeRelation(Base):
    __tablename__ = 'knowledge_relations'
    __table_args__ = (
        CheckConstraint('(application_id IS NOT NULL AND resource_id IS NULL) OR (application_id IS NULL AND resource_id IS NOT NULL)', name='ck_knowledge_relation_target'),
        UniqueConstraint('document_id', 'application_id', name='uq_knowledge_application'),
        UniqueConstraint('document_id', 'resource_id', name='uq_knowledge_resource'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey('applications.id', ondelete='CASCADE'), index=True)
    resource_id: Mapped[int | None] = mapped_column(ForeignKey('cloud_resources.id', ondelete='CASCADE'), index=True)


class KnowledgeTemplate(Base, TimestampMixin):
    __tablename__ = 'knowledge_templates'
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    document_type: Mapped[str] = mapped_column(String(40))
    markdown: Mapped[str] = mapped_column(Text)
    builtin: Mapped[bool] = mapped_column(default=False)
    revision: Mapped[int] = mapped_column(default=1)


class KnowledgeFavorite(Base):
    __tablename__ = 'knowledge_favorites'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeVisit(Base):
    __tablename__ = 'knowledge_visits'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), primary_key=True)
    visited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class KnowledgeSearchPosting(Base):
    __tablename__ = 'knowledge_search_postings'
    token: Mapped[str] = mapped_column(String(160), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('knowledge_documents.id', ondelete='CASCADE'), primary_key=True, index=True)
    weight: Mapped[int] = mapped_column(Integer)
