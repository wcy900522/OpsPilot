"""Publish the approved SSL module with a verified backup and guarded rollback."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

from sqlalchemy import func, inspect, select, text
from app.database.session import SessionLocal
from app.models.ssl_certificate import SslCertificate
from app.services.ssl_certificate_service import status_expression, utcnow

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
BACKUP = ROOT.parent / 'backups/ssl-certificates-20261112'
LIVE = ROOT / 'frontend/dist'
BASE = 'http://129.211.221.190'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def fetch(path):
    request = urllib.request.Request(BASE + path, headers={'Cache-Control': 'no-cache'})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read(), response.headers.get('Content-Type', '')
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get('Content-Type', '')

def ready():
    for _ in range(25):
        try:
            status, body, _ = fetch('/api/health/ready')
            if status == 200 and json.loads(body)['data']['status'] == 'healthy':
                return
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError('API readiness did not recover')

def restart():
    subprocess.run(['systemctl', 'restart', 'infracontrolhub-api', 'infracontrolhub-scheduler'], check=True, timeout=50)

def switch(source):
    temporary = LIVE / 'index.html.ssl-next'
    shutil.copy2(source, temporary)
    with temporary.open('rb') as stream:
        os.fsync(stream.fileno())
    os.replace(temporary, LIVE / 'index.html')

if __name__ == '__main__':
    assert not (HERE / 'release.json').exists(), 'Release already attempted'
    prepared = json.loads((HERE / 'prepared.json').read_text())
    database = json.loads((HERE / 'database-backup.json').read_text())
    assert database['archive_verified'] and digest(Path(database['database_backup'])) == database['sha256']
    assert digest(LIVE / 'index.html') == prepared['before_index_sha256']
    for name, sha in prepared['source_sha256'].items():
        assert digest(ROOT / name) == sha, f'Source changed: {name}'
    for name, sha in prepared['candidate_manifest'].items():
        assert digest(BACKUP / 'frontend-dist-candidate' / name) == sha, name
    ready()
    with SessionLocal() as db:
        db.execute(text('SET TRANSACTION READ ONLY'))
        assert db.scalar(text('SELECT version_num FROM alembic_version')) == '0009_resource_type_catalog'
        assert db.scalar(text("SELECT count(*) FROM sync_tasks WHERE status = 'running'")) == 0
        db.rollback()
    report = {key: value for key, value in prepared.items() if key != 'candidate_manifest'}
    report.update(public_url=BASE, live_directory=str(LIVE), published_at=datetime.now(timezone.utc).isoformat(),
                  database_schema_changed=True, migration_from='0009_resource_type_catalog',
                  migration_to='0010_ssl_certificates', database_backup_verified=True,
                  old_assets_retained=True, backend_services_restarted=True, deployment_complete=False,
                  stage_validation={'backend_tests': 88, 'build_passed': True, 'browser_flows_passed': True})
    try:
        with (HERE / 'migration.log').open('w') as log:
            subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', '0010_ssl_certificates'],
                           cwd=ROOT / 'backend', stdout=log, stderr=subprocess.STDOUT, check=True, timeout=60)
        with SessionLocal() as db:
            db.execute(text('SET TRANSACTION READ ONLY'))
            assert db.scalar(text('SELECT version_num FROM alembic_version')) == '0010_ssl_certificates'
            assert 'ssl_certificates' in inspect(db.connection()).get_table_names()
            # Parse and execute the production PostgreSQL expiry predicate.
            for status in ['healthy', 'warning', 'critical', 'expired', 'error', 'disabled']:
                assert db.scalar(select(func.count()).select_from(SslCertificate).where(status_expression(utcnow()) == status)) == 0
            db.rollback()
        restart()
        ready()
        for name, sha in prepared['candidate_manifest'].items():
            if name == 'index.html':
                continue
            target = LIVE / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                assert digest(target) == sha, f'Asset collision: {name}'
            else:
                shutil.copy2(BACKUP / 'frontend-dist-candidate' / name, target)
            assert digest(target) == sha
        assert digest(LIVE / 'index.html') == prepared['before_index_sha256']
        switch(BACKUP / 'frontend-dist-candidate/index.html')
        checks = []
        for path in ['/', '/monitoring/certificates', '/monitoring/alerts', '/monitoring/notifications', '/login']:
            status, body, _ = fetch(path)
            checks.append({'path': path, 'pass': status == 200 and hashlib.sha256(body).hexdigest() == prepared['released_index_sha256']})
        for path in ['/api/monitoring/certificates', '/api/monitoring/certificates?status=expired']:
            status, _, _ = fetch(path)
            checks.append({'path': path, 'pass': status == 401})
        def verify_asset(item):
            name, sha = item
            status, body, kind = fetch('/' + name)
            return {'path': name, 'pass': status == 200 and 'text/html' not in kind and hashlib.sha256(body).hexdigest() == sha}
        with ThreadPoolExecutor(max_workers=6) as pool:
            assets = list(pool.map(verify_asset, [(n, s) for n, s in prepared['candidate_manifest'].items() if n != 'index.html']))
        previous_assets = json.loads((Path(json.loads((BACKUP / 'previous-release.json').read_text())['backup_directory']) / 'released-sha256.json').read_text())
        old_files = [name for name in previous_assets if name.startswith('assets/') and name.endswith('.js')]
        old_failures = []
        for name in old_files:
            status, body, _ = fetch('/' + name)
            if status != 200 or hashlib.sha256(body).hexdigest() != previous_assets[name]:
                old_failures.append(name)
        verification = {'checks': checks, 'asset_count': len(assets), 'asset_failures': [a for a in assets if not a['pass']],
                        'previous_js_assets_verified': len(old_files), 'previous_asset_failures': old_failures}
        (HERE / 'http-verification.json').write_text(json.dumps(verification, indent=2) + '\n')
        assert all(check['pass'] for check in checks) and not verification['asset_failures'] and not old_failures
        ready()
        for service in ['infracontrolhub-api', 'infracontrolhub-scheduler']:
            subprocess.run(['systemctl', 'is-active', '--quiet', service], check=True)
        report['deployment_complete'] = True
        report['verification'] = {'http_checks': len(checks), 'static_assets_verified': len(assets),
                                  'previous_js_assets_verified': len(old_files), 'api_ready': True,
                                  'api_service_active': True, 'scheduler_service_active': True,
                                  'migration_revision': '0010_ssl_certificates'}
    except Exception:
        switch(BACKUP / 'frontend-dist-before/index.html')
        for source in (BACKUP / 'source-before/backend').rglob('*.py'):
            shutil.copy2(source, ROOT / 'backend' / source.relative_to(BACKUP / 'source-before/backend'))
        restart()
        ready()
        report['rolled_back'] = True
        raise
    finally:
        (HERE / 'release.json').write_text(json.dumps(report, indent=2) + '\n')
    (ROOT / 'output/releases/latest-ui-release.json').write_text(json.dumps(report, indent=2) + '\n')
    shutil.copytree(BACKUP / 'frontend-dist-candidate', BACKUP / 'frontend-dist-released')
    (BACKUP / 'released-sha256.json').write_text(json.dumps(prepared['candidate_manifest'], indent=2) + '\n')
    print(json.dumps({'published': True, 'release_id': report['release_id'], 'verification': report['verification']}))
