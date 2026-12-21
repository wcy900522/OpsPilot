"""Restore release code/UI; intentionally keep cloud inventory history."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, time, urllib.request
ROOT=Path('/work/my_cmdb/cloudcmdb')
HERE=Path(__file__).resolve().parent
report=json.loads((HERE/'release.json').read_text())
backup=Path(report['backup_directory'])
live=ROOT/'frontend/dist'
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert digest(live/'index.html') == report['released_index_sha256'], 'A newer UI is present'
for name,sha in report['backend_sha256'].items():
    assert digest(ROOT/name)==sha, 'Backend changed: '+name
subprocess.run(['systemctl','stop','infracontrolhub-scheduler'],check=True,timeout=50)
for p in (backup/'backend-before').rglob('*.py'):
    shutil.copy2(p,ROOT/'backend'/p.relative_to(backup/'backend-before'))
temp=live/'index.html.rollback-next'
shutil.copy2(backup/'frontend-dist-before/index.html',temp)
os.replace(temp,live/'index.html')
subprocess.run(['systemctl','restart','infracontrolhub-api','infracontrolhub-scheduler'],check=True,timeout=50)
for attempt in range(25):
    try:
        with urllib.request.urlopen(report['public_url']+'/api/health/ready',timeout=5) as response:
            assert json.load(response)['data']['status']=='healthy'
        break
    except Exception:
        if attempt==24: raise
        time.sleep(1)
( ROOT/'output/releases/latest-ui-release.json').write_text((ROOT/'output/releases'/report['previous_ui_release']/'release.json').read_text())
print('Code and UI restored; inventory and sync history retained.')
