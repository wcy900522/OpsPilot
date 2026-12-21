"""Synthetic-only acceptance setup and migration checks. Refuses non-test DBs."""
import json
import os
from pathlib import Path
import secrets
from sqlalchemy import select,text
from app.core.config import settings
from app.core.security import hash_password
from app.database.session import SessionLocal,engine
from app.database.init_default_data import init_default_roles_and_permissions
from app.models.user import User
from app.models.application import Application
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.operations import OpsResourceGrant
from app.models.knowledge import KnowledgeSpace,KnowledgeSpaceMember,KnowledgeDocument,KnowledgeDraft


def main():
    if settings.postgres_host != '127.0.0.1' or settings.postgres_port != 55439 or settings.postgres_db != 'knowledge_phase1_test':
        raise RuntimeError('Acceptance setup requires this task dedicated database/port')
    report={}
    with engine.connect() as c:
        report['migration_head']=c.execute(text('select version_num from alembic_version')).scalar_one()
        report['knowledge_tables']=c.execute(text("select count(*) from information_schema.tables where table_schema='public' and table_name like 'knowledge_%'")).scalar_one()
        report['immutable_trigger']=c.execute(text("select count(*) from pg_trigger where tgname='knowledge_version_immutable'")).scalar_one()
        report['trigram_index']=c.execute(text("select count(*) from pg_indexes where schemaname='public' and indexname='ix_knowledge_documents_search_text_trgm'")).scalar_one()
    from app.core.crypto import encrypt
    with SessionLocal() as db:
        init_default_roles_and_permissions(db)
        password='KC-test-'+secrets.token_urlsafe(18)+'!9'
        users={}
        for name,role in [('owner','admin'),('editor','operator'),('publisher','operator'),('reader','viewer'),('stranger','operator')]:
            user=User(username=f'knowledge_{name}',full_name={'owner':'验收管理员','editor':'验收编辑者','publisher':'验收发布者','reader':'验收阅读者','stranger':'未授权验收用户'}[name],role=role,password_hash=hash_password(password),is_active=True)
            db.add(user);db.flush();users[name]={'id':user.id,'username':user.username,'password':password}
        app=Application(name='知识验收应用',code='knowledge-acceptance',owner_id=users['owner']['id'])
        account=CloudAccount(name='知识验收资产来源',cloud_type='aliyun',access_key=encrypt('synthetic-noncredential'),secret_key=encrypt('synthetic-noncredential'),status='active')
        db.add_all([app,account]);db.flush()
        resource=CloudResource(account_id=account.id,cloud_type='aliyun',resource_type='ECS',instance_id='kc-acceptance-host',instance_name='知识验收服务器',status='Running',inventory_state='active',region='cn-test')
        db.add(resource);db.flush()
        db.add(OpsResourceGrant(resource_id=resource.id,subject_type='user',subject_id=users['reader']['id'],permission='view',status='active',granted_by=users['owner']['id']))
        db.commit()
        artifact={'users':users,'application_id':app.id,'resource_id':resource.id}
    file=Path('/tmp/knowledge-phase1-acceptance.json');file.write_text(json.dumps(artifact));file.chmod(0o600)
    Path('../output/knowledge-center/migration-check.json').write_text(json.dumps(report,indent=2))
    from PIL import Image, ImageDraw
    image=Image.new('RGB',(360,160),(14,24,36));draw=ImageDraw.Draw(image);draw.rectangle((40,45,145,115),outline=(54,183,232),width=3);draw.rectangle((215,45,320,115),outline=(115,223,178),width=3);draw.line((145,80,215,80),fill=(165,181,200),width=2);image.save('/tmp/knowledge-acceptance-diagram.png')
    print(json.dumps(report))

if __name__=='__main__':main()
