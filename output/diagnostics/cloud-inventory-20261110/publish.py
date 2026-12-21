"""Back up, add the catalogue table, and publish reviewed full inventory support."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,importlib.util,json,shutil,subprocess,sys,time
from sqlalchemy import select,text,inspect
from app.database.session import SessionLocal
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudRegion
from app.models.sync_task import SyncTask
ROOT=Path('/work/my_cmdb/cloudcmdb');HERE=Path(__file__).resolve().parent
UI=ROOT/'output/playwright/cloud-inventory-20261110';BUILD=Path('/tmp/ich-cloud-inventory-20261110-release-build');SOURCE=Path('/tmp/ich-cloud-inventory-20261110-release-source')
RELEASE='cloud-inventory-20261110';BACKUP=ROOT.parent/'backups'/RELEASE;EVIDENCE=ROOT/'output/releases'/RELEASE
spec=importlib.util.spec_from_file_location('release_helpers',ROOT/'output/playwright/ui-assets-costs-20261105/publish.py');h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h);h.RELEASE=RELEASE
BACKEND=['backend/app/models/__init__.py','backend/app/models/enums.py','backend/app/models/resource_type_catalog.py','backend/app/services/providers/base.py','backend/app/services/providers/catalog.py','backend/app/services/providers/inventory_api.py','backend/app/services/providers/domain_inventory.py','backend/app/services/providers/native_inventory.py','backend/app/services/providers/native_types.py','backend/app/services/providers/resource_catalog.py','backend/app/services/resource_catalog_service.py','backend/app/services/sync_service.py','backend/app/api/resources.py','backend/alembic/versions/0009_resource_type_catalog.py']
def ready():
 for _ in range(25):
  try:
   status,body,_=h.fetch('/api/health/ready')
   if status==200 and json.loads(body)['data']['status']=='healthy':return
  except Exception:pass
  time.sleep(1)
 raise RuntimeError('API did not become ready')
def restart():subprocess.run(['systemctl','restart','infracontrolhub-api','infracontrolhub-scheduler'],check=True,timeout=50)
if __name__=='__main__':
 assert not BACKUP.exists() and not EVIDENCE.exists(),'Release already prepared'
 previous=json.loads((ROOT/'output/releases/latest-ui-release.json').read_text());assert previous['release_id']=='task-outcomes-20261109'
 assert h.digest(h.LIVE/'index.html')==previous['released_index_sha256']
 assert '109 passed' in (HERE/'final-tests.log').read_text()
 b=json.loads((UI/'inventory-check.json').read_text());assert len(b['checks'])>=28 and all(c['pass'] for c in b['checks']) and not b.get('failure') and not b['errors']
 frozen=json.loads((UI/'build-source.json').read_text());prior=json.loads((ROOT/'output/playwright/task-outcomes-20261109/build-source.json').read_text())
 changed=[n for n,sha in frozen['sha256'].items() if prior['sha256'].get(n)!=sha]
 expected={'src/views/cloud-resource-center/Resources.vue','src/views/cmdb/Resources.vue','src/components/cloud/ResourceTypeCatalog.vue','src/constants/index.js','src/router/index.ts','src/api/resources.js'}
 assert set(changed)==expected,changed
 for name,sha in frozen['sha256'].items():assert h.digest(SOURCE/name)==sha and h.digest(ROOT/'frontend'/name)==sha,name
 assert 'Exit status: 0' in (UI/'build-resource.log').read_text()
 ready()
 with SessionLocal() as db:
  db.execute(text('SET TRANSACTION READ ONLY'))
  version=db.scalar(text('SELECT version_num FROM alembic_version'));assert version=='0008_release_approval',version
  active=list(db.scalars(select(SyncTask.id).where(SyncTask.status.in_(['queued','running']))));assert not active,active
  schema=inspect(db.bind);assert 'cloud_resource_type_catalog' not in schema.get_table_names()
  snapshot={'resources':[dict(r) for r in db.execute(select(*CloudResource.__table__.columns)).mappings()],
    'regions':[dict(r) for r in db.execute(select(*CloudRegion.__table__.columns)).mappings()],
    'schema_tables':schema.get_table_names(),'revision':version}
  db.rollback()
 BACKUP.mkdir(mode=0o700);EVIDENCE.mkdir(parents=True)
 (BACKUP/'inventory-before.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2,default=str)+'\n')
 shutil.copytree(HERE/'before',BACKUP/'source-before')
 for name in BACKEND:
  dest=BACKUP/'source-released'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,dest)
 before=h.manifest(h.LIVE);released=h.manifest(BUILD)
 for name,sha in released.items():assert name=='index.html' or name not in before or before[name]==sha,name
 shutil.copytree(h.LIVE,BACKUP/'frontend-dist-before');shutil.copytree(BUILD,BACKUP/'frontend-dist-released')
 for name,data in [('before-sha256.json',before),('released-sha256.json',released)]: (BACKUP/name).write_text(json.dumps(data,indent=2)+'\n')
 report={'release_id':RELEASE,'previous_release_id':previous['release_id'],'published_at':datetime.now(timezone.utc).isoformat(),
 'backup_directory':str(BACKUP),'live_directory':str(h.LIVE),'public_url':h.BASE,'before_index_sha256':before['index.html'],'released_index_sha256':released['index.html'],
 'backend_sha256':{n:h.digest(ROOT/n) for n in BACKEND},'changed_frontend_sources':changed,'database_schema_changed':True,'migration_from':version,'migration_to':'0009_resource_type_catalog','cloud_resources_mutated':False,'old_assets_retained':True,
 'backend_services_restarted':True,'stage_validation':{'backend_tests':109,'browser_checks':len(b['checks'])},'deployment_complete':False}
 try:
  with (EVIDENCE/'migration.log').open('w') as log:
   subprocess.run([sys.executable,'-m','alembic','upgrade','0009_resource_type_catalog'],cwd=ROOT/'backend',stdout=log,stderr=subprocess.STDOUT,check=True,timeout=60)
  restart();ready()
  for name,sha in released.items():
   if name=='index.html':continue
   dest=h.LIVE/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(BUILD/name,dest);assert h.digest(dest)==sha
  assert h.digest(h.LIVE/'index.html')==before['index.html'];h.replace_index(BUILD/'index.html')
  checks=[]
  for path in ['/','/cloud-resource-center/resources','/cloud-resource-center/domains','/cloud-resource-center/dns']:
   status,body,_=h.fetch(path);checks.append({'path':path,'pass':status==200 and hashlib.sha256(body).hexdigest()==released['index.html']})
  status,_,_=h.fetch('/api/resources/type-catalog');checks.append({'path':'/api/resources/type-catalog','pass':status==401})
  assets=[]
  for name,sha in released.items():
   if name=='index.html':continue
   status,body,kind=h.fetch('/'+name);assets.append({'path':name,'pass':status==200 and 'text/html' not in kind and hashlib.sha256(body).hexdigest()==sha})
  v={'checks':checks,'asset_count':len(assets),'asset_failures':[a for a in assets if not a['pass']]};(EVIDENCE/'http-verification.json').write_text(json.dumps(v,indent=2)+'\n')
  assert all(c['pass'] for c in checks) and not v['asset_failures'];ready()
  report['deployment_complete']=True;report['verification']={'http_checks':len(checks),'static_assets_verified':len(assets),'api_ready':True}
 except Exception:
  h.replace_index(BACKUP/'frontend-dist-before/index.html')
  for source in (BACKUP/'source-before/backend').rglob('*.py'):
   shutil.copy2(source,ROOT/'backend'/source.relative_to(BACKUP/'source-before/backend'))
  restart();ready();report['rolled_back']=True
  # Additive catalogue table and migration remain; never delete data on rollback.
  raise
 finally:(EVIDENCE/'release.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 (ROOT/'output/releases/latest-ui-release.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'published':True,'release_id':RELEASE,'verification':report['verification']}),flush=True)
