"""Publish or roll back the validated domain menu change."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from urllib.request import ProxyHandler, Request, build_opener

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RELEASE = HERE.name
BACKUP = ROOT.parent / 'backups' / RELEASE
LIVE = ROOT / 'frontend/dist'
BUILD = Path('/tmp') / f'{RELEASE}-dist'
LATEST = HERE.parent / 'latest-ui-release.json'
SOURCE = 'frontend/src/router/index.ts'
PREVIOUS_REPORT = BACKUP / 'previous-release.json'
PREVIOUS_INDEX = BACKUP / 'frontend-dist-before/index.html'
PREVIOUS_SOURCE = BACKUP / 'source-before' / SOURCE
PUBLIC_URL = 'http://129.211.221.190'
HTTP = build_opener(ProxyHandler({}))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    temporary = path.with_name(f'.{path.name}.{RELEASE}.next')
    temporary.write_bytes(data)
    os.replace(temporary, path)


def fetch(path):
    request = Request('http://127.0.0.1' + path, headers={
        'Host': PUBLIC_URL.removeprefix('http://'), 'Cache-Control': 'no-cache',
    })
    with HTTP.open(request, timeout=10) as response:
        return response.read()


def check_entry(index_sha):
    for name in ('/', '/cloud-resource-center/domains', '/cloud-resource-center/dns'):
        assert digest(fetch(name)) == index_sha, name
    assert json.loads(fetch('/api/health/ready'))['data']['status'] == 'healthy'


def publish():
    assert not (HERE / 'release.json').exists(), 'Release already published'
    previous_data = LATEST.read_bytes()
    previous = json.loads(previous_data)
    assert previous['deployment_complete']
    before_sha = previous['released_index_sha256']
    check_entry(before_sha)
    assert digest((LIVE / 'index.html').read_bytes()) == before_sha
    assert digest(PREVIOUS_SOURCE.read_bytes()) == previous['source_sha256'][SOURCE]
    source_sha = previous['source_sha256'].copy()
    for path, sha in source_sha.items():
        if path != SOURCE:
            assert digest((ROOT / path).read_bytes()) == sha, path
    source_sha[SOURCE] = digest((ROOT / SOURCE).read_bytes())
    assert source_sha[SOURCE] != previous['source_sha256'][SOURCE]
    assert 'built in' in (HERE / 'build.log').read_text()
    browser_log = ROOT / 'output/playwright' / RELEASE / 'preview.log'
    browser = json.loads(browser_log.read_text().split('### Result\n', 1)[1].splitlines()[0])
    assert browser == dict(secondLevelMenu=True, domainsPage=True, domainFilter=True, dnsMenu=True, pageErrors=[])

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
        atomic_write(LIVE / 'index.html', (BUILD / 'index.html').read_bytes())
        check_entry(index_sha)
        for path, sha in manifest.items():
            if path != 'index.html':
                assert digest(fetch('/' + path)) == sha, path
    except Exception:
        atomic_write(LIVE / 'index.html', PREVIOUS_INDEX.read_bytes())
        raise

    report = dict(release_id=RELEASE, previous_release_id=previous['release_id'],
                  published_at=datetime.now(timezone.utc).isoformat(), deployment_complete=True,
                  public_url=PUBLIC_URL, live_directory=str(LIVE), backup_directory=str(BACKUP),
                  before_index_sha256=before_sha, released_index_sha256=index_sha,
                  candidate_manifest=manifest, source_sha256=source_sha, changed_sources=[SOURCE],
                  backend_services_restarted=False, database_schema_changed=False, old_assets_retained=True,
                  verification=dict(static_files_verified=len(manifest), api_ready=True, browser=browser))
    data = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode()
    atomic_write(HERE / 'release.json', data)
    atomic_write(LATEST, data)
    print(f'{RELEASE} published, {len(manifest)} files verified')


def rollback():
    report = json.loads((HERE / 'release.json').read_text())
    assert json.loads(LATEST.read_text())['release_id'] == RELEASE
    assert digest((LIVE / 'index.html').read_bytes()) == report['released_index_sha256']
    assert digest((ROOT / SOURCE).read_bytes()) == report['source_sha256'][SOURCE]
    previous_data = PREVIOUS_REPORT.read_bytes()
    previous = json.loads(previous_data)
    assert digest(PREVIOUS_INDEX.read_bytes()) == previous['released_index_sha256']
    assert digest(PREVIOUS_SOURCE.read_bytes()) == previous['source_sha256'][SOURCE]
    atomic_write(LIVE / 'index.html', PREVIOUS_INDEX.read_bytes())
    check_entry(previous['released_index_sha256'])
    atomic_write(ROOT / SOURCE, PREVIOUS_SOURCE.read_bytes())
    atomic_write(LATEST, previous_data)
    print(f"Restored {previous['release_id']}")


if __name__ == '__main__':
    {'publish': publish, 'rollback': rollback}[sys.argv[1]]()
