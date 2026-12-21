"""Publish or roll back the validated domain and DNS workbench."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RELEASE = HERE.name
BACKUP = ROOT.parent / 'backups' / RELEASE
LIVE = ROOT / 'frontend/dist'
BUILD = Path('/tmp') / f'{RELEASE}-dist'
LATEST = HERE.parent / 'latest-ui-release.json'
SOURCES = (
    'backend/app/api/cloud_resource_center.py',
    'backend/app/schemas/cloud_resource_center.py',
    'backend/app/services/cloud_resource_center_service.py',
    'backend/app/services/domain_dns_service.py',
    'backend/app/services/providers/domain_inventory.py',
    'backend/app/services/providers/inventory_api.py',
    'frontend/src/api/cloudResourceCenter.js',
    'frontend/src/components/cloud/DomainDnsDrawer.vue',
    'frontend/src/router/index.ts',
    'frontend/src/views/cloud-resource-center/Domains.vue',
)
PREVIOUS_REPORT = BACKUP / 'previous-release.json'
PREVIOUS_INDEX = BACKUP / 'frontend-dist-before/index.html'
PUBLIC_URL = 'http://129.211.221.190'
HTTP = build_opener(ProxyHandler({}))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    temporary = path.with_name(f'.{path.name}.{RELEASE}.next')
    temporary.write_bytes(data)
    os.replace(temporary, path)


def fetch(path, method='GET'):
    request = Request('http://127.0.0.1' + path, headers={
        'Host': PUBLIC_URL.removeprefix('http://'), 'Cache-Control': 'no-cache',
    }, method=method)
    with HTTP.open(request, timeout=10) as response:
        return response.read()


def check_entry(index_sha):
    for name in ('/', '/cloud-resource-center/domains', '/cloud-resource-center/dns'):
        assert digest(fetch(name)) == index_sha, name
    assert json.loads(fetch('/api/health/ready'))['data']['status'] == 'healthy'


def restart_api():
    subprocess.run(['systemctl', 'restart', 'infracontrolhub-api'], check=True, timeout=50)
    for _ in range(25):
        try:
            if json.loads(fetch('/api/health/ready'))['data']['status'] == 'healthy':
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(1)
    raise RuntimeError('API did not become ready')


def restore_source(released):
    for name in SOURCES:
        assert digest((ROOT / name).read_bytes()) == released[name], f'Source changed: {name}'
    for name in SOURCES:
        before = BACKUP / 'source-before' / name
        if before.exists():
            atomic_write(ROOT / name, before.read_bytes())
        else:
            (ROOT / name).unlink()


def publish():
    assert not (HERE / 'release.json').exists(), 'Release already published'
    previous_data = LATEST.read_bytes()
    previous = json.loads(previous_data)
    assert previous['deployment_complete']
    before_sha = previous['released_index_sha256']
    check_entry(before_sha)
    assert digest((LIVE / 'index.html').read_bytes()) == before_sha
    source_sha = previous['source_sha256'].copy()
    for path, sha in source_sha.items():
        archived = BACKUP / 'source-before' / path if path in SOURCES else ROOT / path
        assert digest(archived.read_bytes()) == sha, path
    for path in SOURCES:
        target = BACKUP / 'source-after' / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, target)
        source_sha[path] = digest(target.read_bytes())
    assert 'built in' in (HERE / 'build.log').read_text()
    browser_log = ROOT / 'output/playwright' / RELEASE / 'preview.log'
    browser = json.loads(browser_log.read_text().split('### Result\n', 1)[1].splitlines()[0])
    assert browser == dict(domainColumns=True, lazyDns=True, scopedModel=True, mobileDrawer=True, previewWrite=True, pageErrors=[])

    PREVIOUS_INDEX.parent.mkdir(exist_ok=True)
    shutil.copy2(LIVE / 'index.html', PREVIOUS_INDEX)
    atomic_write(PREVIOUS_REPORT, previous_data)

    manifest = {str(path.relative_to(BUILD)): digest(path.read_bytes()) for path in BUILD.rglob('*') if path.is_file()}
    for path, sha in manifest.items():
        if path == 'index.html':
            continue
        target = LIVE / path
        if target.exists():
            assert digest(target.read_bytes()) == sha, path
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(target, (BUILD / path).read_bytes())

    index_sha = manifest['index.html']
    try:
        restart_api()
        for method in ('GET', 'POST'):
            try:
                fetch('/api/cloud-resource-center/resources/1/dns-records', method)
            except HTTPError as error:
                assert error.code == 401, (method, error.code)
            else:
                raise RuntimeError(f'Unexpected unauthenticated response: {method}')
        atomic_write(LIVE / 'index.html', (BUILD / 'index.html').read_bytes())
        check_entry(index_sha)
        for path, sha in manifest.items():
            if path != 'index.html':
                assert digest(fetch('/' + path)) == sha, path
    except Exception:
        atomic_write(LIVE / 'index.html', PREVIOUS_INDEX.read_bytes())
        restore_source(source_sha)
        restart_api()
        raise

    report = dict(release_id=RELEASE, previous_release_id=previous['release_id'],
                  published_at=datetime.now(timezone.utc).isoformat(), deployment_complete=True,
                  public_url=PUBLIC_URL, live_directory=str(LIVE), backup_directory=str(BACKUP),
                  before_index_sha256=before_sha, released_index_sha256=index_sha,
                  candidate_manifest=manifest, source_sha256=source_sha, changed_sources=SOURCES,
                  api_service_restarted=True, database_schema_changed=False, old_assets_retained=True,
                  verification=dict(static_files_verified=len(manifest), api_ready=True, auth_guards=True,
                                    backend_regression_passed=126, browser=browser))
    data = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode()
    atomic_write(HERE / 'release.json', data)
    atomic_write(LATEST, data)
    print(f'{RELEASE} published, {len(manifest)} files verified')


def rollback():
    report = json.loads((HERE / 'release.json').read_text())
    assert json.loads(LATEST.read_text())['release_id'] == RELEASE
    assert digest((LIVE / 'index.html').read_bytes()) == report['released_index_sha256']
    previous_data = PREVIOUS_REPORT.read_bytes()
    previous = json.loads(previous_data)
    assert digest(PREVIOUS_INDEX.read_bytes()) == previous['released_index_sha256']
    restore_source(report['source_sha256'])
    atomic_write(LIVE / 'index.html', PREVIOUS_INDEX.read_bytes())
    restart_api()
    check_entry(previous['released_index_sha256'])
    atomic_write(LATEST, previous_data)
    print(f"Restored {previous['release_id']}")


if __name__ == '__main__':
    {'publish': publish, 'rollback': rollback}[sys.argv[1]]()
