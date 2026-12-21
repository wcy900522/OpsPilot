"""Guarded, schema-preserving site review patch preparation, publication, and rollback."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
RELEASE = HERE.name
BACKUP = ROOT.parent / 'backups' / RELEASE
LIVE = ROOT / 'frontend/dist'
LATEST = ROOT / 'output/releases/latest-ui-release.json'
def changed_sources():
    prepared = HERE / 'prepared.json'
    if prepared.exists():
        return tuple(json.loads(prepared.read_text())['changed_sources'])
    before = json.loads((BACKUP / 'source-before.json').read_text())
    after = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
             for top in ('backend/app', 'frontend/src') for path in (ROOT / top).rglob('*')
             if path.is_file() and path.suffix in ('.py', '.vue', '.js', '.ts', '.css') and '__pycache__' not in path.parts}
    return tuple(sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name)))

SOURCES = changed_sources()

HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def fetch(path):
    request = urllib.request.Request('http://127.0.0.1' + path, headers={
        'Host': '129.211.221.190', 'Cache-Control': 'no-cache',
    })
    try:
        with HTTP.open(request, timeout=10) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def ready():
    for _ in range(25):
        try:
            status, body = fetch('/api/health/ready')
            if status == 200 and json.loads(body)['data']['status'] == 'healthy':
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(1)
    raise RuntimeError('API did not become ready')


def restart():
    subprocess.run(['systemctl', 'restart', 'infracontrolhub-api', 'infracontrolhub-scheduler'], check=True, timeout=50)
    ready()
    for service in ('infracontrolhub-api', 'infracontrolhub-scheduler'):
        subprocess.run(['systemctl', 'is-active', '--quiet', service], check=True)


def switch(source):
    temporary = LIVE / ('index.html.' + RELEASE)
    shutil.copy2(source, temporary)
    with temporary.open('rb') as stream:
        os.fsync(stream.fileno())
    os.replace(temporary, LIVE / 'index.html')


def prepare():
    assert not (HERE / 'prepared.json').exists(), 'Already prepared'
    previous = json.loads(LATEST.read_text())
    assert digest(LIVE / 'index.html') == previous['released_index_sha256']
    browser_log = (ROOT / 'output/playwright' / RELEASE / 'verification.log').read_text()
    browser = json.loads(browser_log.split('### Result\n', 1)[1].split('\n', 1)[0])
    expected_flows = {
        'templateToDraft', 'resourcePicker', 'legacyHostContext', 'serverFilters',
        'auditSourceIdentity', 'businessOwnerPicker', 'sharedMonitoringReference',
        'readerActions', 'auditorScopes', 'deliveryScopedRead',
    }
    assert all(browser.get(flow) is True for flow in expected_flows)
    assert browser.get('pageErrors') == []
    pytest_log = (HERE / 'final-regression.log').read_text()
    pytest_summary = re.search(r'(?m)^(\d+) passed(?:, (\d+) skipped)?(?:, \d+ warnings?)? in [\d.]+s$', pytest_log)
    assert pytest_summary and int(pytest_summary[1]) >= 405, 'Regression suite did not pass'
    assert 'built in' in (HERE / 'build-resume.log').read_text()
    candidate_dist = Path('/tmp') / (RELEASE + '-dist')
    assert (candidate_dist / 'index.html').is_file(), 'Candidate build is missing'
    for name in SOURCES:
        before = BACKUP / 'source-before' / name
        if before.exists() and name in previous['source_sha256']:
            assert digest(before) == previous['source_sha256'][name], name
        target = BACKUP / 'source-after' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / name).exists():
            shutil.copy2(ROOT / name, target)
    for name, sha in previous['source_sha256'].items():
        if name not in SOURCES:
            assert digest(ROOT / name) == sha, f'Unrelated source changed: {name}'
    shutil.copy2(LATEST, BACKUP / 'previous-release.json')
    shutil.copytree(LIVE, BACKUP / 'frontend-dist-before', dirs_exist_ok=True)
    shutil.copytree(candidate_dist, BACKUP / 'frontend-dist-candidate', dirs_exist_ok=True)
    candidate = BACKUP / 'frontend-dist-candidate'
    manifest = {str(path.relative_to(candidate)): digest(path) for path in candidate.rglob('*') if path.is_file()}
    source_sha = dict(previous['source_sha256'])
    source_sha.update({name: digest(ROOT / name) for name in SOURCES if (ROOT / name).exists()})
    for name in SOURCES:
        if not (ROOT / name).exists():
            source_sha.pop(name, None)
    report = dict(
        release_id=RELEASE, previous_release_id=previous['release_id'],
        prepared_at=datetime.now(timezone.utc).isoformat(), backup_directory=str(BACKUP),
        before_index_sha256=digest(LIVE / 'index.html'), released_index_sha256=manifest['index.html'],
        source_sha256=source_sha, candidate_manifest=manifest, changed_sources=SOURCES,
        deleted_sources=[name for name in SOURCES if not (ROOT / name).exists()],
        stage_validation={'backend_test_suites': [int(pytest_summary[1])], 'backend_tests_skipped': int(pytest_summary[2] or 0),
                          'build_passed': True, 'browser_flows_passed': True, 'browser': browser},
        database_schema_changed=False, old_assets_retained=True,
    )
    write_json(HERE / 'prepared.json', report)
    print(json.dumps({'prepared': True, 'candidate_files': len(manifest), 'backup': str(BACKUP)}))


def restore(prepared):
    for name in SOURCES:
        assert digest(ROOT / name) == prepared['source_sha256'].get(name), f'New changes exist: {name}'
    for name in SOURCES:
        before = BACKUP / 'source-before' / name
        if before.exists():
            shutil.copy2(before, ROOT / name)
        elif (ROOT / name).exists():
            (ROOT / name).unlink()
    switch(BACKUP / 'frontend-dist-before/index.html')
    restart()


def publish():
    assert not (HERE / 'release.json').exists(), 'Release already attempted'
    report = json.loads((HERE / 'prepared.json').read_text())
    assert json.loads(LATEST.read_text())['release_id'] == report['previous_release_id']
    assert digest(LIVE / 'index.html') == report['before_index_sha256']
    for name, sha in report['source_sha256'].items():
        assert digest(ROOT / name) == sha, name
    assert all(not (ROOT / name).exists() for name in report['deleted_sources'])
    candidate = BACKUP / 'frontend-dist-candidate'
    for name, sha in report['candidate_manifest'].items():
        assert digest(candidate / name) == sha, name
    ready()
    report.update(published_at=datetime.now(timezone.utc).isoformat(), deployment_complete=False,
                  public_url='http://129.211.221.190', live_directory=str(LIVE))
    try:
        for name, sha in report['candidate_manifest'].items():
            if name == 'index.html':
                continue
            target = LIVE / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                assert digest(target) == sha, f'Asset collision: {name}'
            else:
                shutil.copy2(candidate / name, target)
        restart()
        for path in ('/api/dashboard/service-health', '/api/releases/?view=finished', '/api/log-center/sources', '/api/automation/targets', '/api/system/assignees', '/api/automation/templates/1'):
            assert fetch(path)[0] == 401, f'Authorization check failed: {path}'
        switch(candidate / 'index.html')
        for path in ('/', '/dashboard', '/automation/jobs', '/automation/templates', '/operations/management', '/operations/resources', '/applications/business-systems', '/log-center/audit', '/login'):
            status, body = fetch(path)
            assert status == 200 and hashlib.sha256(body).hexdigest() == report['released_index_sha256'], path
        for name, sha in report['candidate_manifest'].items():
            status, body = fetch('/' + name)
            assert status == 200 and hashlib.sha256(body).hexdigest() == sha, name
        previous_files = [p for p in (BACKUP / 'frontend-dist-before/assets').rglob('*') if p.is_file()]
        for path in previous_files:
            relative = path.relative_to(BACKUP / 'frontend-dist-before')
            assert digest(LIVE / relative) == digest(path), str(relative)
        ready()
        report.update(deployment_complete=True, backend_services_restarted=True,
                      verification={'api_ready': True, 'api_service_active': True, 'scheduler_service_active': True,
                                    'static_files_verified': len(report['candidate_manifest']),
                                    'previous_assets_retained': len(previous_files), 'authentication_guards': True})
    except Exception:
        restore(report)
        report['rolled_back'] = True
        raise
    finally:
        write_json(HERE / 'release.json', report)
    write_json(LATEST, report)
    shutil.copytree(candidate, BACKUP / 'frontend-dist-released')
    write_json(BACKUP / 'released-sha256.json', report['candidate_manifest'])
    print(json.dumps({'published': True, 'release_id': RELEASE, 'verification': report['verification']}))


def rollback():
    report = json.loads((HERE / 'release.json').read_text())
    assert report['deployment_complete']
    assert json.loads(LATEST.read_text())['release_id'] == RELEASE, 'A later release exists'
    assert digest(LIVE / 'index.html') == report['released_index_sha256'], 'Entry has changed'
    restore(report)
    shutil.copy2(BACKUP / 'previous-release.json', LATEST)
    write_json(HERE / 'rollback.json', {'rolled_back_at': datetime.now(timezone.utc).isoformat()})
    print(json.dumps({'rolled_back': True}))


if __name__ == '__main__':
    {'prepare': prepare, 'publish': publish, 'rollback': rollback}[sys.argv[1]]()
