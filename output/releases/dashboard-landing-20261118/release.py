"""Prepare and publish the default dashboard entry under the host's I/O limits."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import ProxyHandler, Request, build_opener

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RELEASE = HERE.name
LIVE = ROOT / 'frontend/dist'
CANDIDATE = Path('/tmp') / f'{RELEASE}-dist'
BACKUP = ROOT.parent / 'backups' / RELEASE
LATEST = HERE.parent / 'latest-ui-release.json'
SOURCE = 'frontend/src/router/index.ts'
ORIGIN = 'http://129.211.221.190'
HTTP = build_opener(ProxyHandler({}))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    temporary = path.with_name(f'.{path.name}.{RELEASE}.next')
    temporary.write_bytes(data)
    os.replace(temporary, path)


def fetch(path):
    request = Request('http://127.0.0.1' + path, headers={'Host': ORIGIN.split('//', 1)[1]})
    with HTTP.open(request, timeout=8) as response:
        return response.read()


def check_entry(expected):
    for path in ('/', '/login', '/dashboard', '/cloud-resource-center/domains'):
        assert sha(fetch(path)) == expected, path
    assert json.loads(fetch('/api/health/ready'))['data']['status'] == 'healthy'


def prepare():
    previous = json.loads(LATEST.read_bytes())
    index = (LIVE / 'index.html').read_bytes()
    assert previous['deployment_complete'] and sha(index) == previous['released_index_sha256']
    source = (ROOT / SOURCE).read_bytes()
    assert re.search(rb"path: '/',\s+component: DefaultLayout,\s+redirect: \{ name: 'Dashboard' \}", source)
    match = re.search(rb"path: '([a-z-]+)',\s+name: 'Dashboard',", source)
    dashboard = json.dumps('/' + match[1].decode())
    script = (
        "if (window.location.pathname === '/') {\n"
        f"  window.location.replace({dashboard} + window.location.search + window.location.hash)\n"
        "}\n"
    ).encode()
    asset = f'assets/dashboard-entry-{sha(script)[:16]}.js'
    tag = f'    <script src="/{asset}"></script>\n'.encode()
    anchor = b'    <script type="module"'
    assert index.count(anchor) == 1 and b'dashboard-entry-' not in index

    CANDIDATE.mkdir()
    for name in previous['candidate_manifest']:
        if name == 'index.html':
            continue
        target = CANDIDATE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(LIVE / name)
    (CANDIDATE / asset).write_bytes(script)
    result = index.replace(anchor, tag + anchor, 1)
    (CANDIDATE / 'index.html').write_bytes(result)
    build = dict(asset=asset, asset_sha256=sha(script), index_sha256=sha(result),
                 source_sha256=sha(source), previous_release_id=previous['release_id'])
    (HERE / 'build.json').write_text(json.dumps(build, indent=2) + '\n')
    print(f'Prepared {asset} from the application dashboard route')


def publish():
    build = json.loads((HERE / 'build.json').read_bytes())
    log = (ROOT / 'output/playwright' / RELEASE / 'preview.log').read_text()
    browser = json.loads(log.split('### Result\n', 1)[1].splitlines()[0])
    checks = ('rootLogin', 'signedInRoot', 'directLogin', 'originalDeepLink', 'forcedPasswordChange')
    assert all(browser[key] is True for key in checks) and not browser['errors']
    previous_data = LATEST.read_bytes()
    previous = json.loads(previous_data)
    assert previous['release_id'] == build['previous_release_id']
    before = (LIVE / 'index.html').read_bytes()
    before_sha = sha(before)
    assert before_sha == previous['released_index_sha256']
    check_entry(before_sha)
    assert sha((ROOT / SOURCE).read_bytes()) == build['source_sha256']
    asset = build['asset']
    script = (CANDIDATE / asset).read_bytes()
    index = (CANDIDATE / 'index.html').read_bytes()
    assert sha(script) == build['asset_sha256'] and sha(index) == build['index_sha256']
    for name, expected in previous['candidate_manifest'].items():
        assert sha((LIVE / name).read_bytes()) == expected, name

    (BACKUP / 'frontend-dist-before').mkdir(parents=True)
    (BACKUP / 'frontend-dist-before/index.html').write_bytes(before)
    (BACKUP / 'previous-release.json').write_bytes(previous_data)
    atomic_write(LIVE / asset, script)
    try:
        atomic_write(LIVE / 'index.html', index)
        check_entry(build['index_sha256'])
        assert sha(fetch('/' + asset)) == build['asset_sha256']
    except Exception:
        atomic_write(LIVE / 'index.html', before)
        raise

    manifest = previous['candidate_manifest'] | {'index.html': sha(index), asset: sha(script)}
    report = dict(
        release_id=RELEASE,
        previous_release_id=previous['release_id'],
        published_at=datetime.now(timezone.utc).isoformat(),
        deployment_complete=True,
        public_url=ORIGIN,
        live_directory=str(LIVE),
        backup_directory=str(BACKUP),
        before_index_sha256=before_sha,
        released_index_sha256=sha(index),
        candidate_manifest=manifest,
        source_sha256=previous['source_sha256'] | {SOURCE: build['source_sha256']},
        changed_sources=[SOURCE],
        verification={'api_ready': True, 'build_mode': 'entry-only', 'preview': browser},
    )
    data = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode()
    atomic_write(HERE / 'release.json', data)
    atomic_write(LATEST, data)
    print(f'{RELEASE} published, dashboard entry and API verified')


def rollback():
    published = json.loads(LATEST.read_bytes())
    assert published['release_id'] == RELEASE
    assert sha((LIVE / 'index.html').read_bytes()) == published['released_index_sha256']
    previous_data = (BACKUP / 'previous-release.json').read_bytes()
    previous = json.loads(previous_data)
    before = (BACKUP / 'frontend-dist-before/index.html').read_bytes()
    assert sha(before) == previous['released_index_sha256']
    atomic_write(LIVE / 'index.html', before)
    check_entry(previous['released_index_sha256'])
    atomic_write(LATEST, previous_data)
    print(f"Restored {previous['release_id']}")


if __name__ == '__main__':
    {'prepare': prepare, 'publish': publish, 'rollback': rollback}[sys.argv[1]]()
