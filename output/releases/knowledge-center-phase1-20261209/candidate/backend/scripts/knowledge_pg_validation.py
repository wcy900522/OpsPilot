"""Real PG transaction, migration trigger and performance evidence (test target only)."""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
from statistics import median
from time import perf_counter
from sqlalchemy import select,text
from sqlalchemy.exc import DBAPIError
from app.core.config import settings
from app.database.session import SessionLocal,engine
from app.models.knowledge import KnowledgeSpace,KnowledgeSpaceMember,KnowledgeDocument,KnowledgeDraft,KnowledgeDocumentVersion
from app.models.user import User
from app.services.knowledge.service import KnowledgeService
from app.schemas.knowledge import SpaceCreate,DocumentCreate,DraftWrite,Publish
from app.services.knowledge.search import DatabaseKnowledgeSearch


def main():
    assert settings.postgres_port==55439 and settings.postgres_db=='knowledge_phase1_test'
    report={}
    with SessionLocal() as db:
        user=db.scalar(select(User).where(User.username=='knowledge_owner'))
        service=KnowledgeService(db,user)
        space=service.create_space(SpaceCreate(name='PostgreSQL 专项验证'))
        sid=space['id']
        doc=service.create_document(DocumentCreate(space_id=sid,title='并发与快照验证'))
        did=doc['id']
        updated=service.save_draft(did,DraftWrite(title='并发与快照验证',markdown='中文检索连接故障 ERR_CONNECTION_RESET 10.0.0.1',revision=1))
        service.publish(did,Publish(revision=updated['draft']['revision'],change_note='PG check'))
        report['immutable_update_blocked']=False
        try:
            with engine.begin() as connection:
                connection.execute(text('UPDATE knowledge_document_versions SET markdown=:body WHERE document_id=:did'),{'body':'tampered','did':did})
        except DBAPIError:report['immutable_update_blocked']=True
        report['immutable_delete_blocked']=False
        try:
            with engine.begin() as connection:
                connection.execute(text('DELETE FROM knowledge_document_versions WHERE document_id=:did'),{'did':did})
        except DBAPIError:report['immutable_delete_blocked']=True
        with SessionLocal() as stale:
            other=KnowledgeService(stale,stale.get(User,user.id))
            before=other.detail(did,draft=True)['draft']['revision']
            service.save_draft(did,DraftWrite(title='当前会话',markdown='新的草稿正文',revision=before))
            from app.core.exceptions import ConflictError
            try:other.save_draft(did,DraftWrite(title='过期会话',markdown='不应写入',revision=before));report['stale_session_blocked']=False
            except ConflictError:report['stale_session_blocked']=True
        # Independent connections race on the same optimistic revision.
        # Exactly one writer/publisher must succeed, with the other returning 409.
        from app.core.exceptions import ConflictError
        uid=user.id
        def race(action,revision):
            barrier=Barrier(2)
            def worker(index):
                with SessionLocal() as session:
                    concurrent=KnowledgeService(session,session.get(User,uid))
                    barrier.wait(timeout=10)
                    try:
                        if action=='save':
                            concurrent.save_draft(did,DraftWrite(title='并发草稿',markdown=f'writer-{index}',revision=revision))
                        else:
                            concurrent.publish(did,Publish(revision=revision,change_note=f'publisher-{index}'))
                        return 'ok'
                    except ConflictError:
                        session.rollback()
                        return 'conflict'
            with ThreadPoolExecutor(max_workers=2) as pool:
                return sorted(pool.map(worker,range(2)))
        db.expire_all()
        current=service.detail(did,draft=True)['draft']['revision']
        db.rollback()
        report['concurrent_save']=race('save',current)
        db.expire_all()
        current=service.detail(did,draft=True)['draft']['revision']
        db.rollback()
        report['concurrent_publish']=race('publish',current)
        report['concurrent_save_blocked']=report['concurrent_save']==['conflict','ok']
        report['concurrent_publish_blocked']=report['concurrent_publish']==['conflict','ok']
        started=perf_counter()
        # Synthetic 1000 published corpus, no production text or credentials.
        for batch in range(10):
            for i in range(100):
                number=batch*100+i
                item=KnowledgeDocument(space_id=sid,owner_id=user.id,created_by=user.id,title=f'数据库运行手册 {number}',markdown=f'中文故障排查，网络连接超时。ERR_CONNECTION_RESET 10.0.0.1 reference{number}',search_text=f'数据库运行手册 {number}\n中文故障排查，网络连接超时。err_connection_reset 10.0.0.1 reference{number}',status='published',published_version=1,document_type='operations')
                db.add(item);db.flush();DatabaseKnowledgeSearch.replace(db,item)
            db.commit()
        report['corpus_documents']=1000
        report['corpus_index_seconds']=round(perf_counter()-started,3)
        durations=[]
        for _ in range(20):
            started=perf_counter();result=service.list_documents(q='连接超时',space_id=sid,page_size=20);durations.append((perf_counter()-started)*1000)
        report['search_count']=result['total'];report['search_samples']=20
        report['search_p50_ms']=round(median(durations),2)
        report['search_p95_ms']=round(sorted(durations)[18],2)
        report['search_max_ms']=round(max(durations),2)
        report['environment']='single CPU quota; PostgreSQL 16 local synthetic test corpus; not production benchmark'
        report['all_checks_passed']=all(report[key] for key in ['immutable_update_blocked','immutable_delete_blocked','stale_session_blocked','concurrent_save_blocked','concurrent_publish_blocked']) and report['search_count']==1000
    Path('../output/knowledge-center/postgres-validation.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    if not report['all_checks_passed']:raise SystemExit(1)

if __name__=='__main__':main()
