"""Knowledge API. Domain service enforces all scopes; API uses platform envelopes."""
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, Query, Request, UploadFile, File, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.api.deps import require_permission
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.knowledge import (SpaceCreate, SpaceUpdate, MemberWrite, FolderWrite, DocumentCreate,
    DraftWrite, Revision, Publish, MoveDocument, Governance, RelationWrite, TemplateWrite,
    ReviewRequest, ReviewDecision)
from app.services.knowledge.service import KnowledgeService, fields
from app.services.knowledge import storage
from app.core.audit_change import record_audit_change

router=APIRouter(prefix='/knowledge',tags=['文档与知识库 Knowledge Center'])

def service(db: Session=Depends(get_db),user: User=Depends(require_permission('knowledge','read'))):
    return KnowledgeService(db,user)

def audit(request,entity,identity,action):
    record_audit_change(request,entity='knowledge_'+entity,entity_id=identity,before=None,after={'action':action})

@router.get('/overview')
def overview(s: KnowledgeService=Depends(service)):
    return ok(s.overview())

@router.get('/users')
def users(keyword: str=Query('',max_length=120),space_id: int|None=Query(None,ge=1),s: KnowledgeService=Depends(service)):
    return ok(s.user_candidates(keyword,space_id))

@router.get('/spaces')
def spaces(page: int=Query(1,ge=1,le=100000),page_size: int=Query(50,ge=1,le=100),archived: bool=False,s: KnowledgeService=Depends(service)):
    return ok(s.spaces(page,page_size,archived))

@router.post('/spaces')
def create_space(body: SpaceCreate,request: Request,s: KnowledgeService=Depends(service)):
    data=s.create_space(body); audit(request,'space',data['id'],'create'); return ok(data)

@router.get('/spaces/{sid}')
def space(sid: int,s: KnowledgeService=Depends(service)):
    return ok(s.space_detail(sid))

@router.put('/spaces/{sid}')
def update_space(sid: int,body: SpaceUpdate,request: Request,s: KnowledgeService=Depends(service)):
    data=s.update_space(sid,body); audit(request,'space',sid,'update'); return ok(data)

@router.delete('/spaces/{sid}')
def delete_space(sid: int,request: Request,s: KnowledgeService=Depends(service)):
    s.delete_space(sid); audit(request,'space',sid,'delete'); return ok()

@router.get('/spaces/{sid}/members')
def members(sid: int,s: KnowledgeService=Depends(service)):
    return ok(s.members(sid))

@router.put('/spaces/{sid}/members')
def member_write(sid: int,body: MemberWrite,request: Request,s: KnowledgeService=Depends(service)):
    s.member_write(sid,body); audit(request,'member',f'{sid}:{body.user_id}','set_'+body.role); return ok()

@router.delete('/spaces/{sid}/members/{uid}')
def member_delete(sid: int,uid: int,request: Request,s: KnowledgeService=Depends(service)):
    s.member_delete(sid,uid); audit(request,'member',f'{sid}:{uid}','remove'); return ok()

@router.get('/spaces/{sid}/folders')
def folders(sid: int,s: KnowledgeService=Depends(service)):
    return ok(s.folders(sid))

@router.post('/spaces/{sid}/folders')
def create_folder(sid: int,body: FolderWrite,request: Request,s: KnowledgeService=Depends(service)):
    data=s.folder_write(sid,body); audit(request,'folder',data['id'],'create'); return ok(data)

@router.put('/spaces/{sid}/folders/{fid}')
def update_folder(sid: int,fid: int,body: FolderWrite,request: Request,s: KnowledgeService=Depends(service)):
    data=s.folder_write(sid,body,fid); audit(request,'folder',fid,'update'); return ok(data)

@router.delete('/spaces/{sid}/folders/{fid}')
def delete_folder(sid: int,fid: int,request: Request,s: KnowledgeService=Depends(service)):
    s.folder_delete(sid,fid); audit(request,'folder',fid,'delete'); return ok()

@router.get('/spaces/{sid}/tags')
def tags(sid: int,s: KnowledgeService=Depends(service)):
    return ok(s.tags(sid))

@router.get('/documents')
@router.get('/search')
def documents(page: int=Query(1,ge=1,le=100000),page_size: int=Query(20,ge=1,le=100),
    q: str=Query('',max_length=160),space_id: int|None=Query(None,ge=1),folder_id: int|None=Query(None,ge=1),
    mode: Literal['all','mine','workspace','review','favorites','recent','trash','archived']='all',
    tag: str|None=Query(None,max_length=64),document_type: str|None=Query(None,max_length=40),
    application_id: int|None=Query(None,ge=1),resource_id: int|None=Query(None,ge=1),
    updated_after: datetime|None=None,s: KnowledgeService=Depends(service)):
    return ok(s.list_documents(page=page,page_size=page_size,q=q,space_id=space_id,folder_id=folder_id,mode=mode,
        tag=tag,document_type=document_type,application_id=application_id,resource_id=resource_id,updated_after=updated_after))

@router.get('/reviews/pending')
def pending_reviews(page: int=Query(1,ge=1,le=100000),page_size: int=Query(20,ge=1,le=100),s: KnowledgeService=Depends(service)):
    return ok(s.pending_publication_reviews(page,page_size))

@router.post('/documents/{did}/reviews')
def request_review(did: int,body: ReviewRequest,request: Request,s: KnowledgeService=Depends(service)):
    data=s.request_publication_review(did,body.revision);audit(request,'review',data['review_id'],'request');return ok(data)

@router.post('/documents/{did}/reviews/{rid}/decision')
def review_decision(did: int,rid: int,body: ReviewDecision,request: Request,s: KnowledgeService=Depends(service)):
    data=s.decide_publication_review(did,rid,body.decision,body.comment)
    audit(request,'review',rid,body.decision);return ok(data)

@router.post('/documents')
def create_document(body: DocumentCreate,request: Request,s: KnowledgeService=Depends(service)):
    data=s.create_document(body); audit(request,'document',data['id'],'create'); return ok(data)

@router.get('/documents/{did}')
def document(did: int,draft: bool=False,inactive: bool=False,s: KnowledgeService=Depends(service)):
    return ok(s.detail(did,draft,inactive))

@router.put('/documents/{did}/draft')
def save_draft(did: int,body: DraftWrite,request: Request,s: KnowledgeService=Depends(service)):
    data=s.save_draft(did,body); audit(request,'document',did,'draft_save'); return ok(data)

@router.post('/documents/{did}/publish')
def publish(did: int,body: Publish,request: Request,s: KnowledgeService=Depends(service)):
    data=s.publish(did,body); audit(request,'document',did,'publish'); return ok(data)

@router.post('/documents/{did}/copy')
def copy(did: int,body: DocumentCreate,request: Request,s: KnowledgeService=Depends(service)):
    data=s.copy(did,body); audit(request,'document',data['id'],'copy'); return ok(data)

@router.post('/documents/{did}/move')
def move(did: int,body: MoveDocument,request: Request,s: KnowledgeService=Depends(service)):
    data=s.move(did,body); audit(request,'document',did,'move'); return ok(data)

@router.put('/documents/{did}/governance')
def governance(did: int,body: Governance,request: Request,s: KnowledgeService=Depends(service)):
    data=s.governance(did,body); audit(request,'document',did,'review_metadata'); return ok(data)

@router.post('/documents/{did}/lifecycle/{action}')
def lifecycle(did: int,action: Literal['archive','delete','restore'],body: Revision,request: Request,s: KnowledgeService=Depends(service)):
    data=s.lifecycle(did,action,body.revision); audit(request,'document',did,action); return ok(data)

@router.delete('/documents/{did}')
def purge(did: int,body: Revision,request: Request,s: KnowledgeService=Depends(service)):
    s.purge(did,body.revision); audit(request,'document',did,'purge'); return ok()

@router.get('/documents/{did}/versions')
def versions(did: int,s: KnowledgeService=Depends(service)):
    return ok(s.versions(did))

@router.get('/documents/{did}/compare')
def compare(did: int,left: int=Query(ge=1),right: int=Query(ge=1),s: KnowledgeService=Depends(service)):
    return ok(s.compare(did,left,right))

@router.get('/documents/{did}/versions/{number}')
def version(did: int,number: int,s: KnowledgeService=Depends(service)):
    v=s.version(did,number)
    return ok({**fields(v,'id number title markdown metadata_snapshot published_by published_at change_note digest'),
        'attachments':s.attachment_list(did,number=number)})

@router.post('/documents/{did}/versions/{number}/restore')
def restore_version(did: int,number: int,body: Revision,request: Request,s: KnowledgeService=Depends(service)):
    data=s.restore_version(did,number,body.revision); audit(request,'version',f'{did}:{number}','restore_to_draft'); return ok(data)

@router.post('/documents/{did}/favorite')
def favorite(did: int,s: KnowledgeService=Depends(service)):
    s.favorite(did,True); return ok()

@router.delete('/documents/{did}/favorite')
def unfavorite(did: int,s: KnowledgeService=Depends(service)):
    s.favorite(did,False); return ok()

@router.post('/documents/{did}/visit')
def visit(did: int,s: KnowledgeService=Depends(service)):
    s.visit(did); return ok()

@router.post('/documents/{did}/relations')
def relation(did: int,body: RelationWrite,request: Request,s: KnowledgeService=Depends(service)):
    data=s.relation_write(did,body); audit(request,'relation',did,'add_'+body.kind); return ok(data)

@router.delete('/documents/{did}/relations/{rid}')
def relation_delete(did: int,rid: int,request: Request,s: KnowledgeService=Depends(service)):
    s.relation_delete(did,rid); audit(request,'relation',rid,'remove'); return ok()

@router.get('/targets/{kind}/{tid}')
def target(kind: Literal['application','resource'],tid: int,s: KnowledgeService=Depends(service)):
    return ok(s.target(kind,tid))

@router.get('/templates')
def templates(s: KnowledgeService=Depends(service)):
    return ok(s.templates())

@router.post('/templates')
def template_create(body: TemplateWrite,request: Request,s: KnowledgeService=Depends(service)):
    data=s.template_write(body); audit(request,'template',data['id'],'create'); return ok(data)

@router.put('/templates/{tid}')
def template_update(tid: int,body: TemplateWrite,request: Request,s: KnowledgeService=Depends(service)):
    data=s.template_write(body,tid); audit(request,'template',tid,'update'); return ok(data)

@router.delete('/templates/{tid}')
def template_delete(tid: int,request: Request,s: KnowledgeService=Depends(service)):
    s.template_delete(tid); audit(request,'template',tid,'delete'); return ok()

@router.post('/documents/{did}/attachments')
def upload(did: int,request: Request,file: UploadFile=File(...),s: KnowledgeService=Depends(service)):
    data=storage.upload(s,did,file); audit(request,'attachment',data['id'],'upload'); return ok(data)

@router.delete('/documents/{did}/attachments/{aid}')
def attachment_delete(did: int,aid: str,request: Request,s: KnowledgeService=Depends(service)):
    storage.delete_attachment(s,did,aid); audit(request,'attachment',aid,'delete'); return ok()

@router.get('/attachments/{aid}')
def download(aid: str,request: Request,version: int|None=Query(None,ge=1),draft: bool=False,inline: bool=False,s: KnowledgeService=Depends(service)):
    attachment,path=storage.authorized_file(s,aid,version,draft); audit(request,'attachment',aid,'download')
    return FileResponse(path,filename=attachment.filename,media_type=attachment.content_type,
        content_disposition_type='inline' if inline and attachment.content_type.startswith('image/') else 'attachment',
        headers={'X-Content-Type-Options':'nosniff','Cache-Control':'no-store, private','Content-Security-Policy':"default-src 'none'; sandbox"})

@router.get('/documents/{did}/export')
def export(did: int,draft: bool=False,s: KnowledgeService=Depends(service)):
    data=s.detail(did,draft)
    content=data['draft'] if draft else data
    return Response(content['markdown'],media_type='text/markdown; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="knowledge-{did}.md"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
