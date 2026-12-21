"""Publish the reviewed delivery UI with asset retention and guarded rollback."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import urllib.error
import urllib.request

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
BUILD = Path('/tmp/ich-ui-runtime-20261105-build')
SOURCE = Path('/tmp/ich-ui-runtime-20261105-source')
LIVE = ROOT / 'frontend/dist'
BASE = 'http://129.211.221.190'
RELEASE = 'ui-20261105-phase4-runtime'
BACKUP = ROOT.parent / 'backups' / RELEASE
EVIDENCE = ROOT / 'output/releases' / RELEASE


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(directory):
    return {str(p.relative_to(directory)): digest(p) for p in sorted(directory.rglob('*')) if p.is_file()}


def fetch(path):
    request = urllib.request.Request(BASE + path, headers={'Cache-Control': 'no-cache'})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, response.read(), response.headers.get('Content-Type', '')
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers.get('Content-Type', '')


def replace_index(source):
    temporary = LIVE / ('index.html.' + RELEASE + '.next')
    shutil.copy2(source, temporary)
    with temporary.open('rb') as stream:
        os.fsync(stream.fileno())
    os.replace(temporary, LIVE / 'index.html')


if __name__ == '__main__':
    previous = json.loads((ROOT / 'output/releases/latest-ui-release.json').read_text())
    assert previous['release_id'] == 'ui-20261105-phase3-ops-admin'
    assert digest(LIVE / 'index.html') == previous['released_index_sha256'], 'Live entry has changed'
    frozen = json.loads((ROOT / 'output/playwright/ui-runtime-20261105/build-source.json').read_text())
    for name, expected in frozen['sha256'].items():
        assert digest(SOURCE / name) == expected, 'Frozen source changed: ' + name
    results = {}
    for name, count in [('monitoring-1-check', 97), ('monitoring-2-check', 37), ('operations-1-check', 97), ('operations-2-check', 61), ('kubernetes-1-check', 97), ('kubernetes-2-check', 97), ('kubernetes-3-check', 97), ('kubernetes-4-check', 25), ('interaction-check', 14)]:
        data = json.loads((HERE / (name + '.json')).read_text())
        assert len(data['checks']) == count and all(c['pass'] for c in data['checks'])
        assert not data.get('failure') and not data.get('errors')
        results[name] = count
    assert 'Exit status: 0' in (ROOT / 'output/playwright/ui-runtime-20261105/build-resource.log').read_text()
    build_log=(HERE/'build.log').read_text();assert '✓ built in ' in build_log and 'FATAL ERROR' not in build_log
    status, body, _ = fetch('/api/health/ready')
    assert status == 200 and json.loads(body)['data']['status'] == 'healthy'
    status, body, _ = fetch('/')
    assert status == 200 and hashlib.sha256(body).hexdigest() == previous['released_index_sha256']
    assert not BACKUP.exists() and not EVIDENCE.exists(), 'Release already exists; refusing overwrite'
    BACKUP.mkdir(parents=True)
    EVIDENCE.mkdir(parents=True)
    before = manifest(LIVE)
    released = manifest(BUILD)
    for name, expected in released.items():
        if name != 'index.html' and name in before:
            assert before[name] == expected, 'Existing asset path collision: ' + name
    shutil.copytree(LIVE, BACKUP / 'frontend-dist-before')
    shutil.copytree(BUILD, BACKUP / 'frontend-dist-released')
    (BACKUP / 'before-sha256.json').write_text(json.dumps(before, indent=2) + '\n')
    (BACKUP / 'released-sha256.json').write_text(json.dumps(released, indent=2) + '\n')
    for name, expected in released.items():
        if name == 'index.html':
            continue
        destination = LIVE / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BUILD / name, destination)
        assert digest(destination) == expected
    # Recheck immediately before replacing the entry.
    assert digest(LIVE / 'index.html') == previous['released_index_sha256']
    replace_index(BUILD / 'index.html')
    report = {
        'release_id': RELEASE, 'stage': 'phase4-runtime', 'previous_release_id': previous['release_id'],
        'published_at': datetime.now().astimezone().isoformat(), 'public_url': BASE + '/',
        'live_directory': str(LIVE), 'backup_directory': str(BACKUP),
        'before_index_sha256': before['index.html'], 'released_index_sha256': released['index.html'],
        'released_file_count': len(released), 'old_assets_retained': True,
        'nginx_config_changed': False, 'backend_services_restarted': False, 'database_schema_changed': False,
        'stage_validation': {'checks_passed': sum(results.values()), 'pages': 27, 'routes': 50, 'evidence': str(HERE.relative_to(ROOT)), 'groups': results},
    }
    try:
        routes = ['/', '/login', '/dashboard', '/kubernetes/workloads/pods', '/kubernetes/workloads/deployments', '/kubernetes/workloads/statefulsets', '/kubernetes/workloads/daemonsets', '/kubernetes/workloads/replicasets', '/kubernetes/workloads/jobs', '/kubernetes/workloads/cronjobs', '/kubernetes/network/services', '/kubernetes/network/endpoints', '/kubernetes/network/endpointslices', '/kubernetes/network/ingresses', '/kubernetes/network/networkpolicies', '/kubernetes/storage/persistentvolumes', '/kubernetes/storage/persistentvolumeclaims', '/kubernetes/storage/storageclasses', '/kubernetes/configuration/configmaps', '/kubernetes/configuration/secrets', '/kubernetes/clusters', '/kubernetes/nodes', '/kubernetes/namespaces', '/kubernetes/helm', '/kubernetes/argocd', '/kubernetes/events', '/kubernetes/discovery', '/kubernetes/access-grants', '/kubernetes/exec-audit', '/monitoring/hosts', '/monitoring/kubernetes', '/monitoring/applications', '/monitoring/databases', '/monitoring/middleware', '/monitoring/custom', '/monitoring/dashboards', '/monitoring/alerts', '/monitoring/alert-rules', '/monitoring/sla', '/monitoring/settings', '/operations/resources', '/operations/management', '/operations/files', '/operations/ssh-terminal', '/operations/command-audit', '/operations/login-audit', '/operations/sessions', '/operations/replay', '/operations/permissions', '/operations/statistics', '/operations/windows-commands', '/operations/windows-services', '/operations/windows-files']
        checks = []
        for path in routes:
            status, body, _ = fetch(path)
            checks.append({'path': path, 'status': status, 'pass': status == 200 and hashlib.sha256(body).hexdigest() == released['index.html']})
        for path, expected in [('/api/health/ready', 200), ('/api/auth/me', 401), ('/api/releases', 401), ('/api/pipelines', 401), ('/api/ci-platforms', 401), ('/api/automation/scripts', 401), ('/api/automation/executions', 401), ('/api/log-center/providers', 401), ('/api/users', 401), ('/api/roles', 401),('/api/k8s-clusters/',401),('/api/monitoring/alerts',401),('/api/kubernetes/access-grants',401)]:
            status, body, _ = fetch(path)
            checks.append({'path': path, 'status': status, 'pass': status == expected and (expected != 200 or json.loads(body)['data']['status'] == 'healthy')})
        def asset(item):
            name, expected = item
            status, body, kind = fetch('/' + name)
            return {'path': name, 'status': status, 'pass': status == 200 and 'text/html' not in kind and hashlib.sha256(body).hexdigest() == expected}
        with ThreadPoolExecutor(max_workers=2) as pool:
            assets = list(pool.map(asset, [(name, sha) for name, sha in released.items() if name != 'index.html']))
        old_entry = re.search(r'src="(/assets/[^"]+\.js)"', (BACKUP / 'frontend-dist-before/index.html').read_text()).group(1)
        status, body, _ = fetch(old_entry)
        checks.append({'path': old_entry, 'status': status, 'pass': status == 200 and hashlib.sha256(body).hexdigest() == before[old_entry.lstrip('/')]})
        verification = {'checks': checks, 'asset_count': len(assets), 'asset_failures': [a for a in assets if not a['pass']], 'passed': all(c['pass'] for c in checks) and all(a['pass'] for a in assets)}
        (EVIDENCE / 'http-verification.json').write_text(json.dumps(verification, ensure_ascii=False, indent=2) + '\n')
        assert verification['passed'], 'HTTP verification failed'
    except Exception:
        if digest(LIVE / 'index.html') == released['index.html']:
            replace_index(BACKUP / 'frontend-dist-before/index.html')
        report['deployment_complete'] = False
        report['entry_rolled_back'] = True
        (EVIDENCE / 'release.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        raise
    report['deployment_complete'] = True
    report['verification'] = {'http_checks': len(checks), 'static_assets_verified': len(assets), 'api_ready': True, 'authenticated_business_flows_tested': False}
    (EVIDENCE / 'release.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    (ROOT / 'output/releases/latest-ui-release.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    shutil.copy2(ROOT / 'output/releases/ui-20261103-182321-phase2/rollback.py', EVIDENCE / 'rollback.py')
    print(json.dumps({'release_id': RELEASE, 'http_checks': len(checks), 'assets_verified': len(assets), 'backup': str(BACKUP)}, ensure_ascii=False), flush=True)
