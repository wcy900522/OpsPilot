"""Publish or roll back the verified frontend navigation build."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

EVIDENCE = Path(__file__).resolve().parent
ROOT = EVIDENCE.parents[2]
RELEASE = EVIDENCE.name
LIVE = ROOT / 'frontend/dist'
CANDIDATE = Path('/tmp/opspilot-navigation-20261119-dist')
BACKUP = ROOT.parent / 'backups' / RELEASE
LATEST = EVIDENCE.parent / 'latest-ui-release.json'
HTTP = build_opener(ProxyHandler({}))
SITE_HOST = '129.211.221.190'
ENTRY_PATHS = ('/', '/login', '/dashboard', '/cmdb/assets', '/cloud-resource-center/domains',
               '/applications', '/applications/topology?view=3d', '/finops/cost-analysis',
               '/cicd/pipelines', '/cicd/history', '/kubernetes/workloads/pods',
               '/monitoring/kubernetes', '/log-center/audit', '/automation/schedules',
               '/operations/sessions', '/system/users')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifest(directory):
    return {str(path.relative_to(directory)): digest(path.read_bytes())
            for path in sorted(directory.rglob('*')) if path.is_file()}


def write_atomic(path, content):
    temporary = path.with_name(f'.{path.name}.{RELEASE}.next')
    with temporary.open('wb') as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def request(path):
    probe = Request('http://127.0.0.1' + path, headers={'Host': SITE_HOST})
    with HTTP.open(probe, timeout=8) as response:
        return response.read()


def check_site(index_sha):
    for path in ENTRY_PATHS:
        assert digest(request(path)) == index_sha, path
    assert json.loads(request('/api/health/ready'))['data']['status'] == 'healthy'
    try:
        request('/api/auth/me')
    except HTTPError as error:
        assert error.code == 401, error.code
    else:
        raise AssertionError('Unauthenticated profile request succeeded')


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def publish():
    previous_metadata = LATEST.read_bytes()
    previous = json.loads(previous_metadata)
    prior_index = (LIVE / 'index.html').read_bytes()
    assert digest(prior_index) == previous['released_index_sha256']
    check_site(digest(prior_index))

    tested = json.loads((EVIDENCE / 'candidate-validation.json').read_bytes())
    browser = tested['browser']
    assert browser['guestRedirect'] and not browser['errors']
    report = browser['report']
    assert report['admin'] == 110 and report['viewer'] == 79 and report['ordinaryRoles'] == 6
    assert all(report[key] is True for key in ('dashboard', 'roleScopedSearch', 'applicationSamePath',
        'nestedRefresh', 'breadcrumb', 'legacy', 'browserHistory', 'unauthorizedRedirect', 'desktopCollapse', 'mobile'))
    routes = json.loads((EVIDENCE / 'routes-and-permissions.json').read_bytes())
    assert routes['pageCount'] == 110 and routes['legacyRoutes'] == 32
    assert routes['sourceRoutesAndGuardPreserved'] and routes['protectedDashboardUnchanged']
    assert tested['manifest'] == manifest(CANDIDATE)
    for file, sha in tested['source_sha256'].items():
        assert digest((ROOT / file).read_bytes()) == sha, file
    files = tested['manifest']
    for file, sha in previous['candidate_manifest'].items():
        assert digest((LIVE / file).read_bytes()) == sha, file
    for file, sha in files.items():
        destination = LIVE / file
        if file != 'index.html' and destination.exists():
            assert digest(destination.read_bytes()) == sha, file

    (BACKUP / 'frontend-dist-before').mkdir(parents=True)
    (BACKUP / 'frontend-dist-before/index.html').write_bytes(prior_index)
    (BACKUP / 'previous-release.json').write_bytes(previous_metadata)
    (BACKUP / 'before-sha256.json').write_bytes(json_bytes(manifest(LIVE)))

    for file in files.keys() - {'index.html'}:
        destination = LIVE / file
        if not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(destination, (CANDIDATE / file).read_bytes())

    assert digest((LIVE / 'index.html').read_bytes()) == digest(prior_index)
    try:
        write_atomic(LIVE / 'index.html', (CANDIDATE / 'index.html').read_bytes())
        check_site(files['index.html'])
        for file, sha in files.items():
            if file != 'index.html':
                assert digest(request('/' + file)) == sha, file
    except Exception:
        write_atomic(LIVE / 'index.html', prior_index)
        check_site(digest(prior_index))
        raise

    report = {
        'release_id': RELEASE,
        'previous_release_id': previous['release_id'],
        'published_at': datetime.now(timezone.utc).isoformat(),
        'deployment_complete': True,
        'public_url': f'http://{SITE_HOST}',
        'live_directory': str(LIVE),
        'before_index_sha256': digest(prior_index),
        'released_index_sha256': files['index.html'],
        'candidate_manifest': files,
        'source_sha256': previous['source_sha256'] | tested['source_sha256'],
        'backup_directory': str(BACKUP),
        'verification': {
            'routes': len(ENTRY_PATHS),
            'assets': len(files) - 1,
            'api_ready': True,
            'unauthenticated_profile': 401,
            'preview': browser,
        },
    }
    write_atomic(EVIDENCE / 'release.json', json_bytes(report))
    write_atomic(LATEST, json_bytes(report))
    print(f'Published {RELEASE}. Verified {len(ENTRY_PATHS)} routes and {len(files) - 1} assets.')


def rollback():
    current = json.loads(LATEST.read_bytes())
    assert current['release_id'] == RELEASE
    assert digest((LIVE / 'index.html').read_bytes()) == current['released_index_sha256']
    previous_data = (BACKUP / 'previous-release.json').read_bytes()
    previous = json.loads(previous_data)
    before = (BACKUP / 'frontend-dist-before/index.html').read_bytes()
    assert digest(before) == previous['released_index_sha256']
    write_atomic(LIVE / 'index.html', before)
    check_site(previous['released_index_sha256'])
    write_atomic(LATEST, previous_data)
    print(f"Restored {previous['release_id']}.")


if __name__ == '__main__':
    {'publish': publish, 'rollback': rollback}[sys.argv[1]]()
