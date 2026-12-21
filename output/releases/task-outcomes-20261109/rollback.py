"""Restore the previous task aggregation code and UI; no database writes."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,time,urllib.request
ROOT=Path('/work/my_cmdb/cloudcmdb');HERE=Path(__file__).resolve().parent
r=json.loads((HERE/'release.json').read_text());backup=Path(r['backup_directory']);live=Path(r['live_directory']);backend=ROOT/'backend/app/services/dashboard_activity_service.py'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert digest(live/'index.html')==r['released_index_sha256'],'Newer frontend present'
assert digest(backend)==r['backend_sha256'],'Backend changed'
shutil.copy2(backup/'dashboard_activity_service-before.py',backend)
temp=live/'index.html.task-outcomes-rollback-next';shutil.copy2(backup/'frontend-dist-before/index.html',temp);os.replace(temp,live/'index.html')
subprocess.run(['systemctl','restart','infracontrolhub-api','infracontrolhub-scheduler'],check=True,timeout=50)
for attempt in range(25):
 try:
  with urllib.request.urlopen(r['public_url']+'/api/health/ready',timeout=5) as response:assert json.load(response)['data']['status']=='healthy'
  break
 except Exception:
  if attempt==24:raise
  time.sleep(1)
previous=ROOT/'output/releases'/r['previous_release_id']/'release.json'
(ROOT/'output/releases/latest-ui-release.json').write_text(previous.read_text())
print('Task aggregation code and UI restored. No database records changed.')
