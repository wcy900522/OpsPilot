"""Explicit rollback only: restore prior application and index, retain schema/data."""
import hashlib,json,os,subprocess,time,http.client
from datetime import datetime,timezone
from pathlib import Path
root=Path('/work/my_cmdb/cloudcmdb');out=Path(__file__).resolve().parent
record=json.loads((out/'release.json').read_text());backup=Path(record['backup_directory']);fallback=backup/'runtime-before/backend'
index=backup/'frontend-before/index.html';live=Path(record['live_directory'])
assert hashlib.sha256(index.read_bytes()).hexdigest()==record['before_index_sha256']
assert (fallback/'alembic/versions/0013_knowledge_center_phase1.py').exists(),'Retained migration head is required'
subprocess.run(['systemctl','stop','infracontrolhub-scheduler.service','infracontrolhub-api.service'],check=True)
for unit in ['infracontrolhub-api','infracontrolhub-scheduler']:
 path=Path('/etc/systemd/system')/(unit+'.service.d/knowledge-release.conf')
 temp=path.with_suffix('.next');temp.write_text(f'[Service]\nWorkingDirectory={fallback}\nEnvironment=PYTHONPATH=.\n');os.replace(temp,path)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','start','infracontrolhub-api.service','infracontrolhub-scheduler.service'],check=True)
for attempt in range(60):
 try:
  conn=http.client.HTTPConnection('127.0.0.1',8000,timeout=5);conn.request('GET','/api/health/ready');r=conn.getresponse()
  data=json.loads(r.read());conn.close()
  if r.status==200 and data['data']['status']=='healthy':break
 except Exception:pass
 time.sleep(2)
else:raise RuntimeError('Prior application did not become healthy; frontend entry retained')
temp=live/'.index.rollback.html';temp.write_bytes(index.read_bytes());temp.chmod(0o644);os.replace(temp,live/'index.html')
receipt={'at':datetime.now(timezone.utc).isoformat(),'application_restored':str(fallback),'schema_retained':'0013_knowledge_center_phase1','index_sha256':record['before_index_sha256']}
(out/'rollback-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print('Previous application/index restored; schema 0013 and all knowledge data retained')
