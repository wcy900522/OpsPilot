"""Prepare a scoped candidate from the current frozen production release."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil


ROOT = Path('/work/my_cmdb/cloudcmdb')
RELEASE_ID = 'knowledge-governance-backup-search-20261210'
PREVIOUS_ID = 'knowledge-center-phase1-20261209'
RELEASE_ROOT = ROOT / 'output/releases' / RELEASE_ID
PREVIOUS_ROOT = ROOT / 'output/releases' / PREVIOUS_ID
PREVIOUS_CANDIDATE = PREVIOUS_ROOT / 'candidate'
PREVIOUS_BACKEND = PREVIOUS_CANDIDATE / 'backend'
LIVE_FRONTEND = ROOT / 'frontend/dist'
BACKUP_ROOT = ROOT.parent / 'backups' / RELEASE_ID

OVERLAY = (
    'backend/.env.example',
    'backend/app/api/knowledge.py',
    'backend/app/core/config.py',
    'backend/app/models/knowledge.py',
    'backend/app/models/__init__.py',
    'backend/app/schemas/knowledge.py',
    'backend/app/services/knowledge/seed.py',
    'backend/app/services/knowledge/service.py',
    'backend/app/services/knowledge/storage.py',
    'backend/alembic/versions/0014_knowledge_governance_search.py',
    'backend/scripts/knowledge_acceptance_setup.py',
    'backend/scripts/knowledge_backup.py',
    'backend/scripts/knowledge_backup_acceptance.py',
    'backend/scripts/knowledge_browser_acceptance.sh',
    'backend/scripts/knowledge_maintenance.py',
    'backend/scripts/knowledge_pg_validation.py',
    'backend/scripts/knowledge_verify.sh',
    'backend/tests/test_knowledge_center.py',
    'backend/tests/test_knowledge_backup.py',
    'frontend/src/api/knowledge.js',
    'frontend/src/views/knowledge/KnowledgeDocument.vue',
    'frontend/src/views/knowledge/KnowledgeDocuments.vue',
    'frontend/src/views/knowledge/KnowledgeSpaces.vue',
    'frontend/tests/e2e/knowledge-phase1.mjs',
)


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def copy_tree(source, destination):
    shutil.copytree(source, destination, copy_function=shutil.copy2,
        ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'), symlinks=True)


def secure_env(path):
    if path.exists():
        shutil.chown(path, user='root', group='opspilot')
        path.chmod(0o640)


def ensure_runtime_link(path, target):
    if path.is_symlink():
        if path.resolve() == target.resolve():
            return
        path.unlink()
    elif path.exists():
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    path.symlink_to(target, target_is_directory=True)


def main():
    pointer = json.loads((ROOT / 'output/releases/latest-ui-release.json').read_text())
    if pointer.get('release_id') != PREVIOUS_ID:
        raise RuntimeError('The active release pointer changed; re-audit before preparing this candidate')
    if sha256(LIVE_FRONTEND / 'index.html') != pointer['released_index_sha256']:
        raise RuntimeError('The live frontend entry differs from the current release receipt')
    if not PREVIOUS_CANDIDATE.is_dir() or not PREVIOUS_BACKEND.is_dir():
        raise RuntimeError('The frozen production candidate is incomplete')

    candidate = RELEASE_ROOT / 'candidate'
    rollback_backend = BACKUP_ROOT / 'runtime-before/backend'
    if RELEASE_ROOT.exists() or BACKUP_ROOT.exists():
        if not (RELEASE_ROOT.is_dir() and BACKUP_ROOT.is_dir() and candidate.is_dir()
                and rollback_backend.is_dir() and not (RELEASE_ROOT / 'prepare.json').exists()):
            raise RuntimeError(f'Existing release preparation is incomplete or already finalized: {RELEASE_ID}')
    else:
        RELEASE_ROOT.mkdir(mode=0o755)
        BACKUP_ROOT.mkdir(mode=0o700)
        BACKUP_ROOT.chmod(0o700)
        copy_tree(PREVIOUS_CANDIDATE, candidate)
        copy_tree(PREVIOUS_ROOT / 'python-deps', RELEASE_ROOT / 'python-deps')
        rollback_backend.parent.mkdir(parents=True, mode=0o700)
        copy_tree(PREVIOUS_BACKEND, rollback_backend)
    ensure_runtime_link(candidate / 'backend/.venv', ROOT / 'backend/.venv')
    ensure_runtime_link(candidate / 'backend/data', ROOT / 'backend/data')
    ensure_runtime_link(candidate / 'frontend/node_modules', ROOT / 'frontend/node_modules')
    ensure_runtime_link(rollback_backend / '.venv', ROOT / 'backend/.venv')
    ensure_runtime_link(rollback_backend / 'data', ROOT / 'backend/data')
    secure_env(candidate / 'backend/.env')
    secure_env(rollback_backend / '.env')

    copied = []
    for relative in OVERLAY:
        source = ROOT / relative
        destination = candidate / relative
        if not source.is_file():
            raise RuntimeError(f'Missing scoped candidate source: {relative}')
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        copied.append({'path': relative, 'sha256': sha256(destination)})

    frontend_backup = BACKUP_ROOT / 'frontend-before'
    frontend_backup.mkdir(parents=True, exist_ok=True, mode=0o700)
    before_index = frontend_backup / 'index.html'
    if before_index.exists() and sha256(before_index) != pointer['released_index_sha256']:
        raise RuntimeError('A different frontend rollback entry already exists in the backup directory')
    if not before_index.exists():
        shutil.copy2(LIVE_FRONTEND / 'index.html', before_index)
    before_index.chmod(0o600)
    record = {
        'release_id': RELEASE_ID,
        'previous_release_id': PREVIOUS_ID,
        'prepared_at': datetime.now(timezone.utc).isoformat(),
        'candidate_directory': str(candidate),
        'rollback_backend_directory': str(rollback_backend),
        'live_directory': str(LIVE_FRONTEND),
        'backup_directory': str(BACKUP_ROOT),
        'previous_index_sha256': pointer['released_index_sha256'],
        'deployment_complete': False,
        'scoped_overlay': copied,
    }
    (RELEASE_ROOT / 'prepare.json').write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'candidate': str(candidate), 'overlay_files': len(copied), 'previous_release': PREVIOUS_ID}))


if __name__ == '__main__':
    main()
