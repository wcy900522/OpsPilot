"""Publish or roll back the verified semantic colors."""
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
SOURCES = (
    'frontend/src/styles/index.css',
    'frontend/src/styles/semantic-colors.css',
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


def fetch(path):
    request = Request('http://127.0.0.1' + path, headers={
        'Host': PUBLIC_URL.removeprefix('http://'), 'Cache-Control': 'no-cache',
    })
    with HTTP.open(request, timeout=10) as response:
        return response.read()


def check_entry(index_sha):
    for name in ('/', '/cloud-resource-center/ecs', '/automation/executions', '/kubernetes/helm'):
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
    source_sha = previous['source_sha256'].copy()
    for path, sha in source_sha.items():
        original = BACKUP / 'source-before' / path if path in SOURCES else ROOT / path
        assert digest(original.read_bytes()) == sha, path
    for path in SOURCES:
        source_sha[path] = digest((ROOT / path).read_bytes())
        original = BACKUP / 'source-before' / path
        assert not original.exists() or source_sha[path] != digest(original.read_bytes()), path
    build = json.loads((HERE / 'build.json').read_text())
    assert build['mode'] == 'css-only' and build['base_release'] == previous['release_id']
    assert build['source_sha256'] == source_sha['frontend/src/styles/semantic-colors.css']
    assert build['compiled_sha256'] == digest((BUILD / build['stylesheet']).read_bytes())
    browser = json.loads((ROOT / 'output/playwright' / RELEASE / 'preview.json').read_text())
    assert len(browser['samples']) == 25 and not browser['errors']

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
                  candidate_manifest=manifest, source_sha256=source_sha, changed_sources=SOURCES,
                  backend_services_restarted=False, database_schema_changed=False, old_assets_retained=True,
                  verification=dict(static_files_verified=len(manifest), api_ready=True,
                                    color_samples=len(browser['samples']), build_mode=build['mode']))
    data = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode()
    atomic_write(HERE / 'release.json', data)
    atomic_write(LATEST, data)
    print(f'{RELEASE} published, {len(manifest)} files verified')


def rollback():
    report = json.loads((HERE / 'release.json').read_text())
    assert json.loads(LATEST.read_text())['release_id'] == RELEASE
    assert digest((LIVE / 'index.html').read_bytes()) == report['released_index_sha256']
    for name in SOURCES:
        assert digest((ROOT / name).read_bytes()) == report['source_sha256'][name], name
    previous_data = PREVIOUS_REPORT.read_bytes()
    previous = json.loads(previous_data)
    assert digest(PREVIOUS_INDEX.read_bytes()) == previous['released_index_sha256']
    for name in SOURCES:
        if name in previous['source_sha256']:
            assert digest((BACKUP / 'source-before' / name).read_bytes()) == previous['source_sha256'][name], name
    atomic_write(LIVE / 'index.html', PREVIOUS_INDEX.read_bytes())
    check_entry(previous['released_index_sha256'])
    for name in SOURCES:
        original = BACKUP / 'source-before' / name
        if original.exists():
            atomic_write(ROOT / name, original.read_bytes())
        else:
            (ROOT / name).unlink()
    atomic_write(LATEST, previous_data)
    print(f"Restored {previous['release_id']}")


if __name__ == '__main__':
    {'publish': publish, 'rollback': rollback}[sys.argv[1]]()
