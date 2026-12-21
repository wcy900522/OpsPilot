"""Freeze reviewed sources and snapshot only the inventory fields sync may change."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import shutil
import urllib.request

from sqlalchemy import select, text
from app.database.session import SessionLocal
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudRegion
from app.models.sync_task import SyncTask
import app.models

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = ROOT / 'output/diagnostics/cloud-sync-20261106'
RELEASE = 'cloud-sync-20261106'
BACKUP = ROOT.parent / 'backups' / RELEASE
RUNTIME = [str(p.relative_to(HERE / 'before')) for p in (HERE / 'before/backend').rglob('*.py')]
RUNTIME += ['backend/app/utils/sync_messages.py']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == '__main__':
    assert not BACKUP.exists(), 'Backup already exists'
    assert '111 passed' in (HERE / 'final-tests.log').read_text()
    browser = json.loads((ROOT / 'output/playwright/cloud-sync-20261106/sync-check.json').read_text())
    assert len(browser['checks']) == 39 and all(c['pass'] for c in browser['checks'])
    assert not browser.get('errors') and not browser.get('failure')
    with urllib.request.urlopen('http://129.211.221.190/api/health/ready', timeout=10) as response:
        assert response.status == 200
        health = json.load(response)
        assert health['data']['status'] == 'healthy'
    snapshot = {}
    with SessionLocal() as db:
        db.execute(text('SET TRANSACTION READ ONLY'))
        active = db.scalars(select(SyncTask).where(SyncTask.status.in_(['queued', 'running']))).all()
        assert not active, f'Wait for active sync tasks: {[task.id for task in active]}'
        for name, model, fields in [
            ('resources', CloudResource, ['id', 'account_id', 'cloud_type', 'resource_type', 'instance_id',
                'region', 'status', 'inventory_state', 'missing_since', 'sync_time']),
            ('regions', CloudRegion, ['id', 'provider_type', 'region_id', 'region_name', 'enabled', 'is_deleted']),
        ]:
            snapshot[name] = [dict(row) for row in db.execute(select(*(getattr(model, field) for field in fields))).mappings()]
        snapshot['latest_tasks'] = [dict(row) for row in db.execute(text(
            'SELECT id,account_id,status,resource_count,success_count,failed_count FROM sync_tasks '
            'WHERE id IN (SELECT max(id) FROM sync_tasks GROUP BY account_id)')).mappings()]
        db.rollback()
    BACKUP.mkdir(mode=0o700)
    (BACKUP / 'inventory-before.json').write_text(json.dumps(snapshot, ensure_ascii=False, indent=2, default=str) + '\n')
    shutil.copytree(HERE / 'before/backend', BACKUP / 'backend-before')
    for name in RUNTIME:
        target = BACKUP / 'source-released' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    live = ROOT / 'frontend/dist'
    old_index = digest(live / 'index.html')
    previous = json.loads((ROOT / 'output/releases/latest-ui-release.json').read_text())
    assert old_index == previous['released_index_sha256'], 'Live UI entry changed'
    shutil.copytree(live, BACKUP / 'frontend-dist-before')
    data = {'release_id': RELEASE, 'prepared_at': datetime.now(timezone.utc).isoformat(),
        'backup_directory': str(BACKUP), 'backend_sha256': {name: digest(ROOT / name) for name in RUNTIME},
        'before_index_sha256': old_index, 'previous_ui_release': previous['release_id'],
        'tests_passed': 111, 'browser_checks_passed': 39, 'ready_before': True,
        'active_sync_tasks_before': [], 'database_schema_changed': False,
        'resources_before': len(snapshot['resources'])}
    (HERE / 'prepared-release.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: value for key, value in data.items() if key != 'backend_sha256'}, ensure_ascii=False))
