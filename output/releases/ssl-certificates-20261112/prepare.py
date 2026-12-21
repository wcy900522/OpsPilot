"""Freeze SSL candidate and restore the last accepted entry before deployment."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import shutil

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
BACKUP = ROOT.parent / 'backups/ssl-certificates-20261112'
LIVE = ROOT / 'frontend/dist'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def manifest(path):
    return {str(p.relative_to(path)): digest(p) for p in path.rglob('*') if p.is_file()}

if __name__ == '__main__':
    assert not BACKUP.exists(), 'Release already prepared'
    previous = json.loads((ROOT / 'output/releases/latest-ui-release.json').read_text())
    accepted = Path(previous['backup_directory']) / 'frontend-dist-released'
    assert digest(accepted / 'index.html') == previous['released_index_sha256']
    BACKUP.mkdir(mode=0o700)
    shutil.copytree(LIVE, BACKUP / 'frontend-dist-candidate')
    shutil.copytree(accepted, BACKUP / 'frontend-dist-before')
    for release in sorted((ROOT.parent / 'backups').glob('*/frontend-dist-released')):
        for source in release.rglob('*'):
            if not source.is_file() or source.name == 'index.html':
                continue
            relative = source.relative_to(release)
            destination = LIVE / relative
            if destination.exists():
                assert digest(destination) == digest(source), f'Asset collision: {relative}'
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
    temporary = LIVE / 'index.html.ssl-prepare'
    shutil.copy2(accepted / 'index.html', temporary)
    os.replace(temporary, LIVE / 'index.html')
    assert digest(LIVE / 'index.html') == previous['released_index_sha256']
    sources = [
        'backend/app/api/router.py', 'backend/app/api/ssl_certificates.py',
        'backend/app/models/__init__.py', 'backend/app/models/ssl_certificate.py',
        'backend/app/schemas/ssl_certificate.py', 'backend/app/services/ssl_certificate_service.py',
        'backend/app/tasks/scheduler.py', 'backend/app/middleware/operation_log.py',
        'backend/alembic/versions/0010_ssl_certificates.py',
        'frontend/src/router/index.ts', 'frontend/src/api/ssl-certificates.js',
        'frontend/src/views/monitoring/Certificates.vue',
    ]
    for name in sources:
        target = BACKUP / 'source-released' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    before = {
        'backend/app/api/router.py': (ROOT / 'backend/app/api/router.py').read_text().replace('    ssl_certificates,\n', '').replace('api_router.include_router(ssl_certificates.router)\n', ''),
        'backend/app/models/__init__.py': (ROOT / 'backend/app/models/__init__.py').read_text().replace('from app.models.ssl_certificate import SslCertificate\n', ''),
    }
    scheduler = (ROOT / 'backend/app/tasks/scheduler.py').read_text()
    start = scheduler.index('    from app.services.ssl_certificate_service import run_due_checks\n')
    end = scheduler.index('    recovered = sync_service.recover_interrupted_tasks()', start)
    before['backend/app/tasks/scheduler.py'] = scheduler[:start] + scheduler[end:]
    audit = (ROOT / 'backend/app/middleware/operation_log.py').read_text()
    before['backend/app/middleware/operation_log.py'] = '\n'.join(line for line in audit.split('\n') if 're.compile(r"/monitoring/certificates' not in line)
    for name, content in before.items():
        target = BACKUP / 'source-before' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        compile(content, name, 'exec')
        target.write_text(content)
    report = {
        'release_id': 'ssl-certificates-20261112', 'previous_release_id': previous['release_id'],
        'prepared_at': datetime.now(timezone.utc).isoformat(), 'backup_directory': str(BACKUP),
        'before_index_sha256': previous['released_index_sha256'],
        'released_index_sha256': digest(BACKUP / 'frontend-dist-candidate/index.html'),
        'candidate_manifest': manifest(BACKUP / 'frontend-dist-candidate'),
        'source_sha256': {name: digest(ROOT / name) for name in sources},
        'accepted_entry_restored': True, 'deployment_complete': False,
    }
    (HERE / 'prepared.json').write_text(json.dumps(report, indent=2) + '\n')
    (BACKUP / 'previous-release.json').write_text(json.dumps(previous, indent=2) + '\n')
    print(json.dumps({key: value for key, value in report.items() if key not in {'candidate_manifest', 'source_sha256'}}))
