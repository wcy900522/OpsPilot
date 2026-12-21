"""Read-only readiness checks before deploying this UI batch."""
import hashlib, json, subprocess, urllib.request
from pathlib import Path
root=Path('/work/my_cmdb/cloudcmdb')
previous=json.loads((root/'output/releases/ui-20261103-182321-phase2/release.json').read_text())
live=Path(previous['live_directory'])
assert hashlib.sha256((live/'index.html').read_bytes()).hexdigest()==previous['released_index_sha256'], 'Live version differs from the last release'
services={}
for unit in ['nginx','infracontrolhub-api','infracontrolhub-scheduler']:
    result=subprocess.check_output(['systemctl','show',unit,'-p','ActiveState','-p','SubState','-p','NRestarts','-p','MainPID'],text=True)
    services[unit]=dict(line.split('=',1) for line in result.splitlines())
    assert services[unit]['ActiveState']=='active', unit
with urllib.request.urlopen('http://129.211.221.190/api/health/ready',timeout=10) as response:
    ready=json.load(response)
assert ready['data']['status']=='healthy'
report={'previous_release':previous['release_id'],'live_index_matches':True,'api_ready':True,'services':services}
(root/'output/playwright/ui-upgrade-delivery-20261104/release-preflight.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
