"""Guarded frontend-only rollback; old assets are retained in the live directory."""
from pathlib import Path
import hashlib,json,os,shutil,urllib.request
ROOT=Path('/work/my_cmdb/cloudcmdb')
HERE=Path(__file__).resolve().parent
report=json.loads((HERE/'release.json').read_text())
live=Path(report['live_directory']);backup=Path(report['backup_directory'])
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
assert digest(live/'index.html')==report['released_index_sha256'],'A different release is live'
for name,sha in json.loads((backup/'before-sha256.json').read_text()).items():
    if name!='index.html':assert digest(live/name)==sha,'Previous asset changed: '+name
assert digest(backup/'frontend-dist-before/index.html')==report['before_index_sha256']
temporary=live/'index.html.login-background-rollback-next'
shutil.copy2(backup/'frontend-dist-before/index.html',temporary)
with temporary.open('rb') as stream:os.fsync(stream.fileno())
os.replace(temporary,live/'index.html')
with urllib.request.urlopen(report['public_url']+'/',timeout=15) as response:
    assert hashlib.sha256(response.read()).hexdigest()==report['before_index_sha256']
with urllib.request.urlopen(report['public_url']+'/api/health/ready',timeout=15) as response:
    assert json.load(response)['data']['status']=='healthy'
previous=ROOT/'output/releases'/report['previous_release_id']/'release.json'
(ROOT/'output/releases/latest-ui-release.json').write_text(previous.read_text())
print('Previous frontend restored; backend and database unchanged.')
