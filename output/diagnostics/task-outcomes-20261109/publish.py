"""Guarded release of complete task outcome classifications; no DB mutations."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,importlib.util,json,os,shutil,subprocess,time,urllib.request
ROOT=Path('/work/my_cmdb/cloudcmdb')
HERE=Path(__file__).resolve().parent
UI=ROOT/'output/playwright/task-outcomes-20261109'
BUILD=Path('/tmp/ich-task-outcomes-20261109-build');SOURCE=Path('/tmp/ich-task-outcomes-20261109-source')
RELEASE='task-outcomes-20261109';BACKUP=ROOT.parent/'backups'/RELEASE;EVIDENCE=ROOT/'output/releases'/RELEASE
BACKEND=ROOT/'backend/app/services/dashboard_activity_service.py'
spec=importlib.util.spec_from_file_location('release_helpers',ROOT/'output/playwright/ui-assets-costs-20261105/publish.py')
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h);h.RELEASE=RELEASE

def ready():
 for attempt in range(25):
  try:
   status,body,_=h.fetch('/api/health/ready')
   if status==200 and json.loads(body)['data']['status']=='healthy':return
  except Exception:pass
  time.sleep(1)
 raise RuntimeError('Readiness failed')
def restart():subprocess.run(['systemctl','restart','infracontrolhub-api','infracontrolhub-scheduler'],check=True,timeout=50)
if __name__=='__main__':
 previous=json.loads((ROOT/'output/releases/latest-ui-release.json').read_text())
 assert previous['release_id']=='ui-20261106-sidebar'
 assert h.digest(h.LIVE/'index.html')==previous['released_index_sha256']
 frozen=json.loads((UI/'build-source.json').read_text())
 prior=json.loads((ROOT/'output/playwright/sidebar-20261106/build-source.json').read_text())
 changed=[n for n,sha in frozen['sha256'].items() if prior['sha256'].get(n)!=sha]
 assert set(changed)=={'src/components/dashboard/TaskOutcomes.vue','src/components/dashboard/SignalTrend.vue','src/types/dashboard.ts'},changed
 for name,sha in frozen['sha256'].items():assert h.digest(SOURCE/name)==sha and h.digest(ROOT/'frontend'/name)==sha,name
 browser=json.loads((UI/'outcomes-check.json').read_text())
 assert len(browser['checks'])>=25 and all(c['pass'] for c in browser['checks']) and not browser.get('failure') and not browser['errors']
 assert '20 passed' in (HERE/'final-tests.log').read_text()
 candidate=json.loads((HERE/'candidate.json').read_text())['activity']
 assert candidate['completeness']=='complete' and candidate['unclassified']==0
 assert candidate['completed']==candidate['success']+candidate['failed']+candidate['partial']
 assert 'Exit status: 0' in (UI/'build-resource.log').read_text()
 ready()
 before=h.manifest(h.LIVE);released=h.manifest(BUILD)
 for name,sha in released.items():assert name=='index.html' or name not in before or before[name]==sha,name
 assert not BACKUP.exists() and not EVIDENCE.exists()
 BACKUP.mkdir(parents=True);EVIDENCE.mkdir(parents=True)
 shutil.copytree(h.LIVE,BACKUP/'frontend-dist-before');shutil.copytree(BUILD,BACKUP/'frontend-dist-released')
 shutil.copy2(HERE/'before/dashboard_activity_service.py',BACKUP/'dashboard_activity_service-before.py')
 shutil.copy2(BACKEND,BACKUP/'dashboard_activity_service-released.py')
 for name,data in [('before-sha256.json',before),('released-sha256.json',released)]: (BACKUP/name).write_text(json.dumps(data,indent=2)+'\n')
 report={'release_id':RELEASE,'previous_release_id':previous['release_id'],'published_at':datetime.now(timezone.utc).isoformat(),
 'public_url':h.BASE,'live_directory':str(h.LIVE),'backup_directory':str(BACKUP),'before_index_sha256':before['index.html'],'released_index_sha256':released['index.html'],
 'backend_sha256':h.digest(BACKEND),'database_schema_changed':False,'database_records_changed':False,'old_assets_retained':True,
 'backend_services_restarted':True,'stage_validation':{'backend_tests':20,'browser_checks':len(browser['checks'])},'deployment_complete':False}
 try:
  restart();ready()
  for name,sha in released.items():
   if name=='index.html':continue
   dest=h.LIVE/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(BUILD/name,dest);assert h.digest(dest)==sha
  assert h.digest(h.LIVE/'index.html')==before['index.html']
  h.replace_index(BUILD/'index.html')
  checks=[]
  for path in ['/','/dashboard']:
   status,body,_=h.fetch(path);checks.append({'path':path,'pass':status==200 and hashlib.sha256(body).hexdigest()==released['index.html']})
  status,_,_=h.fetch('/api/dashboard/task-activity');checks.append({'path':'/api/dashboard/task-activity','pass':status==401})
  assets=[]
  for name,sha in released.items():
   if name=='index.html':continue
   status,body,kind=h.fetch('/'+name);assets.append({'path':name,'pass':status==200 and 'text/html' not in kind and hashlib.sha256(body).hexdigest()==sha})
  v={'checks':checks,'asset_count':len(assets),'asset_failures':[a for a in assets if not a['pass']]}
  (EVIDENCE/'http-verification.json').write_text(json.dumps(v,indent=2)+'\n')
  assert all(c['pass'] for c in checks) and not v['asset_failures']
  ready();report['deployment_complete']=True
  report['verification']={'http_checks':len(checks),'static_assets_verified':len(assets),'api_ready':True}
 except Exception:
  h.replace_index(BACKUP/'frontend-dist-before/index.html')
  shutil.copy2(BACKUP/'dashboard_activity_service-before.py',BACKEND)
  restart();ready();report['rolled_back']=True;raise
 finally:(EVIDENCE/'release.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 (ROOT/'output/releases/latest-ui-release.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'published':True,'release_id':RELEASE,'verification':report['verification']}),flush=True)
