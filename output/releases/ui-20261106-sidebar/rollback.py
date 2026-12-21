"""Atomically restore the previous UI entry; retain every static asset."""
from pathlib import Path
import hashlib,json,os,shutil,urllib.request
ROOT=Path('/work/my_cmdb/cloudcmdb')
HERE=Path(__file__).resolve().parent
report=json.loads((HERE/'release.json').read_text())
live=Path(report['live_directory'])
assert hashlib.sha256((live/'index.html').read_bytes()).hexdigest()==report['released_index_sha256'],'A newer UI is present'
backup=Path(report['backup_directory'])/'frontend-dist-before'
manifest=json.loads((backup.parent/'before-sha256.json').read_text())
for name,sha in manifest.items():
    source=backup/name if name=='index.html' else live/name
    assert hashlib.sha256(source.read_bytes()).hexdigest()==sha,name
next_entry=live/'index.html.sidebar-rollback-next'
shutil.copy2(backup/'index.html',next_entry)
os.replace(next_entry,live/'index.html')
with urllib.request.urlopen(report['public_url']+'/',timeout=10) as response:
    assert hashlib.sha256(response.read()).hexdigest()==report['before_index_sha256']
previous=ROOT/'output/releases'/report['previous_release_id']/'release.json'
(ROOT/'output/releases/latest-ui-release.json').write_text(previous.read_text())
print('Previous UI restored; static assets retained. Backend unchanged.')
