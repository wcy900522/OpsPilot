from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shutil,subprocess
root=Path('/work/my_cmdb/cloudcmdb');out=root/'output/releases/knowledge-center-phase1-20261209';candidate=out/'candidate';backup=root.parent/'backups/knowledge-center-phase1-20261209'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
previous=json.loads((root/'output/releases/latest-ui-release.json').read_text())
assert previous['release_id']=='unreported-resource-exclusion-20261209'
assert sha(root/'frontend/dist/index.html')==previous['released_index_sha256']
main=json.loads((candidate/'output/playwright/knowledge-phase1/results.json').read_text());extra=json.loads((candidate/'output/playwright/knowledge-phase1/security-results.json').read_text())
assert len(main['checks'])==7 and all(x['status']=='passed' for x in main['checks']) and not main['consoleErrors']
assert len(extra['checks'])==5 and all(x['status']=='passed' for x in extra['checks']) and not extra['errors']
assert '1349 passed, 5 skipped' in (candidate/'output/knowledge-center/full-backend-regression.log').read_text()
pg=json.loads((candidate/'output/knowledge-center/postgres-validation.json').read_text());assert pg['all_checks_passed']
restore=json.loads((root/'output/knowledge-center/backup-rehearsal.json').read_text());assert restore['restored'] and restore['existing_rows_unchanged']
# Capture the existing runtime entry and static entry for data-preserving rollback.
(backup/'frontend-before').mkdir(exist_ok=True)
shutil.copy2(root/'frontend/dist/index.html',backup/'frontend-before/index.html')
assets={str(p.relative_to(candidate/'frontend/dist')):sha(p) for p in (candidate/'frontend/dist').rglob('*') if p.is_file()}
assert 'index.html' in assets and any('knowledge-editor' in x for x in assets)
files={}
for folder in ['backend/app','backend/alembic','backend/scripts','frontend/src','frontend/scripts','frontend/public']:
 for p in (candidate/folder).rglob('*'):
  if p.is_file() and '__pycache__' not in p.parts:files[str(p.relative_to(candidate))]=sha(p)
for name in ['backend/requirements.txt','backend/alembic.ini','frontend/package.json','frontend/package-lock.json','frontend/vite.config.js','frontend/minify.cjs','frontend/index.html']:files[name]=sha(candidate/name)
# Validate the copied optional dependency against its wheel RECORD, without
# modifying the shared production virtual environment.
import csv,base64
vendor=out/'python-deps';record=vendor/'pillow-13.0.0.dist-info/RECORD';validated=0
for name,digest,size in csv.reader(record.read_text().splitlines()):
 if not digest or not (vendor/name).is_file(): continue
 algorithm,expected=digest.split('=',1);assert algorithm=='sha256'
 actual=base64.urlsafe_b64encode(hashlib.sha256((vendor/name).read_bytes()).digest()).decode().rstrip('=')
 assert actual==expected,name;validated+=1
report={'release_id':out.name,'previous_release_id':previous['release_id'],'prepared_at':datetime.now(timezone.utc).isoformat(),'deployment_complete':False,'candidate_directory':str(candidate),'live_directory':str(root/'frontend/dist'),'backend_directory':str(candidate/'backend'),'public_url':'http://129.211.221.190','backup_directory':str(backup),'released_index_sha256':assets['index.html'],'before_index_sha256':previous['released_index_sha256'],'candidate_manifest':assets,'source_sha256':files,'verification':{'backend_passed':1349,'backend_skipped':5,'browser_passed':12,'postgres':pg,'backup_rehearsal':restore,'pillow_record_verified_files':validated},'rollback':{'backend_directory':str(backup/'runtime-before/backend'),'index':str(backup/'frontend-before/index.html'),'database':'retain 0013 and all knowledge data; no downgrade'},'schema_revision':'0013_knowledge_center_phase1'}
(out/'candidate.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'prepared':out.name,'source_files':len(files),'static_files':len(assets),'index_sha256':assets['index.html'],'pillow_verified_files':validated}))
