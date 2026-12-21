"""Knowledge service. Authorization lives here, including derived content paths."""
from __future__ import annotations
from datetime import date, datetime, timezone
import difflib
import hashlib
import json
import re
from sqlalchemy import and_, case, delete, exists, func, or_, select, update
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.core.config import settings
from app.models.knowledge import (
    KnowledgeSpace as Space, KnowledgeSpaceMember as Member, KnowledgeFolder as Folder,
    KnowledgeDocument as Document, KnowledgeDraft as Draft, KnowledgeDocumentVersion as Version,
    KnowledgePublicationReview as PublicationReview,
    KnowledgeAttachment as Attachment, KnowledgeVersionAttachment as VersionAttachment,
    KnowledgeTag as Tag, KnowledgeDocumentTag as DocumentTag, KnowledgeRelation as Relation,
    KnowledgeTemplate as Template, KnowledgeFavorite as Favorite, KnowledgeVisit as Visit,
    KnowledgeSearchPosting as Posting,
)
from app.models.user import User
from app.models.role import Role
from app.models.permission import Permission
from app.models.role import role_permission_association
from app.models.application import Application
from app.models.cloud_resource import CloudResource
from app.services.rbac_service import RBACService
from app.services.knowledge.search import DatabaseKnowledgeSearch, normalize, tokens

ROLE_LEVEL = {'reader':1, 'editor':2, 'publisher':3, 'admin':4}
ATTACHMENT_PATTERN = re.compile(r'/api/knowledge/attachments/([a-f0-9]{32})')


def fields(row, names):
    return {name: getattr(row, name) for name in names.split()}


class KnowledgeService:
    def __init__(self, db, user):
        self.db, self.user = db, user
        self.admin = user.role == 'admin' and user.is_active
        self.permissions = set(db.scalars(select(Permission.action).join(role_permission_association,
            role_permission_association.c.permission_id == Permission.id).join(Role,
            Role.id == role_permission_association.c.role_id).where(Role.code == user.role, Permission.resource == 'knowledge')))
        self.require('read')

    def allowed(self, action):
        return self.user.is_active and (self.admin or action in self.permissions)

    def require(self, action):
        if not self.allowed(action):
            raise PermissionDeniedError('缺少知识中心操作权限')

    def space_scope(self, minimum='reader'):
        if self.admin:
            return Space.id > 0
        roles = [role for role, level in ROLE_LEVEL.items() if level >= ROLE_LEVEL[minimum]]
        return or_(Space.visibility == 'platform' if minimum == 'reader' else False, Space.owner_id == self.user.id, exists(select(Member.space_id).where(
            Member.space_id == Space.id, Member.user_id == self.user.id, Member.role.in_(roles))))

    def space_ids(self, minimum='reader', archived=False):
        query=select(Space.id).where(self.space_scope(minimum))
        return query if archived is None else query.where(Space.archived == archived)

    def space(self, sid, minimum='reader', action=None, archived=False, lock=False):
        if action:
            self.require(action)
        query = select(Space).where(Space.id == sid, self.space_scope(minimum))
        if not archived:
            query = query.where(Space.archived.is_(False))
        if lock:
            query = query.with_for_update()
        space = self.db.scalar(query.execution_options(populate_existing=True))
        if not space:
            raise NotFoundError('知识空间不存在或无权访问')
        return space

    def role(self, space):
        if self.admin or space.owner_id == self.user.id:
            return 'admin'
        return self.db.scalar(select(Member.role).where(Member.space_id == space.id, Member.user_id == self.user.id)) or ('reader' if space.visibility == 'platform' else None)

    def capabilities(self, space, role=None):
        level = ROLE_LEVEL.get(role if role is not None else self.role(space), 0)
        return { 'write': level >= 2 and self.allowed('write'),
                 'publish': level >= 3 and self.allowed('publish'),
                 'manage': level >= 4 and self.allowed('manage'),
                 'purge': level >= 4 and self.allowed('purge') }

    @staticmethod
    def requires_publication_review(space):
        return space.visibility == 'platform' or bool(space.require_publish_review)

    @staticmethod
    def draft_digest(draft):
        value = {
            'title': draft.title,
            'markdown': draft.markdown,
            'document_type': draft.document_type,
            'environment': draft.environment,
            'tags': list(draft.tags or []),
        }
        return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    def document(self, did, minimum='reader', action=None, allow_inactive=False, lock=False):
        doc = self.db.scalar(select(Document).where(Document.id == did).with_for_update() if lock else select(Document).where(Document.id == did))
        if not doc:
            raise NotFoundError('文档不存在或无权访问')
        self.space(doc.space_id, minimum, action, archived=allow_inactive, lock=lock)
        if doc.status in ('deleted','archived') and not allow_inactive:
            raise NotFoundError('文档已归档或删除')
        if doc.status == 'draft':
            if not self.allowed('write'):
                raise NotFoundError('文档不存在或无权访问')
            self.space(doc.space_id, 'editor', 'write')
        if allow_inactive and doc.status in ('deleted','archived'):
            self.space(doc.space_id, 'publisher', 'publish', archived=True)
        return doc

    @staticmethod
    def check_revision(row, revision):
        if row.revision != revision:
            raise ConflictError('内容已被其他会话更新，请重新载入后合并', details={'current_revision': row.revision})

    def valid_owner(self, uid, sid=None):
        if not self.db.scalar(select(User.id).where(User.id == uid, User.is_active.is_(True))):
            raise ValidationError('负责人必须是有效平台用户')
        if sid:
            space = self.db.get(Space, sid)
            if space.owner_id != uid and not self.db.get(Member, (sid, uid)):
                raise ValidationError('文档负责人必须是空间成员')

    def spaces(self, page=1, page_size=50, archived=False):
        stmt = select(Space).where(self.space_scope(), Space.archived == archived)
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = self.db.scalars(stmt.order_by(Space.updated_at.desc(), Space.id).offset((page-1)*page_size).limit(page_size)).all()
        counts = dict(self.db.execute(select(Document.space_id, func.count()).where(Document.space_id.in_([s.id for s in rows]), Document.status == 'published').group_by(Document.space_id)).all())
        member_roles=dict(self.db.execute(select(Member.space_id,Member.role).where(Member.user_id==self.user.id,Member.space_id.in_([s.id for s in rows]))).all())
        result = []
        for space in rows:
            result.append({**fields(space, 'id name description icon team visibility require_publish_review owner_id archived revision'),
                'document_count': counts.get(space.id,0), 'capabilities':self.capabilities(space,'admin' if self.admin or space.owner_id==self.user.id else member_roles.get(space.id,'reader'))})
        return {'items':result,'total':total,'page':page,'page_size':page_size}

    def create_space(self, data):
        self.require('space_create')
        values = data.model_dump(); values['owner_id'] = values['owner_id'] or self.user.id
        self.valid_owner(values['owner_id'])
        if values['visibility']=='platform':values['require_publish_review']=True
        space = Space(**values); self.db.add(space); self.db.flush()
        self.db.add(Member(space_id=space.id,user_id=self.user.id,role='admin'))
        if space.owner_id != self.user.id:
            self.db.add(Member(space_id=space.id,user_id=space.owner_id,role='admin'))
        self.db.commit()
        return self.space_detail(space.id)

    def space_detail(self, sid):
        space = self.space(sid, archived=True)
        return {**fields(space, 'id name description icon team visibility require_publish_review owner_id archived revision'),
                'capabilities':self.capabilities(space)}

    def update_space(self, sid, data):
        space = self.space(sid,'admin','manage',archived=True,lock=True)
        self.check_revision(space,data.revision); self.valid_owner(data.owner_id or space.owner_id)
        if space.require_publish_review and not data.require_publish_review:
            raise ConflictError('受控空间的异人复核不能通过空间更新关闭')
        if data.archived and self.db.scalar(select(Document.id).where(Document.space_id == sid,Document.status.in_(['draft','published'])).limit(1)):
            raise ConflictError('请先归档空间中的有效文档')
        for key,value in data.model_dump(exclude={'revision','owner_id'}).items():
            setattr(space,key,value)
        if space.visibility=='platform':space.require_publish_review=True
        space.owner_id = data.owner_id or space.owner_id
        space.revision += 1; self.db.commit()
        return self.space_detail(sid)

    def delete_space(self,sid):
        space = self.space(sid,'admin','manage',archived=True,lock=True)
        if self.db.scalar(select(Document.id).where(Document.space_id == sid).limit(1)) or self.db.scalar(select(Folder.id).where(Folder.space_id == sid).limit(1)):
            raise ConflictError('空间仍有目录或文档（含回收站），请保留或先迁移依赖')
        self.db.delete(space); self.db.commit()

    def members(self,sid):
        self.space(sid,'admin','manage',archived=True)
        rows = self.db.execute(select(Member,User.username,User.full_name).join(User,User.id == Member.user_id).where(Member.space_id == sid).order_by(Member.user_id).limit(1000)).all()
        return [{'user_id':m.user_id,'role':m.role,'name':name or username} for m,username,name in rows]

    def member_write(self,sid,data):
        self.space(sid,'admin','manage',lock=True); self.valid_owner(data.user_id)
        member = self.db.get(Member,(sid,data.user_id))
        if member: member.role = data.role
        else: self.db.add(Member(space_id=sid,**data.model_dump()))
        self.db.commit()

    def member_delete(self,sid,uid):
        space = self.space(sid,'admin','manage',lock=True)
        if uid == space.owner_id: raise ConflictError('请先转移空间负责人')
        member = self.db.get(Member,(sid,uid))
        if member: self.db.delete(member)
        self.db.commit()

    def user_candidates(self,keyword,sid=None):
        if sid: self.space(sid,'admin','manage')
        else: self.require('space_create')
        rows = self.db.scalars(select(User).where(User.is_active.is_(True),or_(User.username.contains(keyword,autoescape=True),User.full_name.contains(keyword,autoescape=True))).order_by(User.id).limit(50))
        return [{'id':u.id,'name':u.full_name or u.username} for u in rows]

    def folders(self,sid):
        self.space(sid)
        rows=self.db.scalars(select(Folder).where(Folder.space_id == sid).order_by(Folder.position,Folder.id).limit(1001)).all()
        if len(rows)>1000: raise ValidationError('目录过多，请联系管理员拆分空间')
        return [fields(f,'id space_id parent_id name position revision') for f in rows]

    def folder_write(self,sid,data,fid=None):
        self.space(sid,'editor','write',lock=True)  # serializes tree writes per space
        folder = self.db.get(Folder,fid) if fid else None
        if fid and (not folder or folder.space_id != sid): raise NotFoundError('目录不存在')
        if folder:
            self.check_revision(folder,data.revision)
        elif self.db.scalar(select(func.count()).select_from(Folder).where(Folder.space_id == sid))>=1000:
            raise ValidationError('每空间最多 1000 个目录')
        parent = data.parent_id; seen=set()
        while parent:
            if parent == fid or parent in seen: raise ValidationError('不能形成循环目录')
            seen.add(parent)
            node=self.db.get(Folder,parent)
            if not node or node.space_id != sid: raise ValidationError('父目录不属于目标空间')
            parent=node.parent_id
            # The new node itself occupies one level below every ancestor.
            if len(seen) >= 30: raise ValidationError('目录最多 30 层')
        if folder:
            # A move must fit the whole existing subtree under the new parent.
            frontier=[folder.id]; height=1
            while frontier:
                children=list(self.db.scalars(select(Folder.id).where(Folder.parent_id.in_(frontier))))
                if not children: break
                frontier=children; height+=1
                if len(seen) + height > 30: raise ValidationError('目录子树超过 30 层')
        if not folder:
            folder=Folder(space_id=sid); self.db.add(folder)
        for key,value in data.model_dump(exclude={'revision'}).items(): setattr(folder,key,value)
        if fid: folder.revision+=1
        self.db.flush()
        # Normalize sibling positions under the space lock, so repeated drag
        # operations cannot collapse to equal sort keys at the first item.
        siblings=list(self.db.scalars(select(Folder).where(Folder.space_id==sid,
            Folder.parent_id == data.parent_id, Folder.id != folder.id).order_by(Folder.position,Folder.id)))
        at=next((i for i,item in enumerate(siblings) if item.position>=data.position),len(siblings))
        siblings.insert(at,folder)
        for i,item in enumerate(siblings):
            if item.position != i*10:
                item.position=i*10
                if item.id != folder.id:item.revision+=1
        self.db.commit()
        return fields(folder,'id space_id parent_id name position revision')

    def folder_delete(self,sid,fid):
        self.space(sid,'editor','write',lock=True)
        folder=self.db.get(Folder,fid)
        if not folder or folder.space_id != sid: raise NotFoundError('目录不存在')
        if self.db.scalar(select(Folder.id).where(Folder.parent_id == fid).limit(1)) or self.db.scalar(select(Document.id).where(Document.folder_id == fid).limit(1)):
            raise ConflictError('目录仍有子目录或文档，请先移动')
        self.db.delete(folder); self.db.commit()

    def check_folder(self,sid,fid):
        if fid and not self.db.scalar(select(Folder.id).where(Folder.id == fid,Folder.space_id == sid)):
            raise ValidationError('目录不属于目标空间')

    def create_document(self,data):
        self.space(data.space_id,'editor','write',lock=True); self.check_folder(data.space_id,data.folder_id)
        template=self.db.get(Template,data.template_id) if data.template_id else None
        if data.template_id and not template: raise NotFoundError('模板不存在')
        doc=Document(space_id=data.space_id,folder_id=data.folder_id,owner_id=self.user.id,created_by=self.user.id)
        self.db.add(doc); self.db.flush()
        self.db.add(Draft(document_id=doc.id,title=data.title,markdown=template.markdown if template else '',
                          document_type=template.document_type if template else 'general',edited_by=self.user.id))
        self.db.commit()
        return self.detail(doc.id, draft=True)

    def validate_content(self,markdown,did=None):
        if len(markdown.encode('utf-8'))>settings.knowledge_max_document_bytes:
            raise ValidationError('文档超过配置的字节上限')
        if len(tokens(markdown)) > settings.knowledge_max_index_terms:
            raise ValidationError('文档技术词数量超过索引上限，请拆分文档')
        refs=set(ATTACHMENT_PATTERN.findall(markdown))
        if refs and did:
            found=set(self.db.scalars(select(Attachment.id).where(Attachment.id.in_(refs),Attachment.document_id == did)))
            if found != refs: raise ValidationError('正文引用了其他文档附件或不存在的附件')
        return refs

    def save_draft(self,did,data):
        doc=self.document(did,'editor','write',lock=True)
        draft=self.db.get(Draft,did)
        self.validate_content(data.markdown,did)
        if not data.title.strip(): raise ValidationError('标题不能为空')
        # Conditional update prevents lost writes on SQLite as well as PG.
        values=data.model_dump(exclude={'revision'}); values.update(revision=data.revision+1,edited_by=self.user.id,updated_at=datetime.now(timezone.utc),
            contributors=sorted(set((draft.contributors or [])+[draft.edited_by,self.user.id])-{None}))
        if not draft: raise NotFoundError('草稿不存在')
        result=self.db.execute(update(Draft).where(Draft.document_id == did,Draft.revision == data.revision).values(**values))
        if result.rowcount != 1: raise ConflictError('草稿已被其他会话更新，请导出本地内容后重新载入')
        doc.updated_at=datetime.now(timezone.utc); doc.revision+=1
        self.db.commit(); self.db.expire_all()
        return self.detail(did,draft=True)

    def publish(self,did,data):
        doc=self.document(did,'publisher','publish',lock=True)
        draft=self.db.get(Draft,did); self.check_revision(draft,data.revision)
        space=self.space(doc.space_id,'publisher','publish',lock=True)
        if self.requires_publication_review(space):
            approval=self.db.scalar(select(PublicationReview).where(
                PublicationReview.document_id==did,
                PublicationReview.draft_revision==draft.revision,
                PublicationReview.draft_digest==self.draft_digest(draft),
                PublicationReview.status=='approved',
                PublicationReview.space_id==doc.space_id,
                PublicationReview.space_revision==space.revision,
                PublicationReview.document_revision==doc.revision,
                PublicationReview.reviewed_by!=PublicationReview.requested_by,
            ).order_by(PublicationReview.id.desc()).limit(1))
            if not approval or not self.valid_reviewer(approval,doc,draft,space):
                raise ConflictError('该知识空间要求另一位发布者先批准当前草稿版本',details={'review_required':True,'draft_revision':draft.revision})
            if not data.change_note.strip():raise ValidationError('受控发布必须填写变更说明')
            if not doc.verified_at or not doc.review_due or doc.review_due<=date.today():
                raise ConflictError('请先填写验证日期和未来的复核期限，再提交复核')
        refs=self.validate_content(draft.markdown,did)
        number=doc.published_version+1
        version=Version(document_id=did,number=number,title=draft.title,markdown=draft.markdown,
            metadata_snapshot={'document_type':draft.document_type,'environment':draft.environment,'tags':draft.tags,
                'owner_id':doc.owner_id,'verified_at':str(doc.verified_at) if doc.verified_at else None,
                'review_due':str(doc.review_due) if doc.review_due else None,
                'publication_review_id':approval.id if self.requires_publication_review(space) else None,
                'reviewed_by':approval.reviewed_by if self.requires_publication_review(space) else None},
            published_by=self.user.id,change_note=data.change_note,
            digest=hashlib.sha256((draft.title+'\n'+draft.markdown).encode()).hexdigest(),
            summary=DatabaseKnowledgeSearch.snippet(draft.markdown)[:500])
        self.db.add(version); self.db.flush()
        for aid in refs: self.db.add(VersionAttachment(version_id=version.id,attachment_id=aid))
        doc.title,doc.markdown=draft.title,draft.markdown
        doc.document_type,doc.environment=draft.document_type,draft.environment
        doc.search_text=normalize(doc.title+'\n'+doc.markdown)
        doc.published_version=number; doc.status='published'; doc.revision+=1
        draft.contributors=[]
        draft.revision+=1  # publishing consumes the draft revision; stale retries conflict
        doc.updated_at=datetime.now(timezone.utc)
        self.set_tags(doc,draft.tags)
        DatabaseKnowledgeSearch.replace(self.db,doc)
        self.db.commit()
        return self.detail(did)

    def valid_reviewer(self,review,doc,draft,space):
        if not review.reviewed_by or review.reviewed_by in set((draft.contributors or [])+[draft.edited_by,review.requested_by]):
            return False
        reviewer=self.db.get(User,review.reviewed_by)
        if not reviewer or not reviewer.is_active:return False
        if not RBACService.check_permission(self.db,reviewer.id,'knowledge','publish'):return False
        return reviewer.role=='admin' or space.owner_id==reviewer.id or self.db.scalar(select(Member.role).where(
            Member.space_id==space.id,Member.user_id==reviewer.id)) in ('publisher','admin')

    def review_state(self,did,inactive=False):
        doc=self.document(did,allow_inactive=inactive)
        space=self.space(doc.space_id,archived=inactive)
        caps=self.capabilities(space)
        result={'required':self.requires_publication_review(space),'draft_revision':None,'status':None,'review_id':None,
            'requested_by':None,'requested_at':None,'reviewed_by':None,'reviewed_at':None,
            'decision_note':'','can_publish':False,'can_decide':False}
        if not caps['write'] or inactive:return result
        draft=self.db.get(Draft,did)
        approval=self.db.scalar(select(PublicationReview).where(
            PublicationReview.document_id==did,PublicationReview.draft_revision==draft.revision)) if draft else None
        if approval:
            current=(approval.space_id==doc.space_id and approval.space_revision==space.revision and
                approval.document_revision==doc.revision and approval.draft_digest==self.draft_digest(draft))
            result.update(status=approval.status if current else 'stale',review_id=approval.id,requested_by=approval.requested_by,
                requested_at=approval.requested_at,reviewed_by=approval.reviewed_by,reviewed_at=approval.reviewed_at,
                decision_note=approval.decision_note)
            result['can_decide']=current and approval.status=='pending' and caps['publish'] and self.user.id not in set(
                (draft.contributors or [])+[draft.edited_by,approval.requested_by])
        result['draft_revision']=draft.revision if draft else None
        result['can_publish']=caps['publish'] and (not result['required'] or bool(draft and approval and
            result['status']=='approved' and self.valid_reviewer(approval,doc,draft,space)))
        return result

    def request_publication_review(self,did,revision):
        doc=self.document(did,'editor','write',lock=True)
        draft=self.db.get(Draft,did);self.check_revision(draft,revision)
        space=self.space(doc.space_id,'editor','write',lock=True)
        if not self.requires_publication_review(space):
            raise ConflictError('当前知识空间无需发布复核')
        if not doc.verified_at or not doc.review_due or doc.review_due<=date.today():
            raise ConflictError('请先维护验证日期和未来的复核期限')
        previous=self.db.scalar(select(PublicationReview).where(
            PublicationReview.document_id==did,PublicationReview.draft_revision==draft.revision))
        if previous:
            current=(previous.document_revision==doc.revision and previous.space_id==space.id and previous.space_revision==space.revision)
            if current and previous.status!='rejected':raise ConflictError('当前草稿版本已有复核记录')
            draft.revision+=1;doc.revision+=1
        review=PublicationReview(document_id=did,draft_revision=draft.revision,draft_digest=self.draft_digest(draft),requested_by=self.user.id,
            document_revision=doc.revision,space_id=doc.space_id,space_revision=space.revision)
        self.db.add(review);self.db.commit();self.db.refresh(review)
        return self.review_state(did)

    def pending_publication_reviews(self,page=1,page_size=50):
        self.require('publish')
        stmt=select(PublicationReview,Document.title,Document.space_id,Space.name,User.username,Draft.title).join(
            Document,Document.id==PublicationReview.document_id).join(Space,Space.id==Document.space_id).join(
            User,User.id==PublicationReview.requested_by).join(Draft,Draft.document_id==Document.id).where(
                PublicationReview.status=='pending',PublicationReview.requested_by!=self.user.id,
                PublicationReview.draft_revision==Draft.revision,PublicationReview.document_revision==Document.revision,
                PublicationReview.space_id==Document.space_id,PublicationReview.space_revision==Space.revision,Document.status.in_(['draft','published']),
                Document.space_id.in_(self.space_ids('publisher')))
        total=self.db.scalar(select(func.count()).select_from(stmt.subquery()))
        rows=self.db.execute(stmt.order_by(PublicationReview.requested_at,PublicationReview.id).offset((page-1)*page_size).limit(page_size)).all()
        return {'items':[{'review_id':r.id,'document_id':r.document_id,'draft_revision':r.draft_revision,
            'title':draft_title,'space_id':sid,'space_name':space_name,'requested_by':r.requested_by,
            'requester':requester,'requested_at':r.requested_at} for r,title,sid,space_name,requester,draft_title in rows],
            'total':total,'page':page,'page_size':page_size}

    def decide_publication_review(self,did,review_id,decision,comment=''):
        doc=self.document(did,'publisher','publish',lock=True)
        draft=self.db.get(Draft,did)
        review=self.db.scalar(select(PublicationReview).where(
            PublicationReview.id==review_id,PublicationReview.document_id==did).with_for_update())
        if not review:raise NotFoundError('复核申请不存在')
        if self.user.id in set((draft.contributors or [])+[draft.edited_by,review.requested_by]):
            raise PermissionDeniedError('申请人或参与编辑者不能复核自己的草稿')
        if review.status!='pending':raise ConflictError('该复核申请已处理')
        space=self.space(doc.space_id,'publisher','publish',lock=True)
        if not draft or draft.revision!=review.draft_revision or self.draft_digest(draft)!=review.draft_digest or (
            review.space_id!=doc.space_id or review.space_revision!=space.revision or review.document_revision!=doc.revision):
            raise ConflictError('申请复核的草稿已变化，请提交最新版本')
        if decision not in ('approved','rejected'):raise ValidationError('复核决定无效')
        if decision=='rejected' and not comment.strip():raise ValidationError('驳回时必须填写原因')
        review.status=decision;review.reviewed_by=self.user.id;review.reviewed_at=datetime.now(timezone.utc);review.decision_note=comment.strip()
        self.db.commit()
        return self.review_state(did)

    def set_tags(self,doc,names):
        self.db.execute(delete(DocumentTag).where(DocumentTag.document_id == doc.id))
        for name in names:
            tag=self.db.scalar(select(Tag).where(Tag.space_id == doc.space_id,Tag.name == name))
            if not tag:
                tag=Tag(space_id=doc.space_id,name=name); self.db.add(tag); self.db.flush()
            self.db.add(DocumentTag(document_id=doc.id,tag_id=tag.id))

    def tags(self,sid):
        self.space(sid)
        # Only labels attached to readable published content; unused labels private.
        return self.db.scalars(select(Tag.name).join(DocumentTag,DocumentTag.tag_id == Tag.id).join(Document,Document.id == DocumentTag.document_id)
            .where(Tag.space_id == sid,Document.status == 'published').distinct().order_by(Tag.name).limit(300)).all()

    def detail(self,did,draft=False,inactive=False):
        doc=self.document(did,'editor' if draft else 'reader','write' if draft else None,allow_inactive=inactive)
        space=self.space(doc.space_id,archived=inactive)
        result=fields(doc,'id space_id folder_id owner_id title markdown document_type environment status published_version revision created_at updated_at verified_at review_due')
        result.update(space_name=space.name,capabilities=self.capabilities(space),tags=self.db.scalars(select(Tag.name).join(DocumentTag,DocumentTag.tag_id == Tag.id).where(DocumentTag.document_id == did)).all())
        result['publication_review']=self.review_state(did,inactive=inactive)
        if draft or doc.status == 'draft':
            content=self.db.get(Draft,did)
            result['draft']=fields(content,'title markdown document_type environment tags revision updated_at edited_by')
        result['is_favorite']=self.db.get(Favorite,(self.user.id,did)) is not None
        result['relations']=self.relations(did)
        result['attachments']=[] if doc.status in ('deleted','archived') else self.attachment_list(did,draft=draft or doc.status == 'draft')
        return result

    def list_documents(self,*,page=1,page_size=20,q='',space_id=None,folder_id=None,mode='all',status='published',tag=None,document_type=None,application_id=None,resource_id=None,updated_after=None):
        scope=self.space_ids()
        if mode in ('mine','workspace') and self.allowed('write'):
            base=or_(and_(Document.status == 'published',Document.space_id.in_(scope)),
                     and_(Document.status == 'draft',Document.space_id.in_(self.space_ids('editor'))))
        elif mode in ('trash','archived'):
            self.require('publish')
            # Governance and recycle-bin views must remain usable while a space
            # itself is archived.  The space manager can restore the space first.
            archived_scope=self.space_ids('publisher', archived=None)
            base=and_(Document.status == ('deleted' if mode=='trash' else 'archived'),Document.space_id.in_(archived_scope))
        else: base=and_(Document.status == 'published',Document.space_id.in_(scope))
        stmt=select(Document).where(base)
        if space_id: stmt=stmt.where(Document.space_id == space_id)
        if folder_id is not None: stmt=stmt.where(Document.folder_id == folder_id)
        if mode=='mine': stmt=stmt.where(Document.owner_id == self.user.id)
        if mode=='review': stmt=stmt.where(or_(Document.review_due <= date.today(),Document.review_due.is_(None),Document.verified_at.is_(None)))
        if mode=='favorites': stmt=stmt.join(Favorite,Favorite.document_id == Document.id).where(Favorite.user_id == self.user.id)
        if mode=='recent': stmt=stmt.join(Visit,Visit.document_id == Document.id).where(Visit.user_id == self.user.id)
        if document_type: stmt=stmt.where(Document.document_type == document_type)
        if updated_after: stmt=stmt.where(Document.updated_at >= updated_after)
        if tag: stmt=stmt.where(Document.id.in_(select(DocumentTag.document_id).join(Tag,Tag.id == DocumentTag.tag_id).where(Tag.name == tag)))
        for kind,tid in [('application',application_id),('resource',resource_id)]:
            if tid:
                self.target(kind,tid)
                stmt=stmt.where(Document.id.in_(select(Relation.document_id).where(getattr(Relation,kind+'_id') == tid)))
        ranked=DatabaseKnowledgeSearch.ranked(q) if q else None
        if q:
            # Search always uses the published projection, even in workspace mode.
            stmt=stmt.where(Document.status == 'published')
            if ranked is None: stmt=stmt.where(Document.id < 0)
            else:
                stmt=stmt.join(ranked,ranked.c.document_id == Document.id)
                for word in re.findall(r'[\u3400-\u9fff]+|[a-z0-9][a-z0-9_.:/@+\-]*',normalize(q)):
                    stmt=stmt.where(Document.search_text.contains(word,autoescape=True))
        total=self.db.scalar(select(func.count()).select_from(stmt.subquery()))
        if ranked is not None: stmt=stmt.order_by(ranked.c.rank.desc())
        if mode=='recent': stmt=stmt.order_by(Visit.visited_at.desc())
        rows=self.db.scalars(stmt.order_by(Document.updated_at.desc(),Document.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
        ids=[d.id for d in rows]
        # Batch all list projections: no per-document lookups.
        spaces={s.id:s for s in self.db.scalars(select(Space).where(Space.id.in_({d.space_id for d in rows})))}
        drafts={d.document_id:d for d in self.db.scalars(select(Draft).where(Draft.document_id.in_([d.id for d in rows if d.status=='draft'])))}
        tagmap={}
        for did,name in self.db.execute(select(DocumentTag.document_id,Tag.name).join(Tag,Tag.id==DocumentTag.tag_id).where(DocumentTag.document_id.in_(ids))): tagmap.setdefault(did,[]).append(name)
        items=[]
        for doc in rows:
            item=fields(doc,'id space_id folder_id title status document_type owner_id published_version updated_at review_due revision')
            content=drafts.get(doc.id)
            if content: item.update(title=content.title,document_type=content.document_type)
            space=spaces[doc.space_id]
            item.update(space_name=space.name,space_archived=space.archived,tags=tagmap.get(doc.id,[]),snippet=DatabaseKnowledgeSearch.snippet(content.markdown if content else doc.markdown,q))
            items.append(item)
        return {'items':items,'total':total,'page':page,'page_size':page_size}

    def overview(self):
        visible=Document.space_id.in_(self.space_ids())
        current=date.today().replace(day=1)
        stats=dict(zip(['published','updated_this_month','review_due'],self.db.execute(select(
            func.count(Document.id),func.sum(case((Document.updated_at >= current,1),else_=0)),
            func.sum(case((Document.review_due <= date.today(),1),else_=0))).where(visible,Document.status == 'published')).one()))
        stats={key:value or 0 for key,value in stats.items()}
        stats['spaces']=self.db.scalar(select(func.count()).select_from(self.space_ids().subquery()))
        return {'stats':stats,'spaces':self.spaces(page_size=8)['items'],
                'updated':self.list_documents(page_size=6)['items'],
                'recent':self.list_documents(mode='recent',page_size=6)['items'],
                'favorites':self.list_documents(mode='favorites',page_size=6)['items'],
                'templates':self.templates()['items'],
                'capabilities':{a:self.allowed(a) for a in ['space_create','template_manage','write']}}

    def versions(self,did):
        doc=self.document(did)
        if not doc.published_version: return []
        return [fields(v,'id number title published_by published_at change_note digest summary') for v in self.db.scalars(select(Version).where(Version.document_id == did).order_by(Version.number.desc()).limit(200))]

    def version(self,did,number):
        self.document(did)
        v=self.db.scalar(select(Version).where(Version.document_id == did,Version.number == number))
        if not v: raise NotFoundError('版本不存在')
        return v

    def compare(self,did,left,right):
        a,b=self.version(did,left),self.version(did,right)
        return {'left':left,'right':right,'lines':list(difflib.unified_diff((a.title+'\n'+a.markdown).splitlines(),(b.title+'\n'+b.markdown).splitlines(),fromfile=f'v{left}',tofile=f'v{right}',lineterm=''))}

    def restore_version(self,did,number,revision):
        doc=self.document(did,'publisher','publish',lock=True)
        draft=self.db.get(Draft,did); self.check_revision(draft,revision)
        version=self.version(did,number)
        draft.title,draft.markdown=version.title,version.markdown
        for key in ['document_type','environment','tags']: setattr(draft,key,version.metadata_snapshot[key])
        draft.contributors=sorted(set((draft.contributors or [])+[draft.edited_by,self.user.id])-{None})
        draft.revision+=1; draft.edited_by=self.user.id; draft.updated_at=datetime.now(timezone.utc)
        doc.revision+=1; self.db.commit()
        return self.detail(did,draft=True)

    def lifecycle(self,did,action,revision):
        doc=self.document(did,'publisher','publish',allow_inactive=True,lock=True)
        self.check_revision(doc,revision)
        if action=='archive':
            if doc.status not in ('draft','published'): raise ConflictError('仅有效文档可以归档')
            doc.previous_status=doc.status; doc.status='archived'
        elif action=='delete':
            if doc.status=='deleted': raise ConflictError('文档已在回收站')
            doc.previous_status=doc.status; doc.status='deleted'; doc.deleted_at=datetime.now(timezone.utc)
        elif action=='restore':
            if doc.status not in ('deleted','archived'): raise ConflictError('文档不在回收站或归档中')
            if self.space(doc.space_id, archived=True).archived:
                raise ConflictError('请先解除知识空间归档，再恢复文档')
            # All restoration paths reopen a draft; publication stays explicit.
            doc.status='draft'
            doc.deleted_at=None; doc.previous_status=None
        else: raise ValidationError('不支持的生命周期操作')
        doc.revision+=1; DatabaseKnowledgeSearch.replace(self.db,doc)
        self.db.commit()
        return fields(doc,'id status revision')

    def purge(self,did,revision):
        doc=self.document(did,'admin','purge',allow_inactive=True,lock=True); self.check_revision(doc,revision)
        if doc.status != 'deleted': raise ConflictError('只能永久删除回收站中的文档')
        # Remove cross-references before the two independent FK cascades.
        self.db.execute(delete(VersionAttachment).where(VersionAttachment.version_id.in_(select(Version.id).where(Version.document_id == did))))
        # FK cascades remove DB rows; bytes are retained for delayed GC/backup.
        self.db.delete(doc); self.db.commit()

    def move(self,did,data):
        doc=self.document(did,'publisher','publish',lock=True); self.check_revision(doc,data.revision)
        origin=self.space(doc.space_id)
        destination=self.space(data.space_id,'publisher','publish',lock=True)
        if self.requires_publication_review(origin) and not self.requires_publication_review(destination):
            raise ConflictError('受控文档只能移动到同样要求复核的空间')
        self.check_folder(data.space_id,data.folder_id)
        names=self.db.scalars(select(Tag.name).join(DocumentTag,DocumentTag.tag_id == Tag.id).where(DocumentTag.document_id == did)).all()
        doc.space_id,doc.folder_id=data.space_id,data.folder_id
        # Owner must retain membership in the destination; transfers are explicit.
        self.valid_owner(doc.owner_id,data.space_id)
        doc.revision+=1; self.set_tags(doc,names); self.db.commit()
        return self.detail(did)

    def copy(self,did,data):
        source=self.document(did)
        self.space(data.space_id,'editor','write',lock=True); self.check_folder(data.space_id,data.folder_id)
        from app.services.knowledge.storage import clone_attachments
        doc=Document(space_id=data.space_id,folder_id=data.folder_id,owner_id=self.user.id,created_by=self.user.id)
        self.db.add(doc); self.db.flush()
        markdown=source.markdown
        source_type, source_environment, source_tags = source.document_type, source.environment, []
        if source.status=='draft':
            source_draft=self.db.get(Draft,did)
            markdown=source_draft.markdown
            source_type, source_environment, source_tags = source_draft.document_type, source_draft.environment, list(source_draft.tags or [])
        else:
            source_tags=list(self.db.scalars(select(Tag.name).join(DocumentTag,DocumentTag.tag_id == Tag.id).where(DocumentTag.document_id == did)))
        if ATTACHMENT_PATTERN.search(markdown): markdown=clone_attachments(self,source,doc,markdown)
        self.db.add(Draft(document_id=doc.id,title=data.title,markdown=markdown,document_type=source_type,
                          environment=source_environment,tags=source_tags,edited_by=self.user.id))
        self.db.commit(); return self.detail(doc.id,draft=True)

    def governance(self,did,data):
        doc=self.document(did,'publisher','publish',lock=True); self.check_revision(doc,data.revision)
        self.valid_owner(data.owner_id,doc.space_id)
        if data.verified_at and data.verified_at>date.today(): raise ValidationError('最后验证日期不能在未来')
        if data.verified_at and data.review_due and data.review_due<data.verified_at: raise ValidationError('复核日期不能早于验证日期')
        for key,value in data.model_dump(exclude={'revision'}).items(): setattr(doc,key,value)
        doc.revision+=1; self.db.commit(); return self.detail(did)

    def favorite(self,did,active):
        doc=self.document(did)
        if doc.status != 'published': raise ValidationError('只能收藏已发布文档')
        row=self.db.get(Favorite,(self.user.id,did))
        if active and not row: self.db.add(Favorite(user_id=self.user.id,document_id=did))
        if not active and row: self.db.delete(row)
        self.db.commit()

    def visit(self,did):
        doc=self.document(did)
        if doc.status != 'published': return
        row=self.db.get(Visit,(self.user.id,did))
        if row: row.visited_at=datetime.now(timezone.utc)
        else: self.db.add(Visit(user_id=self.user.id,document_id=did))
        self.db.flush()
        keep=select(Visit.document_id).where(Visit.user_id == self.user.id).order_by(Visit.visited_at.desc(),Visit.document_id.desc()).limit(100)
        self.db.execute(delete(Visit).where(Visit.user_id == self.user.id,Visit.document_id.not_in(keep)))
        self.db.commit()

    def templates(self):
        return {'items':[fields(t,'id code name document_type markdown builtin revision') for t in self.db.scalars(select(Template).order_by(Template.id).limit(200))],
                'can_manage':self.allowed('template_manage')}

    def template_write(self,data,tid=None):
        self.require('template_manage'); self.validate_content(data.markdown)
        if ATTACHMENT_PATTERN.search(data.markdown): raise ValidationError('全局模板不能引用私有文档附件')
        template=self.db.get(Template,tid) if tid else None
        if tid and not template: raise NotFoundError('模板不存在')
        if template:
            self.check_revision(template,data.revision)
            if template.builtin and template.code != data.code:
                raise ConflictError('内置模板的稳定标识不能修改')
        if self.db.scalar(select(Template.id).where(Template.code == data.code,Template.id != (tid or 0))): raise ConflictError('模板标识已存在')
        if not template: template=Template(builtin=False); self.db.add(template)
        for key,value in data.model_dump(exclude={'revision'}).items(): setattr(template,key,value)
        if tid: template.revision+=1
        self.db.commit(); return fields(template,'id revision')

    def template_delete(self,tid):
        self.require('template_manage'); template=self.db.get(Template,tid)
        if not template: raise NotFoundError('模板不存在')
        if template.builtin: raise ConflictError('内置模板保留用于初始化一致性，可编辑内容')
        self.db.delete(template); self.db.commit()

    def target(self,kind,tid):
        from app.services.finops_service import FinOpsService
        if kind=='application':
            if not RBACService.check_permission(self.db,self.user.id,'app','read'): raise NotFoundError('关联对象不可见')
            _,ids=FinOpsService.data_scope(self.db,user_id=self.user.id,role=self.user.role)
            if ids is not None and tid not in ids: raise NotFoundError('关联对象不可见')
            obj=self.db.get(Application,tid)
            if not obj: raise NotFoundError('关联对象不存在')
            active=obj.lifecycle_status not in ('archived','retired','deleted') and obj.status not in ('archived','deleted','inactive')
            return {'id':tid,'kind':kind,'name':obj.name,'type':'应用','active':active}
        if kind=='resource':
            if not RBACService.check_permission(self.db,self.user.id,'cloud_resource','view') or not RBACService.check_resource_access(self.db,self.user,tid,'view'): raise NotFoundError('关联对象不可见')
            obj=self.db.get(CloudResource,tid)
            if not obj: raise NotFoundError('关联对象不存在')
            from app.services.resource_visibility import resource_display_condition
            visible=self.db.scalar(select(CloudResource.id).where(CloudResource.id==tid,resource_display_condition()))
            active=bool(visible) and obj.inventory_state == 'active' and (obj.status or '').lower() not in ('deleted','terminated','released','archived')
            return {'id':tid,'kind':kind,'name':obj.instance_name or obj.instance_id,'type':obj.resource_type,'active':active}
        raise ValidationError('关联类型无效')

    def relations(self,did):
        result=[]
        for r in self.db.scalars(select(Relation).where(Relation.document_id == did).order_by(Relation.id).limit(100)):
            try: item=self.target('application' if r.application_id else 'resource',r.application_id or r.resource_id)
            except (NotFoundError,PermissionDeniedError): continue
            result.append({**item,'relation_id':r.id})
        return result

    def relation_write(self,did,data):
        self.document(did,'publisher','publish',lock=True)
        target=self.target(data.kind,data.target_id)
        if not target['active']: raise ConflictError('目标已归档或失效，不能新增关联')
        column=getattr(Relation,data.kind+'_id')
        existing=self.db.scalar(select(Relation.id).where(Relation.document_id == did,column == data.target_id))
        if not existing:
            if self.db.scalar(select(func.count()).select_from(Relation).where(Relation.document_id == did))>=100: raise ValidationError('文档最多关联 100 个对象')
            self.db.add(Relation(document_id=did,**{data.kind+'_id':data.target_id})); self.db.commit()
        return self.relations(did)

    def relation_delete(self,did,rid):
        self.document(did,'publisher','publish',lock=True)
        relation=self.db.scalar(select(Relation).where(Relation.id == rid,Relation.document_id == did))
        if relation:
            self.target('application' if relation.application_id else 'resource',relation.application_id or relation.resource_id)
            self.db.delete(relation)
        self.db.commit()

    def attachment_list(self,did,draft=False,number=None):
        doc=self.document(did,'editor' if draft else 'reader','write' if draft else None)
        stmt=select(Attachment).where(Attachment.document_id == did)
        if not draft:
            stmt=stmt.join(VersionAttachment,VersionAttachment.attachment_id == Attachment.id).join(Version,Version.id == VersionAttachment.version_id).where(Version.document_id == did,Version.number == (number or doc.published_version))
        return [fields(a,'id filename content_type size created_at') for a in self.db.scalars(stmt.order_by(Attachment.created_at).limit(settings.knowledge_max_attachments_per_document))]
