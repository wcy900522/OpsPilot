"""Publish the scoped access controls with a source and frontend rollback."""
from __future__ import annotations

from datetime import datetime, timezone
import fcntl
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from sqlalchemy import text

from app.core.config import settings
from app.database.session import SessionLocal

RUN = Path('/tmp/opspilot-public-access-release-20261123')
ROOT = Path('/work/my_cmdb/cloudcmdb')
RELEASE = 'public-access-hardening-20261123'
BACKUP = ROOT.parent / 'backups' / RELEASE
EVIDENCE = ROOT / 'output/releases' / RELEASE
RECEIPT = EVIDENCE / 'release.json'
LATEST = EVIDENCE.parent / 'latest-ui-release.json'
LIVE = ROOT / 'frontend/dist'
API, SCHEDULER = 'infracontrolhub-api', 'infracontrolhub-scheduler'
HTTP = build_opener(ProxyHandler({}))
PROTECTED = (
    '/api/auth/me', '/api/accounts', '/api/log-center/audit', '/api/log-center/providers',
    '/api/cloud-resource-center/audit-views', '/api/dashboard/summary', '/api/finops/cost-line-items/export',
)
ENTRY = ('/', '/login', '/dashboard', '/cmdb/accounts', '/log-center/search', '/log-center/settings', '/finops/billing')
ACTIVE = {
    'sync_tasks': "status = 'running'",
    'cloud_resource_task': "status = 'running'",
    'finops_tasks': "status = 'running'",
    'automation_execution': "status = 'running'",
    'ops_sessions': "status = 'online' AND ended_at IS NULL",
    'ops_sessions_unified': "status = 'online' AND ended_at IS NULL",
    'kubernetes_exec_sessions': "status IN ('connecting','running','active') AND ended_at IS NULL",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def write(path, content):
    temporary = path.with_name(f'.{path.name}.{RELEASE}.next')
    with temporary.open('xb') as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def cmd(*args):
    result = subprocess.run(args, timeout=60, capture_output=True, text=True)
    require(result.returncode == 0, f'{args[0]} {args[1]} failed with status {result.returncode}')
    return result.stdout.strip()


def request(path):
    headers = {'Host': '129.211.221.190', 'Cache-Control': 'no-cache'}
    try:
        with HTTP.open(Request('http://127.0.0.1' + path, headers=headers), timeout=8) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, b''


def db_state():
    with SessionLocal() as db:
        db.execute(text('SET TRANSACTION READ ONLY'))
        active = {table: db.scalar(text(f'SELECT count(*) FROM {table} WHERE {criteria}')) for table, criteria in ACTIVE.items()}
        counts = db.execute(text("SELECT count(*), count(*) FILTER (WHERE access_key LIKE 'enc:v2:%'), count(*) FILTER (WHERE secret_key LIKE 'enc:v2:%') FROM cloud_accounts")).one()
        return {
            'revision': db.scalar(text('SELECT version_num FROM alembic_version')),
            'active_work': active,
            'admin_users': db.scalar(text("SELECT count(*) FROM users WHERE is_active = true AND role = 'admin'")),
            'cost_export_permission': db.scalar(text("SELECT count(*) FROM permissions WHERE code = 'finops:cost_export'")),
            'cloud_accounts': counts[0], 'bound_fields': counts[1] + counts[2],
        }


def state():
    status, data = request('/api/health/ready')
    require(status == 200 and json.loads(data)['data']['status'] == 'healthy', 'API readiness failed')
    anonymous = {path: request(path)[0] for path in PROTECTED}
    require(all(value == 401 for value in anonymous.values()), 'Protected routes must return 401 without authentication')
    pids = {name: int(cmd('systemctl', 'show', name, '-p', 'MainPID', '--value')) for name in (API, SCHEDULER)}
    require(all(pids.values()), 'API or scheduler stopped')
    heartbeat = Path(f'/proc/{pids[SCHEDULER]}/root/tmp/opspilot-scheduler-heartbeat')
    require(0 <= time.time() - float(heartbeat.read_text()) < 45, 'Scheduler heartbeat is stale')
    switches = {}
    for service, pid in pids.items():
        env = dict(item.split(b'=', 1) for item in Path(f'/proc/{pid}/environ').read_bytes().split(b'\0') if b'=' in item)
        require(env.get(b'CLOUD_ACCOUNT_KEY_FILE') == b'/etc/opspilot/cloud-account.key', 'Cloud key file configuration changed')
        require(env.get(b'CLOUD_ACCOUNT_BOUND_WRITES') == b'true', 'Bound credential writes are disabled')
        if service == API:
            switches = {
                'mfa': bool(env.get(b'ADMIN_MFA_SECRETS_FILE', str(settings.admin_mfa_secrets_file).encode())),
                'network_allowlist': bool(env.get(b'ADMIN_ACCESS_CIDRS', str(settings.admin_access_cidrs).encode())),
            }
    return {'ready': True, 'heartbeat': True, 'anonymous': anonymous, 'processes': pids, 'admin_controls': switches}


def cloud_credentials():
    python = ROOT / 'backend/venv/release-20261102/bin/python'
    env = os.environ | {'CLOUD_ACCOUNT_KEY_FILE': '/etc/opspilot/cloud-account.key',
                        'CLOUD_ACCOUNT_BOUND_WRITES': 'true', 'PYTHONDONTWRITEBYTECODE': '1'}
    result = subprocess.run(['runuser', '-u', 'opspilot', '--', str(python), '-m', 'scripts.cloud_credential_encryption'],
                            cwd=ROOT / 'backend', env=env, timeout=15, capture_output=True, text=True)
    require(result.returncode == 0, 'Cloud credential check failed as the production service user')
    report = json.loads(result.stdout)
    require(report['accounts'] > 0 and report['bound'] == report['accounts'] * 2, 'Unexpected encrypted credential counts')
    return report


def preflight():
    require(settings.app_env == 'production' and settings.postgres_host in {'127.0.0.1', 'localhost'}, 'Expected the native production configuration')
    runtime = state()
    require(not any(runtime['admin_controls'].values()), 'Unexpected admin enforcement configuration. Confirm the management access settings first.')
    data = db_state()
    require(data['bound_fields'] == data['cloud_accounts'] * 2 > 0, 'Unexpected credential storage formats')
    old = json.loads(LATEST.read_bytes())
    require(digest(LIVE / 'index.html') == old['released_index_sha256'], 'Production entry hash does not match the known release')
    require(request('/login')[0] == 200, 'Production frontend entry is unavailable')
    return {'production': runtime, 'database': data, 'credentials': cloud_credentials(), 'frontend_release': old['release_id']}


def idle():
    for attempt in range(19):
        active = db_state()['active_work']
        if not any(active.values()):
            return
        if attempt < 18:
            time.sleep(3)
    raise RuntimeError(f'Production tasks or sessions are active: {active}')


def restart():
    cmd('systemctl', 'restart', API, SCHEDULER)
    for _ in range(50):
        try:
            return state()
        except (OSError, ValueError, RuntimeError):
            time.sleep(1)
    raise RuntimeError('API or scheduler did not return healthy after restart')


def verify_sources(directory, manifest, key):
    for relative, phases in manifest.items():
        expected = phases[key]
        file = directory / relative
        require((file.is_file() and digest(file) == expected) if expected else not file.exists(),
                f'{key} source hash differs for {relative}')


def restore_backend(manifest):
    verify_sources(BACKUP / 'source-before', manifest, 'before')
    for path, phases in manifest.items():
        if path.startswith('backend/app/'):
            target = ROOT / path
            if phases['before']:
                write(target, (BACKUP / 'source-before' / path).read_bytes())
            elif target.exists():
                target.replace(BACKUP / 'rolled-back-admin_access.py')
    return restart()


def publish_backend():
    require(not BACKUP.exists() and not RECEIPT.exists(), 'A release or rollback with this ID already exists')
    report = {'release_id': RELEASE, 'started_at': timestamp(), 'backend_published': False,
              'frontend_published': False, 'before': preflight(), 'backup_directory': str(BACKUP)}
    plan = json.loads((RUN / 'source-manifest.json').read_bytes())
    verify_sources(RUN / 'source-before', plan, 'before')
    verify_sources(RUN / 'source-after', plan, 'after')
    verify_sources(ROOT, plan, 'after')
    idle()
    BACKUP.mkdir(mode=0o700)
    EVIDENCE.mkdir(exist_ok=True)
    write(EVIDENCE / 'release.py', Path(__file__).read_bytes())
    for phase in ('source-before', 'source-after'):
        shutil.copytree(RUN / phase, BACKUP / phase)
    write(BACKUP / 'source-manifest.json', json_bytes(plan))
    write(RECEIPT, json_bytes(report))
    try:
        report['production'] = restart()
        require(all(report['production']['processes'][unit] != report['before']['production']['processes'][unit]
                    for unit in (API, SCHEDULER)), 'Expected both services to pick up the release')
        require(not any(report['production']['admin_controls'].values()), 'Unexpected administrator enforcement change')
        after = db_state()
        require(after['revision'] == report['before']['database']['revision'], 'Unexpected schema revision change')
        require(after['cost_export_permission'] == 1, 'The new CSV export permission is not seeded')
        require(after['cloud_accounts'] == report['before']['database']['cloud_accounts'], 'Unexpected cloud account change')
        report['database'] = after
        report['credentials'] = cloud_credentials()
        require(report['credentials'] == report['before']['credentials'], 'Credential check differs after restart')
        verify_sources(ROOT, plan, 'after')
        report['backend_published'] = True
        report['backend_published_at'] = timestamp()
        write(RECEIPT, json_bytes(report))
    except Exception as exc:
        report['error'] = str(exc)
        report['rollback'] = restore_backend(plan)
        write(RECEIPT, json_bytes(report))
        raise
    return {key: report[key] for key in ('backend_published', 'backend_published_at', 'production', 'database', 'credentials')}


def check_entry(index, manifest):
    for url in ENTRY:
        status, body = request(url)
        require(status == 200 and sha256(body).hexdigest() == index, f'Frontend entry failed: {url}')
    for path, expected in manifest.items():
        if path != 'index.html':
            status, body = request('/' + path)
            require(status == 200 and sha256(body).hexdigest() == expected, f'Frontend asset failed: {path}')
    return state()


def publish_frontend():
    report = json.loads(RECEIPT.read_bytes())
    require(report['backend_published'] and not report['frontend_published'], 'Expected the backend-only release')
    old_info = LATEST.read_bytes()
    old = json.loads(old_info)
    old_index = (LIVE / 'index.html').read_bytes()
    require(sha256(old_index).hexdigest() == old['released_index_sha256'], 'Current entry changed since the latest recorded release')
    preview = json.loads((RUN / 'frontend-candidate.json').read_bytes())
    require(all(preview['browser'].values()), 'A candidate browser check failed')
    candidate = RUN / 'dist'
    assets = {str(path.relative_to(candidate)): digest(path) for path in sorted(candidate.rglob('*')) if path.is_file()}
    require(assets == preview['manifest'], 'Candidate asset manifest changed')
    verify_sources(ROOT, json.loads((BACKUP / 'source-manifest.json').read_bytes()), 'after')
    for path, expected in old['candidate_manifest'].items():
        require(digest(LIVE / path) == expected, f'Existing release asset changed: {path}')
    saved = BACKUP / 'frontend-dist-before'
    saved.mkdir()
    write(saved / 'index.html', old_index)
    write(BACKUP / 'previous-ui-release.json', old_info)
    for path, expected in assets.items():
        if path != 'index.html':
            destination = LIVE / path
            if destination.exists():
                require(digest(destination) == expected, f'Hashed asset collision: {path}')
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                write(destination, (candidate / path).read_bytes())
    try:
        write(LIVE / 'index.html', (candidate / 'index.html').read_bytes())
        verification = check_entry(assets['index.html'], assets)
        ui = {'release_id': RELEASE, 'previous_release_id': old['release_id'], 'published_at': timestamp(),
              'deployment_complete': True, 'released_index_sha256': assets['index.html'], 'candidate_manifest': assets,
              'backup_directory': str(BACKUP), 'before_index_sha256': old['released_index_sha256'],
              'source_sha256': old['source_sha256'] | preview['sources'], 'live_directory': str(LIVE),
              'public_url': old['public_url'], 'verification': verification}
        write(LATEST, json_bytes(ui))
        report.update({'frontend_published': True, 'frontend_published_at': ui['published_at'],
                       'frontend_assets': len(assets) - 1, 'frontend_browser': preview['browser'],
                       'frontend_hash': assets['index.html']})
        write(RECEIPT, json_bytes(report))
    except Exception:
        write(LIVE / 'index.html', old_index)
        if LATEST.read_bytes() != old_info:
            write(LATEST, old_info)
        check_entry(old['released_index_sha256'], {})
        raise
    return {'published': True, 'asset_count': len(assets) - 1, 'routes': len(ENTRY), 'frontend_browser': preview['browser']}


def rollback():
    report = json.loads(RECEIPT.read_bytes())
    idle()
    if report['frontend_published']:
        old_info = (BACKUP / 'previous-ui-release.json').read_bytes()
        old = json.loads(old_info)
        index = (BACKUP / 'frontend-dist-before/index.html').read_bytes()
        require(sha256(index).hexdigest() == old['released_index_sha256'], 'Previous entry backup corrupt')
        require(digest(LIVE / 'index.html') == report['frontend_hash'], 'A newer frontend exists')
        write(LIVE / 'index.html', index)
        write(LATEST, old_info)
    plan = json.loads((BACKUP / 'source-manifest.json').read_bytes())
    verify_sources(ROOT, plan, 'after')
    report['rollback'] = restore_backend(plan)
    report['rolled_back_at'] = timestamp()
    write(RECEIPT, json_bytes(report))
    return report['rollback']


if __name__ == '__main__':
    operation = {'preflight': preflight, 'backend': publish_backend, 'frontend': publish_frontend, 'rollback': rollback}
    action = sys.argv[1]
    if action == 'preflight':
        report = preflight()
    else:
        with Path('/run/opspilot-public-access-release.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            report = operation[action]()
    print(json.dumps(report, ensure_ascii=False), flush=True)
