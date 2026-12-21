"""Consistent PostgreSQL snapshot + immutable attachment archive; no credentials in logs.

Invoked as root by a bounded systemd service. Configuration is read from the
running release and CLI arguments. Never restores or drops a production DB.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import time

BUNDLE_NAME = re.compile(r'^backup-\d{8}T\d{6}Z-[a-f0-9]{8}$')

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def write_json(path,data):
    temp=path.with_name('.'+path.name+'.next')
    with temp.open('w') as f:
        os.chmod(temp,0o600);json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    temp.replace(path)

def verify(bundle):
    manifest=json.loads((bundle/'manifest.json').read_text())
    for name in ['database.dump','attachments.tar']:
        path=bundle/name
        if path.is_symlink() or digest(path)!=manifest['files'][name]:raise ValueError('Backup checksum mismatch')
    with tarfile.open(bundle/'attachments.tar','r') as archive:
        members=archive.getmembers()
        expected={item['id']:item for item in manifest['attachments']}
        if len(members)!=len(expected) or {m.name for m in members}!=set(expected):raise ValueError('Attachment manifest mismatch')
        for member in members:
            if not member.isfile() or not re.fullmatch('[a-f0-9]{32}',member.name):raise ValueError('Unsafe attachment entry')
            value=archive.extractfile(member);h=hashlib.sha256()
            for chunk in iter(lambda:value.read(1024*1024),b''):h.update(chunk)
            if h.hexdigest()!=expected[member.name]['digest'] or member.size!=expected[member.name]['size']:raise ValueError('Attachment integrity mismatch')
    return manifest

def prune(directory,days,minimum=4):
    candidates=sorted((p for p in directory.iterdir() if p.is_dir() and not p.is_symlink() and BUNDLE_NAME.fullmatch(p.name)),reverse=True)
    cutoff=datetime.now(timezone.utc)-timedelta(days=days)
    for path in candidates[minimum:]:
        manifest=json.loads((path/'manifest.json').read_text())
        if datetime.fromisoformat(manifest['completed_at'])<cutoff:shutil.rmtree(path)

def create(args):
    from uuid import uuid4
    from sqlalchemy import text
    from app.database.session import engine
    from app.core.config import settings
    directory=args.directory.resolve();directory.mkdir(parents=True,exist_ok=True,mode=0o700);directory.chmod(0o700)
    started=time.monotonic();now=datetime.now(timezone.utc)
    name='backup-'+now.strftime('%Y%m%dT%H%M%SZ')+'-'+uuid4().hex[:8]
    staging=directory/('.'+name);staging.mkdir(mode=0o700)
    manifest={'started_at':now.isoformat(),'container':args.container,'offsite_verified':False,'attachments':[]}
    try:
        with engine.connect().execution_options(isolation_level='REPEATABLE READ') as conn:
            conn.exec_driver_sql('SET TRANSACTION READ ONLY')
            conn.exec_driver_sql("SET LOCAL statement_timeout = '10s'")
            snapshot=conn.scalar(text('SELECT pg_export_snapshot()'))
            manifest['schema_revision']=conn.scalar(text('SELECT version_num FROM alembic_version'))
            attachments=conn.execute(text('SELECT id,size,digest FROM knowledge_attachments ORDER BY id')).mappings().all()
            # Preserve all referenced bytes before dump; deletion is delayed GC.
            storage=Path(settings.knowledge_storage_dir).resolve()
            with tarfile.open(staging/'attachments.tar','w') as archive:
                os.chmod(staging/'attachments.tar',0o600)
                for row in attachments:
                    if not re.fullmatch('[a-f0-9]{32}',row['id']):raise ValueError('Invalid attachment identity')
                    path=storage/row['id']
                    if path.is_symlink() or not path.is_file():raise ValueError('Referenced attachment unavailable')
                    if path.stat().st_size!=row['size'] or digest(path)!=row['digest']:raise ValueError('Referenced attachment changed')
                    archive.add(path,arcname=row['id'],recursive=False)
                    manifest['attachments'].append(dict(row))
            with (staging/'database.dump').open('wb') as dump:
                os.chmod(staging/'database.dump',0o600)
                command=['docker','exec',args.container,'pg_dump','-U',settings.postgres_user,'-d',settings.postgres_db,
                    '--no-owner','--no-acl','--format=custom','--snapshot='+snapshot]
                subprocess.run(command,stdout=dump,stderr=subprocess.PIPE,check=True,timeout=1800)
                dump.flush();os.fsync(dump.fileno())
        with (staging/'database.dump').open('rb') as dump:
            subprocess.run(['docker','exec','-i',args.container,'pg_restore','--list'],stdin=dump,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,check=True,timeout=120)
        manifest.update(completed_at=datetime.now(timezone.utc).isoformat(),duration_seconds=round(time.monotonic()-started,2),
            files={n:digest(staging/n) for n in ['database.dump','attachments.tar']},document_count=None)
        write_json(staging/'manifest.json',manifest);verify(staging)
        staging.rename(directory/name)
        parent=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(parent)
        finally:os.close(parent)
        write_json(directory/'status.json',{'status':'ok','last_success':manifest['completed_at'],'bundle':name,
            'duration_seconds':manifest['duration_seconds'],'attachment_count':len(attachments),'offsite_verified':False})
        prune(directory,args.retention_days)
        print(json.dumps({'backup':name,'verified':True,'attachments':len(attachments),'offsite_verified':False}))
        return directory/name
    except Exception as exc:
        # No command strings or exception details: DB errors may contain secrets.
        status={'status':'failed','failed_at':datetime.now(timezone.utc).isoformat(),'error_type':type(exc).__name__}
        try:
            old=json.loads((directory/'status.json').read_text());status['last_success']=old.get('last_success')
        except (OSError,ValueError):pass
        write_json(directory/'status.json',status)
        print(json.dumps(status));raise RuntimeError('Backup failed; previous complete bundles retained') from None

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['create','verify','health'])
    parser.add_argument('--directory',type=Path,default=Path('/work/my_cmdb/backups/knowledge-scheduled'))
    parser.add_argument('--container',default='cloudcmdb-pg')
    parser.add_argument('--retention-days',type=int,default=30)
    parser.add_argument('--max-age-hours',type=int,default=8)
    parser.add_argument('--bundle',type=Path)
    args=parser.parse_args()
    if args.retention_days<1 or args.max_age_hours<1:parser.error('Positive retention and age required')
    if args.command=='verify':
        if not args.bundle:parser.error('--bundle required')
        verify(args.bundle);print('Backup and attachment checksums verified');return
    if args.command=='health':
        status=json.loads((args.directory/'status.json').read_text())
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(status['last_success'])).total_seconds()/3600 if status.get('last_success') else float('inf')
        print(json.dumps({'status':status['status'],'age_hours':round(age,2),'offsite_verified':status.get('offsite_verified',False)}))
        if status['status']!='ok' or age>args.max_age_hours:raise SystemExit(1)
        return
    args.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (args.directory/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);create(args)

if __name__=='__main__':main()
