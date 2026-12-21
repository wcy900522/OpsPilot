"""Read-only recovery check; does not publish, restart services or run sync."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import urllib.request

from sqlalchemy import select, text
from app.database.session import SessionLocal
from app.models.sync_task import SyncTask
from app.schemas.sync_task import SyncTaskOut
from app.services.account_service import list_accounts
import app.models

ROOT = Path('/work/my_cmdb/cloudcmdb')
result = {'checked_at': datetime.now(timezone.utc).isoformat()}
for name, path in [('ready', '/api/health/ready'), ('frontend', '/')]:
    with urllib.request.urlopen('http://127.0.0.1' + path, timeout=10) as response:
        body = response.read()
        result[name] = {'http_status': response.status}
        if name == 'ready':
            result[name]['status'] = json.loads(body)['data']['status']
        else:
            result[name]['sha256'] = hashlib.sha256(body).hexdigest()
release = json.loads((ROOT / 'output/releases/latest-ui-release.json').read_text())
result['frontend']['release'] = release['release_id']
result['frontend']['matches_release'] = result['frontend']['sha256'] == release['released_index_sha256']
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    result['accounts'] = []
    for account in list_accounts(db):
        task = db.scalar(select(SyncTask).where(SyncTask.account_id == account.id)
            .order_by(SyncTask.id.desc()).limit(1))
        error = SyncTaskOut.model_validate(task).error_message if task else None
        codes = [code for code in ['AccountPrivilegeInsufficient', 'ServiceNotEnabled',
            '171', '429', 'AccessDenied', '403'] if error and code in error]
        result['accounts'].append({'cloud_type': account.cloud_type,
            'status': account.last_sync_status, 'observed': account.last_sync_resource_count,
            'retained_inventory': account.resource_count,
            'latest_task_id': task.id if task else None,
            'latest_task_time': str(task.start_time) if task else None,
            'error_codes': codes, 'has_error': bool(error)})
    result['active_sync_tasks'] = list(db.scalars(select(SyncTask.id)
        .where(SyncTask.status.in_(['queued', 'running']))))
    db.rollback()
assert result['ready']['status'] == 'healthy'
assert result['frontend']['matches_release']
day = datetime.now().strftime('%Y%m%d')
(Path(__file__).parent / f'recovery-check-{day}.json').write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(result, ensure_ascii=False))
