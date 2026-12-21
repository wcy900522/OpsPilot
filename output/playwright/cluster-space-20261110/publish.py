"""Publish only the reviewed cluster resource view, retaining assets and atomic rollback."""
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import hashlib
import json
import re
import shutil
import subprocess

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
RELEASE = 'cluster-space-20261110'
BACKUP = ROOT.parent / 'backups' / RELEASE
EVIDENCE = ROOT / 'output/releases' / RELEASE
spec = importlib.util.spec_from_file_location('publish_helpers', ROOT / 'output/playwright/ui-assets-costs-20261105/publish.py')
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
h.RELEASE = RELEASE
frozen = json.loads((HERE / 'build-source.json').read_text())
SOURCE = Path(frozen['source_directory'])
BUILD = Path(frozen['build_directory'])

if __name__ == '__main__':
    previous = json.loads((ROOT / 'output/releases/latest-ui-release.json').read_text())
    assert previous['release_id'] == 'login-background-20261110'
    assert h.digest(h.LIVE / 'index.html') == previous['released_index_sha256'], 'Live entry changed'
    for name, sha in frozen['sha256'].items():
        assert h.digest(SOURCE / name) == sha, 'Candidate source changed: ' + name
        assert h.digest(ROOT / 'frontend' / name) == sha, 'Working source changed: ' + name
    assert 'Exit status: 0' in (HERE / 'build-resource.log').read_text()
    assert '✓ built in ' in (HERE / 'build.log').read_text()
    reviewed = json.loads((HERE / 'cluster-check.json').read_text())
    assert len(reviewed['checks']) == 30 and all(c['pass'] for c in reviewed['checks'])
    assert not reviewed.get('errors') and not reviewed.get('failures')
    source_review = json.loads((HERE / 'source-review.json').read_text())
    assert source_review['resource_queries_unchanged']
    status, body, _ = h.fetch('/api/health/ready')
    assert status == 200 and json.loads(body)['data']['status'] == 'healthy'
    status, body, _ = h.fetch('/')
    assert status == 200 and hashlib.sha256(body).hexdigest() == previous['released_index_sha256']
    assert not BACKUP.exists() and not EVIDENCE.exists()
    before, released = h.manifest(h.LIVE), h.manifest(BUILD)
    for name, sha in released.items():
        if name != 'index.html' and name in before:
            assert sha == before[name], 'Asset collision: ' + name
    BACKUP.mkdir(parents=True)
    EVIDENCE.mkdir(parents=True)
    shutil.copytree(h.LIVE, BACKUP / 'frontend-dist-before')
    shutil.copytree(BUILD, BACKUP / 'frontend-dist-released')
    (BACKUP / 'before-sha256.json').write_text(json.dumps(before, indent=2) + '\n')
    (BACKUP / 'released-sha256.json').write_text(json.dumps(released, indent=2) + '\n')
    for name, sha in released.items():
        if name == 'index.html':
            continue
        target = h.LIVE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BUILD / name, target)
        assert h.digest(target) == sha
    assert h.digest(h.LIVE / 'index.html') == before['index.html']
    report = {
        'release_id': RELEASE, 'previous_release_id': previous['release_id'],
        'published_at': datetime.now().astimezone().isoformat(), 'public_url': h.BASE,
        'live_directory': str(h.LIVE), 'backup_directory': str(BACKUP),
        'before_index_sha256': before['index.html'], 'released_index_sha256': released['index.html'],
        'changed_frontend_sources': source_review['changed_sources'],
        'old_assets_retained': True, 'backend_services_restarted': False,
        'database_schema_changed': False, 'auth_logic_changed': False,
        'stage_validation': {'browser_checks': 30, 'build_passed': True},
        'rollback_script': str((EVIDENCE / 'rollback.py').relative_to(ROOT)),
    }
    try:
        h.replace_index(BUILD / 'index.html')
        checks = []
        for path in ['/', '/login', '/dashboard']:
            status, body, _ = h.fetch(path)
            checks.append({'path': path, 'status': status, 'pass': status == 200 and hashlib.sha256(body).hexdigest() == released['index.html']})
        for path, expected in [('/api/health/ready', 200), ('/api/auth/me', 401)]:
            status, body, _ = h.fetch(path)
            checks.append({'path': path, 'status': status, 'pass': status == expected and (expected != 200 or json.loads(body)['data']['status'] == 'healthy')})
        def asset(item):
            name, sha = item
            status, body, kind = h.fetch('/' + name)
            return {'path': name, 'status': status, 'pass': status == 200 and 'text/html' not in kind and hashlib.sha256(body).hexdigest() == sha}
        with ThreadPoolExecutor(max_workers=2) as pool:
            assets = list(pool.map(asset, [(n, s) for n, s in released.items() if n != 'index.html']))
        old_entry = re.search(r'src="(/assets/[^"]+\.js)"', (BACKUP / 'frontend-dist-before/index.html').read_text())[1]
        status, body, _ = h.fetch(old_entry)
        checks.append({'path': old_entry, 'status': status, 'pass': status == 200 and hashlib.sha256(body).hexdigest() == before[old_entry.lstrip('/')]})
        verification = {'checks': checks, 'asset_count': len(assets), 'asset_failures': [a for a in assets if not a['pass']]}
        (EVIDENCE / 'http-verification.json').write_text(json.dumps(verification, indent=2) + '\n')
        assert all(c['pass'] for c in checks) and all(a['pass'] for a in assets), 'HTTP verification failed'
        subprocess.run(['python3', str(HERE / 'production-smoke.py')], cwd=ROOT, check=True, timeout=240)
        browser = json.loads((EVIDENCE / 'browser-smoke.json').read_text())
        report['verification'] = {'http_checks': len(checks), 'static_assets_verified': len(assets),
            'api_ready': True, 'browser_checks': len(browser['checks']), 'page_errors': browser['errors'],
            'resource_failures': browser['failures'], 'authenticated_business_flows_tested': False}
    except Exception:
        if h.digest(h.LIVE / 'index.html') == released['index.html']:
            h.replace_index(BACKUP / 'frontend-dist-before/index.html')
        report.update(deployment_complete=False, entry_rolled_back=True)
        (EVIDENCE / 'release.json').write_text(json.dumps(report, indent=2) + '\n')
        raise
    report['deployment_complete'] = True
    shutil.copy2(HERE / 'rollback.py', EVIDENCE / 'rollback.py')
    (EVIDENCE / 'release.json').write_text(json.dumps(report, indent=2) + '\n')
    (ROOT / 'output/releases/latest-ui-release.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report['verification']), flush=True)
