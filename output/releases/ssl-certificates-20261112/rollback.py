"""Restore the prior application entry/code while retaining additive SSL data."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.request

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
report = json.loads((HERE / 'release.json').read_text())
backup = Path(report['backup_directory'])
live = Path(report['live_directory'])
latest = json.loads((ROOT / 'output/releases/latest-ui-release.json').read_text())
assert latest['release_id'] == report['release_id'], 'A newer release is present'
assert hashlib.sha256((live / 'index.html').read_bytes()).hexdigest() == report['released_index_sha256']
for name, sha in report['source_sha256'].items():
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == sha, f'Source changed: {name}'
for source in (backup / 'source-before/backend').rglob('*.py'):
    shutil.copy2(source, ROOT / 'backend' / source.relative_to(backup / 'source-before/backend'))
if (backup / 'backend.env.before-public-dns').exists():
    # Preserve the existing root/service-group ownership and access mode.
    shutil.copyfile(backup / 'backend.env.before-public-dns', ROOT / 'backend/.env')
temporary = live / 'index.html.ssl-rollback'
shutil.copy2(backup / 'frontend-dist-before/index.html', temporary)
os.replace(temporary, live / 'index.html')
subprocess.run(['systemctl', 'restart', 'infracontrolhub-api', 'infracontrolhub-scheduler'], check=True, timeout=50)
for attempt in range(25):
    try:
        with urllib.request.urlopen(report['public_url'] + '/api/health/ready', timeout=5) as response:
            assert json.load(response)['data']['status'] == 'healthy'
        break
    except Exception:
        if attempt == 24:
            raise
        time.sleep(1)
(ROOT / 'output/releases/latest-ui-release.json').write_text((backup / 'previous-release.json').read_text())
print('Previous entry and application code restored. SSL table, migration and collected data retained.')
