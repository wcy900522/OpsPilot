"""Release the verified candidate, retaining knowledge data on application rollback."""
from datetime import datetime,timezone
import hashlib,http.client,json,os,shutil,subprocess,time
from pathlib import Path
root=Path('/work/my_cmdb/cloudcmdb');out=root/'output/releases/knowledge-center-phase1-20261209'
record=json.loads((out/'candidate.json').read_text());candidate=Path(record['candidate_directory']);backup=Path(record['backup_directory']);live=Path(record['live_directory']);fallback=backup/'runtime-before/backend'
python=root/'backend/venv/release-20261102/bin/python';vendor=out/'python-deps'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def write(path,content):
 path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_name('.'+path.name+'.next');temp.write_bytes(content);os.replace(temp,path)
def service(action):subprocess.run(['systemctl',action,'infracontrolhub-api.service','infracontrolhub-scheduler.service'],check=True)
def override(where,new=False):
 for unit in ['infracontrolhub-api','infracontrolhub-scheduler']:
  content=f'[Service]\nWorkingDirectory={where}\nEnvironment=PYTHONPATH=.:{vendor}\nEnvironment=KNOWLEDGE_STORAGE_DIR={root}/backend/data/knowledge-attachments\n'
  write(Path('/etc/systemd/system')/(unit+'.service.d/knowledge-release.conf'),content.encode())
 subprocess.run(['systemctl','daemon-reload'],check=True)
def get(path,expected=200):
 c=http.client.HTTPConnection('127.0.0.1',80,timeout=15)
 try:
  c.request('GET',path,headers={'Host':'129.211.221.190','Cache-Control':'no-cache'});r=c.getresponse();data=r.read();assert r.status==expected,(path,r.status);return data
 finally:c.close()
def ready():
 for attempt in range(50):
  try:
   if json.loads(get('/api/health/ready'))['data']['status']=='healthy':return
  except Exception:pass
  time.sleep(2)
 raise RuntimeError('API readiness timeout')
def app(code,where,logname):
 with (out/logname).open('a') as log:
  subprocess.run(['runuser','-u','opspilot','--','env',f'PYTHONPATH=.:{vendor}',str(python),'-c',code],cwd=where,stdout=log,stderr=subprocess.STDOUT,check=True)
for path,digest in record['source_sha256'].items():assert sha(candidate/path)==digest,path
for path,digest in record['candidate_manifest'].items():assert sha(candidate/'frontend/dist'/path)==digest,path
assert sha(live/'index.html')==record['before_index_sha256']
ready()
# Seed and permissions are changed only after the new migration commits.
app("from app.database.session import engine;from sqlalchemy import text\nwith engine.connect() as c:\n c.exec_driver_sql('SET TRANSACTION READ ONLY');assert c.scalar(text('select version_num from alembic_version'))=='0012_shared_ssh_credentials'",fallback,'preflight.log')
app(Path('/tmp/opspilot-build-69f03af-dIwmlYgN/check_queues.py').read_text(),fallback,'preflight.log')
# A final consistent logical backup immediately precedes the release window.
private=backup/'database';private.mkdir(exist_ok=True);private.chmod(0o700)
with (private/'release-before.dump').open('wb') as f:
 os.chmod(f.name,0o600);subprocess.run(['docker','exec','cloudcmdb-pg','pg_dump','-U','cloudcmdb','-d','cloudcmdb','--no-owner','--no-acl','-Fc'],stdout=f,check=True)
# Upload immutable assets first; keep prior files for still-open browser sessions.
for path in record['candidate_manifest']:
 if path=='index.html':continue
 source=candidate/'frontend/dist'/path;dest=live/path
 if not dest.exists() or sha(dest)!=sha(source):write(dest,source.read_bytes());dest.chmod(0o644)
storage=root/'backend/data/knowledge-attachments';storage.mkdir(exist_ok=True,mode=0o700);shutil.chown(storage,user='opspilot',group='opspilot');storage.chmod(0o700)
stopped=False;migrated=False
try:
 stopped=True;service('stop')
 app("from alembic.config import Config;from alembic import command;command.upgrade(Config('alembic.ini'),'0013_knowledge_center_phase1')",candidate/'backend','production-migration.log')
 migrated=True
 # The previous application accepts the additive schema without importing new
 # routes/models; keep the new migration head for its startup version guard.
 shutil.copy2(candidate/'backend/alembic/versions/0013_knowledge_center_phase1.py',fallback/'alembic/versions/0013_knowledge_center_phase1.py')
 app("from app.database.init_db import assert_schema_current;assert_schema_current()\nfrom app.database.session import SessionLocal\nfrom app.database.init_default_data import init_default_roles_and_permissions\nwith SessionLocal() as db:init_default_roles_and_permissions(db)\nfrom PIL import Image\nprint('schema, RBAC/templates and Pillow ready')",candidate/'backend','production-migration.log')
 override(candidate/'backend',True);service('start');ready()
 for path in ['/api/knowledge/overview','/api/knowledge/spaces','/api/knowledge/templates','/api/knowledge/documents']:
  get(path,401)
 write(live/'index.html',(candidate/'frontend/dist/index.html').read_bytes());(live/'index.html').chmod(0o644)
 for path in ['/','/knowledge/overview','/knowledge/spaces','/knowledge/documents','/applications','/cmdb/assets']:
  assert hashlib.sha256(get(path)).hexdigest()==record['released_index_sha256'],path
 for path,digest in record['candidate_manifest'].items():assert hashlib.sha256(get('/'+path)).hexdigest()==digest,path
 service('is-active')
 record.update(deployment_complete=True,published_at=datetime.now(timezone.utc).isoformat())
 record['verification'].update(api_ready=True,scheduler_active=True,anonymous_401_verified=True,static_files_verified=len(record['candidate_manifest']))
 record['database_backup_sha256']=sha(private/'release-before.dump')
 data=(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode();write(out/'release.json',data);write(root/'output/releases/latest-ui-release.json',data)
 print(json.dumps({'published':record['release_id'],'static_files_verified':len(record['candidate_manifest']),'schema_revision':record['schema_revision']}))
except BaseException:
 if stopped:
  write(live/'index.html',(backup/'frontend-before/index.html').read_bytes())
  if not migrated:(fallback/'alembic/versions/0013_knowledge_center_phase1.py').unlink(missing_ok=True)
  override(fallback);service('restart');ready()
  write(out/'rollback-receipt.json',json.dumps({'at':datetime.now(timezone.utc).isoformat(),'application_restored':True,'database_retained':migrated}).encode())
 raise
