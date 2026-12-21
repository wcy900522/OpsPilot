"""Read-only preflight and private, verified pg_dump for the authorized release."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import subprocess

from sqlalchemy import inspect, text
from app.core.config import settings
from app.database.session import engine

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
BACKUP = ROOT.parent / 'backups/ssl-certificates-20261112'

if __name__ == '__main__':
    dump = BACKUP / 'database-before.dump'
    assert not dump.exists(), 'Do not overwrite the database backup'
    assert settings.postgres_host in {'127.0.0.1', 'localhost'} and settings.postgres_port == 5432
    with engine.connect() as connection:
        connection.execute(text('SET TRANSACTION READ ONLY'))
        revision = connection.scalar(text('SELECT version_num FROM alembic_version'))
        assert revision == '0009_resource_type_catalog', revision
        tables = inspect(connection).get_table_names()
        assert 'ssl_certificates' not in tables
        counts = {name: connection.scalar(text(f'SELECT count(*) FROM "{name}"')) for name in (
            'cloud_accounts', 'cloud_resources', 'users', 'monitor_alert', 'monitor_notification',
        )}
        running = connection.scalar(text("SELECT count(*) FROM sync_tasks WHERE status = 'running'"))
        assert not running, 'Wait for cloud synchronization to finish'
        connection.rollback()
    descriptor = os.open(dump, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        subprocess.run([
            'docker', 'exec', 'cloudcmdb-pg', 'pg_dump', '--format=custom', '--no-owner', '--no-privileges',
            '--username', settings.postgres_user, '--dbname', settings.postgres_db,
        ], stdout=stream, stderr=subprocess.PIPE, check=True, timeout=60)
    with dump.open('rb') as stream:
        result = subprocess.run(['docker', 'exec', '-i', 'cloudcmdb-pg', 'pg_restore', '--list'], stdin=stream,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30)
    assert dump.stat().st_size > 1000 and b'TOC Entries' in result.stdout
    report = {'revision': revision, 'database_backup': str(dump), 'bytes': dump.stat().st_size,
              'sha256': hashlib.sha256(dump.read_bytes()).hexdigest(), 'archive_verified': True,
              'table_counts_before': counts, 'running_sync_tasks': running,
              'backed_up_at': datetime.now(timezone.utc).isoformat()}
    (HERE / 'database-backup.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
