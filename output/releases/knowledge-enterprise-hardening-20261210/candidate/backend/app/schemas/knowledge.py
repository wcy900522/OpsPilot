"""Strict bounded knowledge requests; unknown write fields are never accepted."""
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal['admin', 'publisher', 'editor', 'reader']
DocType = Literal['general', 'deployment', 'incident', 'change', 'postmortem', 'architecture', 'configuration', 'operations', 'backup']

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class SpaceCreate(StrictModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field('', max_length=4000)
    icon: Literal['Collection','FolderOpened','Reading','Document','Tools','Box'] = 'Collection'
    team: str = Field('', max_length=120)
    visibility: Literal['private','members','platform'] = 'private'
    require_publish_review: bool = False
    owner_id: int | None = Field(None, ge=1)

class SpaceUpdate(SpaceCreate):
    revision: int = Field(ge=1)
    archived: bool = False

class MemberWrite(StrictModel):
    user_id: int = Field(ge=1)
    role: Role

class FolderWrite(StrictModel):
    name: str = Field(min_length=1, max_length=120)
    parent_id: int | None = Field(None, ge=1)
    position: int = Field(0, ge=0, le=100000)
    revision: int | None = Field(None, ge=1)

class DraftWrite(StrictModel):
    title: str = Field(min_length=1, max_length=240)
    # Preserve Markdown whitespace (line breaks / indented code).
    markdown: str = Field('', max_length=524288)
    document_type: DocType = 'general'
    environment: str = Field('', max_length=120)
    tags: list[str] = Field(default_factory=list, max_length=20)
    revision: int = Field(ge=1)

    @field_validator('tags')
    @classmethod
    def valid_tags(cls, value):
        result = list(dict.fromkeys(v.strip() for v in value))
        if any(not v or len(v) > 64 for v in result):
            raise ValueError('标签应为 1–64 字符')
        return result

    @field_validator('markdown', mode='before')
    @classmethod
    def preserve_markdown(cls, value):
        return value

    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)

class DocumentCreate(StrictModel):
    space_id: int = Field(ge=1)
    folder_id: int | None = Field(None, ge=1)
    title: str = Field('未命名文档', min_length=1, max_length=240)
    template_id: int | None = Field(None, ge=1)

class Revision(StrictModel):
    revision: int = Field(ge=1)

class Publish(Revision):
    change_note: str = Field('', max_length=500)

class MoveDocument(Revision):
    space_id: int = Field(ge=1)
    folder_id: int | None = Field(None, ge=1)

class Governance(Revision):
    owner_id: int = Field(ge=1)
    verified_at: date | None = None
    review_due: date | None = None

class ReviewRequest(Revision):
    pass

class ReviewDecision(StrictModel):
    decision: Literal['approved','rejected']
    comment: str = Field('', max_length=500)

    @field_validator('comment')
    @classmethod
    def rejection_requires_reason(cls, value, info):
        if info.data.get('decision') == 'rejected' and not value.strip():
            raise ValueError('驳回时必须填写原因')
        return value


class RelationWrite(StrictModel):
    kind: Literal['application','resource']
    target_id: int = Field(ge=1)

class TemplateWrite(StrictModel):
    # Markdown is a source document: leading indentation and trailing line
    # breaks are meaningful and must survive the API round trip.
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)
    code: str = Field(pattern=r'^[a-z][a-z0-9_-]{0,63}$')
    name: str = Field(min_length=1, max_length=120)
    document_type: DocType
    markdown: str = Field(max_length=524288)
    revision: int | None = Field(None, ge=1)

    @field_validator('code', 'name', 'document_type', mode='before')
    @classmethod
    def strip_metadata(cls, value):
        return value.strip() if isinstance(value, str) else value
