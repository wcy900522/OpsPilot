"""Guarded publication of the reviewed cloud sync backend and UI candidate."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib, json, os, re, shutil, subprocess, sys, time, urllib.request
ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
UI = ROOT / 'output/playwright/cloud-sync-20261106'
BUILD = Path('/tmp/ich-cloud-sync-20261106-build')
SOURCE = Path('/tmp/ich-cloud-sync-20261106-source')
LIVE = ROOT / 'frontend/dist'
BACKUP = ROOT.parent / 'backups/cloud-sync-20261106'
EVIDENCE = ROOT / 'output/releases/cloud-sync-20261106'
BASE = 'http://129.211.221.190'
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def manifest(path): return {str(p.relative_to(path)): digest(p) for p in path.rglob('*') if p.is_file()}
def fetch(path):
    with urllib.request.urlopen(BASE + path, timeout=10) as r: return r.status, r.read(), r.headers.get('Content-Type','')
def ready():
    for _ in range(25):
        try:
            status, body, _ = fetch('/api/health/ready')
            if status == 200 and json.loads(body)['data']['status'] == 'healthy': return
        except Exception: pass
        time.sleep(1)
    raise RuntimeError('Readiness check failed')
def switch(source):
    temp = LIVE / 'index.html.cloud-sync-next'
    shutil.copy2(source, temp)
    os.replace(temp, LIVE / 'index.html')
def services(*args): subprocess.run(['systemctl', *args], check=True, timeout=50)
if __name__ == '__main__':
    assert not EVIDENCE.exists(), 'Release already attempted'
    frozen = json.loads((UI / 'build-source.json').read_text())
    for name, sha in frozen['sha256'].items():
        assert digest(SOURCE / name) == sha and digest(ROOT / 'frontend' / name) == sha, name
    released = manifest(BUILD)
    before = manifest(LIVE)
    for name, sha in released.items():
        assert name == 'index.html' or name not in before or before[name] == sha, name
    ready()
    subprocess.run([sys.executable, str(HERE / 'prepare_release.py')], check=True, cwd=ROOT / 'backend')
    prepared = json.loads((HERE / 'prepared-release.json').read_text())
    for name, sha in prepared['backend_sha256'].items(): assert digest(ROOT / name) == sha, name
    EVIDENCE.mkdir(parents=True)
    shutil.copytree(BUILD, BACKUP / 'frontend-dist-released')
    (BACKUP / 'before-sha256.json').write_text(json.dumps(before, indent=2))
    (BACKUP / 'released-sha256.json').write_text(json.dumps(released, indent=2))
    report = {**prepared, 'published_at': datetime.now(timezone.utc).isoformat(),
        'released_index_sha256': released['index.html'], 'old_assets_retained': True,
        'live_directory': str(LIVE), 'public_url': BASE, 'backend_services_restarted': True,
        'deployment_complete': False}
    try:
        services('restart', 'infracontrolhub-api', 'infracontrolhub-scheduler')
        ready()
        for name, sha in released.items():
            if name == 'index.html': continue
            dest = LIVE / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(BUILD / name, dest)
            assert digest(dest) == sha
        assert digest(LIVE / 'index.html') == before['index.html']
        switch(BUILD / 'index.html')
        checks=[]
        for path in ['/', '/cmdb/accounts', '/cmdb/sync-tasks', '/dashboard']:
            status, body, _ = fetch(path)
            checks.append({'path': path, 'pass': status == 200 and hashlib.sha256(body).hexdigest() == released['index.html']})
        assets=[]
        for name, sha in released.items():
            if name == 'index.html': continue
            status, body, kind = fetch('/' + name)
            assets.append({'path': name, 'pass': status == 200 and 'text/html' not in kind and hashlib.sha256(body).hexdigest() == sha})
        old_entry = re.search(r'src="(/assets/[^\"]+\.js)"', (BACKUP / 'frontend-dist-before/index.html').read_text()).group(1)
        _, body, _ = fetch(old_entry)
        checks.append({'path': old_entry, 'pass': hashlib.sha256(body).hexdigest() == before[old_entry.lstrip('/')]})
        verification={'checks':checks,'asset_count':len(assets),'asset_failures':[a for a in assets if not a['pass']]}
        (EVIDENCE / 'http-verification.json').write_text(json.dumps(verification, indent=2))
        assert all(c['pass'] for c in checks) and not verification['asset_failures']
        ready()
        report['deployment_complete']=True
        report['verification']={'http_checks':len(checks), 'static_assets_verified':len(assets), 'api_ready':True}
    except Exception:
        switch(BACKUP / 'frontend-dist-before/index.html')
        for p in (BACKUP / 'backend-before').rglob('*.py'):
            shutil.copy2(p, ROOT / 'backend' / p.relative_to(BACKUP / 'backend-before'))
        services('restart', 'infracontrolhub-api', 'infracontrolhub-scheduler')
        ready()
        report['rolled_back']=True
        raise
    finally:
        (EVIDENCE / 'release.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    (ROOT / 'output/releases/latest-ui-release.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'published':True, 'release':prepared['release_id'], 'verification':report['verification']}, ensure_ascii=False), flush=True)
