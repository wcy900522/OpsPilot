"""Knowledge index rebuild and private orphan inspection. Dry-run by default.

No knowledge content is deleted by an application rollback. This tool never
removes referenced attachments or documents. Apply only after a verified backup.
"""
import argparse
from datetime import datetime,timezone
from pathlib import Path
from sqlalchemy import select
from app.database.session import SessionLocal
from app.models.knowledge import KnowledgeAttachment, KnowledgeDocument
from app.core.config import settings
from app.services.knowledge.search import DatabaseKnowledgeSearch
from app.services.knowledge.storage import lock_attachment_snapshot, root


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['rebuild-index','orphan-files'])
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with SessionLocal() as db:
        if args.command=='rebuild-index':
            last=0;count=0
            while True:
                rows=db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.id>last).order_by(KnowledgeDocument.id).limit(100).with_for_update()).all()
                if not rows:break
                for doc in rows:
                    if args.apply:DatabaseKnowledgeSearch.replace(db,doc)
                    last=doc.id;count+=1
                if args.apply:db.commit()
            print(f'documents={count}; applied={args.apply}')
            return
        cutoff=datetime.now(timezone.utc).timestamp()-settings.knowledge_orphan_retention_days*86400
        if args.apply:
            lock_attachment_snapshot(db)
        count=0
        for path in root().iterdir():
            if path.is_symlink() or not path.is_file() or len(path.name)!=32 or path.stat().st_mtime>=cutoff:continue
            if db.get(KnowledgeAttachment,path.name):continue
            count+=1
            if args.apply:path.unlink()
        if args.apply:
            db.commit()
        print(f'expired_unreferenced_files={count}; applied={args.apply}')

if __name__=='__main__':main()
