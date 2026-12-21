"""Publish only the verified Sidebar UI, with retained assets and atomic entry."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, importlib.util, json, shutil
ROOT=Path('/work/my_cmdb/cloudcmdb')
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('release_helpers',ROOT/'output/playwright/ui-assets-costs-20261105/publish.py')
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
h.RELEASE='ui-20261106-sidebar'
h.BACKUP=ROOT.parent/'backups'/h.RELEASE
h.EVIDENCE=ROOT/'output/releases'/h.RELEASE
BUILD=Path('/tmp/ich-sidebar-20261106-final-build')
SOURCE=Path('/tmp/ich-sidebar-20261106-final-source')
if __name__=='__main__':
 previous=json.loads((ROOT/'output/releases/latest-ui-release.json').read_text())
 assert previous['release_id']=='cloud-sync-20261106'
 assert h.digest(h.LIVE/'index.html')==previous['released_index_sha256']
 frozen=json.loads((HERE/'build-source.json').read_text())
 prior=json.loads((ROOT/'output/playwright/cloud-sync-20261106/build-source.json').read_text())
 changed=[name for name,sha in prior['sha256'].items() if frozen['sha256'].get(name)!=sha]
 assert changed==['src/layouts/DefaultLayout.vue'],changed
 for name,sha in frozen['sha256'].items():
  assert h.digest(SOURCE/name)==sha and h.digest(ROOT/'frontend'/name)==sha,name
 browser=json.loads((HERE/'sidebar-check.json').read_text())
 assert len(browser['checks'])>=40 and all(c['pass'] for c in browser['checks']) and not browser.get('failure') and not browser['errors']
 assert 'Exit status: 0' in (HERE/'build-resource.log').read_text()
 status,body,_=h.fetch('/api/health/ready');assert status==200 and json.loads(body)['data']['status']=='healthy'
 status,body,_=h.fetch('/');assert status==200 and hashlib.sha256(body).hexdigest()==previous['released_index_sha256']
 assert not h.BACKUP.exists() and not h.EVIDENCE.exists()
 before=h.manifest(h.LIVE);released=h.manifest(BUILD)
 for name,sha in released.items():assert name=='index.html' or name not in before or before[name]==sha,name
 h.BACKUP.mkdir(parents=True);h.EVIDENCE.mkdir(parents=True)
 shutil.copytree(h.LIVE,h.BACKUP/'frontend-dist-before');shutil.copytree(BUILD,h.BACKUP/'frontend-dist-released')
 for name,data in [('before-sha256.json',before),('released-sha256.json',released)]:
  (h.BACKUP/name).write_text(json.dumps(data,indent=2)+'\n')
 report={'release_id':h.RELEASE,'previous_ui_release':previous['release_id'],'previous_release_id':previous['release_id'],
  'published_at':datetime.now(timezone.utc).isoformat(),'public_url':h.BASE,'live_directory':str(h.LIVE),'backup_directory':str(h.BACKUP),
  'before_index_sha256':before['index.html'],'released_index_sha256':released['index.html'],'old_assets_retained':True,
  'backend_services_restarted':False,'database_schema_changed':False,'nginx_config_changed':False,
  'changed_frontend_sources':changed,'stage_validation':{'browser_checks':len(browser['checks']),'evidence':str(HERE.relative_to(ROOT))},'deployment_complete':False}
 try:
  for name,sha in released.items():
   if name=='index.html':continue
   dest=h.LIVE/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(BUILD/name,dest);assert h.digest(dest)==sha
  assert h.digest(h.LIVE/'index.html')==before['index.html']
  h.replace_index(BUILD/'index.html')
  checks=[]
  routes=['/','/cmdb/accounts','/kubernetes/workloads/pods','/kubernetes/network/services','/kubernetes/storage/persistentvolumes','/kubernetes/configuration/configmaps']
  for route in routes:
   status,body,_=h.fetch(route);checks.append({'path':route,'pass':status==200 and hashlib.sha256(body).hexdigest()==released['index.html']})
  assets=[]
  for name,sha in released.items():
   if name=='index.html':continue
   status,body,kind=h.fetch('/'+name);assets.append({'path':name,'pass':status==200 and 'text/html' not in kind and hashlib.sha256(body).hexdigest()==sha})
  status,body,_=h.fetch('/api/health/ready');checks.append({'path':'/api/health/ready','pass':status==200 and json.loads(body)['data']['status']=='healthy'})
  status,_,_=h.fetch('/api/accounts');checks.append({'path':'/api/accounts','pass':status==401})
  v={'checks':checks,'asset_count':len(assets),'asset_failures':[x for x in assets if not x['pass']]}
  (h.EVIDENCE/'http-verification.json').write_text(json.dumps(v,indent=2)+'\n')
  assert all(c['pass'] for c in checks) and not v['asset_failures']
  report['deployment_complete']=True
  report['verification']={'http_checks':len(checks),'static_assets_verified':len(assets),'api_ready':True}
 except Exception:
  h.replace_index(h.BACKUP/'frontend-dist-before/index.html');report['entry_rolled_back']=True;raise
 finally:(h.EVIDENCE/'release.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 (ROOT/'output/releases/latest-ui-release.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'published':True,'release_id':h.RELEASE,'verification':report['verification']}),flush=True)
