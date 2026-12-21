"""Real API acceptance/security tests; isolated DB via the shared fixture."""
from io import BytesIO
import pytest
from sqlalchemy import select, func
from app.models.user import User
from app.models.knowledge import KnowledgeDocumentVersion, KnowledgeSpaceMember, KnowledgeDraft
from app.database.init_default_data import init_default_roles_and_permissions

@pytest.fixture
def kc(db,api_client,auth_header,tmp_path,monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings,'knowledge_storage_dir',str(tmp_path/'files'))
    init_default_roles_and_permissions(db)
    users={}
    for name,role in [('owner','operator'),('editor','operator'),('publisher','operator'),('reader','viewer'),('stranger','operator'),('admin','admin')]:
        user=User(username='kc_'+name,password_hash='unused-test-hash',role=role,is_active=True)
        db.add(user); db.flush(); users[name]=user
    db.commit()
    def call(method,path,user='owner',expected=200,**kwargs):
        response=api_client.request(method,'/api/knowledge'+path,headers=auth_header(users[user]),**kwargs)
        assert response.status_code==expected,(method,path,response.status_code,response.text[:1500])
        return response.json().get('data') if response.headers.get('content-type','').startswith('application/json') else response
    space=call('POST','/spaces',json={'name':'运维知识','team':'平台工程'})
    sid=space['id']
    for name in ['editor','publisher','reader']:
        call('PUT',f'/spaces/{sid}/members',json={'user_id':users[name].id,'role':name})
    return call,users,sid


def make_doc(call,sid,title='数据库故障恢复'):
    return call('POST','/documents',json={'space_id':sid,'title':title})


def save(call,doc,text,title='数据库故障恢复',user='owner'):
    return call('PUT',f"/documents/{doc['id']}/draft",user=user,json={'title':title,'markdown':text,'revision':doc['draft']['revision'],'tags':['数据库'],'document_type':'incident'})


def publish(call,doc):
    return call('POST',f"/documents/{doc['id']}/publish",json={'revision':doc['draft']['revision'],'change_note':'验收发布'})


def test_lifecycle_isolation_versions_search(kc,db):
    call,users,sid=kc
    templates=call('GET','/templates')['items']; assert len(templates)==4
    doc=call('POST','/documents',json={'space_id':sid,'template_id':templates[0]['id'],'title':'数据库故障恢复'})
    assert '前置检查' in doc['draft']['markdown']
    text='## 网络排查\n数据库连接超时，请执行 curl https://example.test:8080\nERR_CONNECTION_RESET 10.0.0.1\n\n| 参数 | 值 |\n|---|---|\n| A | B |\n\n```bash\nsystemctl status nginx\n```\n'
    doc=save(call,doc,text); did=doc['id']
    assert call('GET',f'/documents/{did}?draft=true')['draft']['markdown']==text
    assert db.scalar(select(func.count()).select_from(KnowledgeDocumentVersion))==0
    call('GET',f'/documents/{did}',user='reader',expected=404)
    doc=publish(call,doc); assert doc['published_version']==1
    for q in ['数据库','连接超时','ERR_CONNECTION_RESET','10.0.0.1','systemctl','example.test','网络排查']:
        assert call('GET','/search',params={'q':q},user='reader')['total']==1,q
    draft=call('GET',f'/documents/{did}?draft=true')
    draft=save(call,draft,'只有草稿包含这句 secretword','未发布的新标题')
    assert call('GET',f'/documents/{did}',user='reader')['markdown']==text
    assert 'draft' not in call('GET',f'/documents/{did}',user='reader')
    assert call('GET','/search',params={'q':'secretword'},user='reader')['total']==0
    doc=publish(call,draft); assert doc['published_version']==2
    diff=call('GET',f'/documents/{did}/compare?left=1&right=2'); assert any(x.startswith('+') for x in diff['lines'])
    draft=call('GET',f'/documents/{did}?draft=true')
    restored=call('POST',f'/documents/{did}/versions/1/restore',json={'revision':draft['draft']['revision']})
    assert restored['draft']['markdown']==text
    assert call('GET',f'/documents/{did}',user='reader')['published_version']==2
    assert len(call('GET',f'/documents/{did}/versions'))==2
    doc=publish(call,restored); assert doc['published_version']==3
    deleted=call('POST',f'/documents/{did}/lifecycle/delete',json={'revision':doc['revision']})
    assert call('GET','/documents?mode=trash')['total']==1
    assert call('GET','/search?q=数据库',user='reader')['total']==0
    call('GET',f'/documents/{did}/versions',user='reader',expected=404)
    restored=call('POST',f'/documents/{did}/lifecycle/restore',json={'revision':deleted['revision']})
    assert restored['status']=='draft'
    call('GET',f'/documents/{did}',user='reader',expected=404)


def test_acl_all_derived_paths(kc):
    call,users,sid=kc
    doc=publish(call,save(call,make_doc(call,sid),'机密中文正文'))
    did=doc['id']
    for user in ['reader','editor']:
        call('GET',f'/documents/{did}',user=user)
    for path in [f'/documents/{did}',f'/documents/{did}?draft=true',f'/documents/{did}/versions',f'/documents/{did}/versions/1',f'/documents/{did}/compare?left=1&right=1',f'/documents/{did}/export',f'/spaces/{sid}/folders']:
        call('GET',path,user='stranger',expected=404)
    for path in ['/search?q=机密','/documents?mode=favorites','/documents?mode=recent','/spaces']:
        assert call('GET',path,user='stranger')['total']==0
    call('GET',f'/documents/{did}?draft=true',user='reader',expected=403)
    call('PUT',f'/spaces/{sid}/members',user='editor',json={'user_id':users['stranger'].id,'role':'admin'},expected=404)
    call('POST',f'/documents/{did}/publish',user='editor',json={'revision':1},expected=404)
    call('POST',f'/documents/{did}/favorite',user='reader')
    call('POST',f'/documents/{did}/visit',user='reader')
    assert call('GET','/documents?mode=favorites',user='reader')['total']==1
    assert call('GET','/documents?mode=recent',user='owner')['total']==0
    call('DELETE',f"/spaces/{sid}/members/{users['reader'].id}")
    assert call('GET','/documents?mode=favorites',user='reader')['total']==0
    assert call('GET','/documents?mode=recent',user='reader')['total']==0
    call('GET',f'/documents/{did}',user='reader',expected=404)


def test_folder_cycles_scopes_and_dependencies(kc):
    call,users,sid=kc
    root=call('POST',f'/spaces/{sid}/folders',json={'name':'生产'})
    child=call('POST',f'/spaces/{sid}/folders',json={'name':'数据库','parent_id':root['id']})
    call('PUT',f"/spaces/{sid}/folders/{root['id']}",json={'name':'生产','parent_id':child['id'],'revision':root['revision']},expected=422)
    call('DELETE',f"/spaces/{sid}/folders/{root['id']}",expected=409)
    other=call('POST','/spaces',json={'name':'另一个空间'})
    call('POST',f"/spaces/{other['id']}/folders",json={'name':'跨空间','parent_id':child['id']},expected=422)
    doc=call('POST','/documents',json={'space_id':sid,'folder_id':child['id'],'title':'子目录文档'})
    call('DELETE',f"/spaces/{sid}/folders/{child['id']}",expected=409)
    call('DELETE',f'/spaces/{sid}',expected=409)
    call('PUT',f'/spaces/{sid}',json={'name':'运维知识','revision':1,'archived':True},expected=409)


def test_conflict_governance_favorites_archive(kc):
    call,users,sid=kc
    doc=make_doc(call,sid); stale=doc
    doc=save(call,doc,'复核测试')
    call('PUT',f"/documents/{doc['id']}/draft",json={'title':'过期提交','markdown':'discard','revision':stale['draft']['revision']},expected=409)
    doc=publish(call,doc); did=doc['id']
    doc=call('PUT',f'/documents/{did}/governance',json={'revision':doc['revision'],'owner_id':users['owner'].id,'verified_at':'2025-01-01','review_due':'2025-02-01'})
    assert call('GET','/documents?mode=review')['total']==1
    call('POST',f'/documents/{did}/favorite',user='reader'); call('POST',f'/documents/{did}/visit',user='reader')
    call('POST',f'/documents/{did}/lifecycle/archive',json={'revision':doc['revision']})
    assert call('GET','/documents?mode=favorites',user='reader')['total']==0
    assert call('GET','/overview',user='reader')['stats']['published']==0


def test_attachments_bytes_scope_history_and_bad_uploads(kc):
    call,users,sid=kc; doc=make_doc(call,sid); did=doc['id']
    att=call('POST',f'/documents/{did}/attachments',files={'file':('runbook.txt',b'non-sensitive test attachment','text/plain')})
    aid=att['id']
    call('GET',f'/attachments/{aid}',user='reader',expected=404)
    assert call('GET',f'/attachments/{aid}?draft=true').content==b'non-sensitive test attachment'
    doc=save(call,doc,f"[附件]({att['url']})\n中文正文")
    doc=publish(call,doc)
    assert call('GET',f'/attachments/{aid}',user='reader').headers['cache-control']=='no-store, private'
    call('GET',f'/attachments/{aid}',user='stranger',expected=404)
    call('GET',f'/attachments/{aid}?draft=true',user='reader',expected=403)
    other=make_doc(call,sid)
    call('PUT',f"/documents/{other['id']}/draft",json={'title':'跨文档引用','markdown':f"[a]({att['url']})",'revision':1},expected=422)
    call('DELETE',f'/documents/{did}/attachments/{aid}',expected=409)
    for name,payload,mime in [('payload.svg',b'<svg onload=alert(1)>','image/svg+xml'),('fake.png',b'not a PNG','image/png'),('../escape.txt',b'x','text/plain'),('binary.txt',b'\x00','text/plain'),('script.txt',b'<script>alert(1)</script>','text/plain')]:
        call('POST',f'/documents/{did}/attachments',files={'file':(name,payload,mime)},expected=422)
    draft=call('GET',f'/documents/{did}?draft=true'); draft=save(call,draft,'不再引用附件'); publish(call,draft)
    call('GET',f'/attachments/{aid}',user='reader',expected=404)
    assert call('GET',f'/attachments/{aid}?version=1',user='reader').content==b'non-sensitive test attachment'


def test_templates_seed_idempotent_and_sensitive_audit(kc,db):
    call,users,sid=kc
    init_default_roles_and_permissions(db); db.commit()
    assert len(call('GET','/templates')['items'])==4
    from starlette.requests import Request
    from app.middleware.operation_log import OperationLogMiddleware
    request=Request({'type':'http','path':'/api/knowledge/documents/1/draft','query_string':b'q=secret','headers':[(b'content-type',b'application/json')]})
    params=OperationLogMiddleware._params(request,b'{"title":"sensitive","markdown":"secret-content"}')
    assert 'secret-content' not in str(params) and 'sensitive' not in str(params)


def test_size_limits_and_purge(kc,monkeypatch):
    call,users,sid=kc
    from app.core.config import settings
    doc=make_doc(call,sid); did=doc['id']
    monkeypatch.setattr(settings,'knowledge_max_document_bytes',1024)
    call('PUT',f'/documents/{did}/draft',json={'title':'过大','markdown':'中'*400,'revision':1},expected=422)
    doc=publish(call,save(call,doc,'合法内容'))
    deleted=call('POST',f'/documents/{did}/lifecycle/delete',json={'revision':doc['revision']})
    call('DELETE',f'/documents/{did}',json={'revision':deleted['revision']},expected=403)
    call('DELETE',f'/documents/{did}',user='admin',json={'revision':deleted['revision']})
    call('GET',f'/documents/{did}',user='admin',expected=404)


def test_business_relations_keep_target_scope_and_lifecycle(kc,db):
    from app.models.application import Application
    from app.models.cloud_account import CloudAccount
    from app.models.cloud_resource import CloudResource
    from app.models.operations import OpsResourceGrant
    call,users,sid=kc
    app=Application(name='验收应用',code='kc-test-app',owner_id=users['owner'].id)
    account=CloudAccount(name='验收账号',cloud_type='aliyun',access_key='test-only',secret_key='test-only')
    db.add_all([app,account]);db.flush()
    resource=CloudResource(account_id=account.id,instance_id='kc-test-host',instance_name='验收服务器',cloud_type='aliyun',resource_type='ECS',status='Running',inventory_state='active')
    db.add(resource);db.flush()
    db.add(OpsResourceGrant(resource_id=resource.id,subject_type='user',subject_id=users['owner'].id,permission='view',status='active',granted_by=users['admin'].id))
    db.commit()
    doc=publish(call,save(call,make_doc(call,sid),'应用与资源知识'));did=doc['id']
    call('POST',f'/documents/{did}/relations',json={'kind':'application','target_id':app.id})
    call('POST',f'/documents/{did}/relations',json={'kind':'resource','target_id':resource.id})
    assert len(call('GET',f'/documents/{did}')['relations'])==2
    assert call('GET','/documents',params={'application_id':app.id})['total']==1
    assert call('GET','/documents',params={'resource_id':resource.id})['total']==1
    assert call('GET',f'/documents/{did}',user='reader')['relations']==[]
    call('GET','/documents',params={'resource_id':resource.id},user='reader',expected=404)
    resource.inventory_state='missing';app.lifecycle_status='archived';db.commit()
    assert all(not r['active'] for r in call('GET',f'/documents/{did}')['relations'])
    call('POST',f'/documents/{did}/relations',json={'kind':'resource','target_id':resource.id},expected=409)
    db.delete(resource);db.delete(app);db.commit()
    assert call('GET',f'/documents/{did}')['relations']==[]


def test_upload_raster_and_copy_reference_integrity(kc):
    from PIL import Image
    call,users,sid=kc;doc=make_doc(call,sid);did=doc['id']
    image=BytesIO();Image.new('RGB',(40,30),(30,80,100)).save(image,format='PNG')
    attachment=call('POST',f'/documents/{did}/attachments',files={'file':('diagram.png',image.getvalue(),'image/png')})
    doc=publish(call,save(call,doc,f"![示意图]({attachment['url']})"))
    copied=call('POST',f'/documents/{did}/copy',json={'space_id':sid,'title':'副本'})
    assert copied['id']!=did and attachment['id'] not in copied['draft']['markdown']
    assert copied['attachments'][0]['id']!=attachment['id']
    call('GET',f"/attachments/{copied['attachments'][0]['id']}?draft=true")


def test_pagination_injection_filtering_and_query_count(kc,db):
    from sqlalchemy import event
    call,users,sid=kc
    for i in range(12): publish(call,save(call,make_doc(call,sid,f'搜索测试{i}'),'中文正文 keyword ERR_100'))
    assert call('GET','/search?q=中文&page_size=5&page=2')['total']==12
    assert len(call('GET','/search?q=中文&page_size=5&page=3')['items'])==2
    assert call('GET','/search',params={'q':"%' OR 1=1 --"})['total']==0
    call('GET','/search?page_size=10000',expected=422)
    from app.services.knowledge.service import KnowledgeService
    service=KnowledgeService(db,users['owner']);counts=[]
    def count(*args): counts.append(1)
    event.listen(db.bind,'before_cursor_execute',count)
    try:
        service.list_documents(page_size=1,q='中文');small=len(counts);counts.clear()
        service.list_documents(page_size=12,q='中文');large=len(counts)
    finally:event.remove(db.bind,'before_cursor_execute',count)
    assert small==large and large<=6


def test_request_body_limit_precedes_json_and_multipart(kc,monkeypatch):
    call,users,sid=kc
    from app.core.config import settings
    monkeypatch.setattr(settings,'knowledge_max_document_bytes',1024)
    call('POST','/documents',content=b'x'*70000,expected=413)
    doc=make_doc(call,sid)
    monkeypatch.setattr(settings,'knowledge_max_attachment_bytes',1024)
    call('POST',f"/documents/{doc['id']}/attachments",files={'file':('huge.txt',b'a'*70000,'text/plain')},expected=413)


def test_visibility_requires_explicit_opening_and_never_exposes_drafts(kc):
    call,users,sid=kc;doc=publish(call,save(call,make_doc(call,sid),'公开阅读手册'))
    assert call('GET','/search?q=公开',user='stranger')['total']==0
    space=call('GET',f'/spaces/{sid}')
    call('PUT',f'/spaces/{sid}',json={'name':space['name'],'revision':space['revision'],'visibility':'platform'})
    assert call('GET','/search?q=公开',user='stranger')['total']==1
    call('GET',f"/documents/{doc['id']}?draft=true",user='stranger',expected=404)
    call('POST','/documents',user='stranger',json={'space_id':sid,'title':'无编辑权限'},expected=404)


def test_archived_space_content_remains_manageable(kc):
    call, users, sid = kc
    doc = publish(call, save(call, make_doc(call, sid), '归档内容'))
    did = doc['id']
    archived = call('POST', f'/documents/{did}/lifecycle/archive', json={'revision': doc['revision']})
    space = call('GET', f'/spaces/{sid}')
    space = call('PUT', f'/spaces/{sid}', json={'name': space['name'], 'revision': space['revision'], 'archived': True})
    items = call('GET', '/documents?mode=archived')['items']
    assert [item['id'] for item in items] == [did]
    assert items[0]['space_archived'] is True
    assert call('GET', '/documents?mode=archived', user='stranger')['total'] == 0
    call('GET', '/documents?mode=archived', user='reader', expected=403)
    call('POST', f'/documents/{did}/lifecycle/restore', json={'revision': archived['revision']}, expected=409)
    deleted = call('POST', f'/documents/{did}/lifecycle/delete', json={'revision': archived['revision']})
    assert call('GET', '/documents?mode=trash')['total'] == 1
    call('PUT', f'/spaces/{sid}', json={'name': space['name'], 'revision': space['revision'], 'archived': False})
    restored = call('POST', f'/documents/{did}/lifecycle/restore', json={'revision': deleted['revision']})
    assert restored['status'] == 'draft'
    call('GET', f'/documents/{did}', user='reader', expected=404)


def test_copy_preserves_only_readable_metadata(kc):
    call, users, sid = kc
    doc = save(call, make_doc(call, sid), '发布前的正文')
    copied = call('POST', f"/documents/{doc['id']}/copy", json={'space_id': sid, 'title': '草稿副本'})
    assert copied['draft']['document_type'] == 'incident'
    assert copied['draft']['tags'] == ['数据库']
    doc = publish(call, doc)
    draft = call('GET', f"/documents/{doc['id']}?draft=true")
    call('PUT', f"/documents/{doc['id']}/draft", json={
        'title': '未发布', 'markdown': 'DRAFT_ONLY', 'revision': draft['draft']['revision'],
        'document_type': 'deployment', 'environment': '未公开环境', 'tags': ['未公开标签'],
    })
    copied = call('POST', f"/documents/{doc['id']}/copy", json={'space_id': sid, 'title': '发布副本'})
    assert copied['draft']['document_type'] == 'incident'
    assert copied['draft']['tags'] == ['数据库']
    assert copied['draft']['environment'] == ''
    assert copied['draft']['markdown'] == '发布前的正文'


def test_folder_depth_includes_moved_subtree(kc):
    call, users, sid = kc
    parent = None
    for level in range(30):
        node = call('POST', f'/spaces/{sid}/folders', json={'name': f'层级{level + 1}', 'parent_id': parent})
        if level == 28:
            depth29 = node['id']
        parent = node['id']
    call('POST', f'/spaces/{sid}/folders', json={'name': '第31层', 'parent_id': parent}, expected=422)
    root = call('POST', f'/spaces/{sid}/folders', json={'name': '移动根', 'position': 100})
    child = call('POST', f'/spaces/{sid}/folders', json={'name': '移动子目录', 'parent_id': root['id']})
    call('PUT', f"/spaces/{sid}/folders/{root['id']}", json={
        'name': root['name'], 'parent_id': depth29, 'revision': root['revision'],
    }, expected=422)
    folders = {item['id']: item for item in call('GET', f'/spaces/{sid}/folders')}
    assert folders[root['id']]['parent_id'] is None
    assert folders[child['id']]['parent_id'] == root['id']


def test_template_preserves_markdown_indentation(kc):
    call, users, sid = kc
    markdown = '    systemctl status nginx\n\n段落  \n换行\n'
    template = call('POST', '/templates', user='admin', json={
        'code': 'indentation', 'name': '缩进代码', 'document_type': 'operations', 'markdown': markdown,
    })
    doc = call('POST', '/documents', json={'space_id': sid, 'template_id': template['id']})
    assert doc['draft']['markdown'] == markdown


def test_real_seed_app_permission_remains_action_scoped(kc, db):
    from app.services.rbac_service import RBACService
    call, users, sid = kc
    assert RBACService.check_permission(db, users['reader'].id, 'app', 'read')
    assert not RBACService.check_permission(db, users['reader'].id, 'app', 'delete')
    assert not RBACService.check_permission(db, users['reader'].id, 'app', 'create')


def controlled_document(kc):
    from datetime import date,timedelta
    call,users,sid=kc
    space=call('GET',f'/spaces/{sid}')
    call('PUT',f'/spaces/{sid}',json={'name':space['name'],'revision':space['revision'],'require_publish_review':True})
    doc=save(call,make_doc(call,sid),'受控内容')
    call('PUT',f"/documents/{doc['id']}/governance",json={'revision':doc['revision'],'owner_id':users['owner'].id,
        'verified_at':date.today().isoformat(),'review_due':(date.today()+timedelta(days=30)).isoformat()})
    return call,users,sid,call('GET',f"/documents/{doc['id']}?draft=true")


def test_controlled_publication_requires_independent_current_approval(kc):
    call,users,sid,doc=controlled_document(kc);did=doc['id'];revision=doc['draft']['revision']
    call('POST',f'/documents/{did}/publish',json={'revision':revision,'change_note':'受控发布'},expected=409)
    review=call('POST',f'/documents/{did}/reviews',json={'revision':revision})
    call('POST',f"/documents/{did}/reviews/{review['review_id']}/decision",json={'decision':'approved'},expected=403)
    assert call('GET','/reviews/pending')['total']==0
    assert call('GET','/reviews/pending',user='publisher')['total']==1
    call('POST',f"/documents/{did}/reviews/{review['review_id']}/decision",user='publisher',json={'decision':'approved'})
    call('POST',f'/documents/{did}/publish',json={'revision':revision,'change_note':'异人复核通过'})
    version=call('GET',f'/documents/{did}/versions/1')
    assert version['metadata_snapshot']['reviewed_by']==users['publisher'].id
    assert version['metadata_snapshot']['publication_review_id']==review['review_id']
    call('POST',f'/documents/{did}/publish',json={'revision':revision,'change_note':'重放'},expected=409)


def test_review_invalidated_by_edit_and_reviewer_revocation(kc):
    call,users,sid,doc=controlled_document(kc);did=doc['id']
    review=call('POST',f'/documents/{did}/reviews',json={'revision':doc['draft']['revision']})
    revised=save(call,doc,'批准期间的新内容')
    call('POST',f"/documents/{did}/reviews/{review['review_id']}/decision",user='publisher',json={'decision':'approved'},expected=409)
    review=call('POST',f'/documents/{did}/reviews',json={'revision':revised['draft']['revision']})
    call('POST',f"/documents/{did}/reviews/{review['review_id']}/decision",user='publisher',json={'decision':'approved'})
    call('DELETE',f"/spaces/{sid}/members/{users['publisher'].id}")
    call('POST',f'/documents/{did}/publish',json={'revision':revised['draft']['revision'],'change_note':'失效批准'},expected=409)


def test_review_does_not_leak_draft_state_and_all_contributors_cannot_approve(kc):
    call,users,sid,doc=controlled_document(kc);did=doc['id']
    review=call('POST',f'/documents/{did}/reviews',json={'revision':doc['draft']['revision']})
    call('POST',f"/documents/{did}/reviews/{review['review_id']}/decision",user='publisher',json={'decision':'approved'})
    published=call('POST',f'/documents/{did}/publish',json={'revision':doc['draft']['revision'],'change_note':'test'})
    reader=call('GET',f'/documents/{did}',user='reader')
    assert reader['publication_review']['draft_revision'] is None
    doc=call('GET',f'/documents/{did}?draft=true')
    doc=save(call,doc,'发布者编辑',user='publisher');doc=save(call,doc,'再次编辑',user='owner')
    review=call('POST',f'/documents/{did}/reviews',json={'revision':doc['draft']['revision']})
    call('POST',f"/documents/{did}/reviews/{review['review_id']}/decision",user='publisher',json={'decision':'approved'},expected=403)


def test_controlled_policy_cannot_be_disabled_and_metadata_changes_invalidate(kc):
    call,users,sid,doc=controlled_document(kc);did=doc['id']
    space=call('GET',f'/spaces/{sid}')
    call('PUT',f'/spaces/{sid}',json={'name':space['name'],'revision':space['revision'],'require_publish_review':False},expected=409)
    review=call('POST',f'/documents/{did}/reviews',json={'revision':doc['draft']['revision']})
    call('POST',f"/documents/{did}/reviews/{review['review_id']}/decision",user='publisher',json={'decision':'approved'})
    call('PUT',f'/documents/{did}/governance',json={'revision':doc['revision'],'owner_id':users['owner'].id})
    call('POST',f'/documents/{did}/publish',json={'revision':doc['draft']['revision'],'change_note':'无治理信息'},expected=409)
