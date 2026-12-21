"""Exercise one local backup and real isolated PostgreSQL restore on test DB."""
import json
from pathlib import Path
import shutil

from app.core.config import settings
from scripts import knowledge_backup


def main():
    if (settings.postgres_host, settings.postgres_port, settings.postgres_db) != (
        '127.0.0.1', 55439, 'knowledge_phase1_test'
    ):
        raise RuntimeError('Backup acceptance is restricted to the dedicated PostgreSQL test database')
    backup_root = Path(settings.knowledge_backup_dir).resolve()
    if not backup_root.is_relative_to(Path('/tmp')):
        raise RuntimeError('Backup acceptance must use a temporary local directory')
    state = knowledge_backup.create_backup()
    restore = knowledge_backup.verify_backup(state['backup_id'])
    if state['status'] != 'success' or restore['status'] != 'success' or not restore.get('temporary_database_dropped'):
        raise RuntimeError('Automated backup or isolated restore acceptance failed')
    report = {
        'backup_status': state['status'],
        'backup_id': state['backup_id'],
        'database_sha256': state['database_sha256'],
        'attachments_sha256': state['attachments_sha256'],
        'attachment_count': state['attachment_count'],
        'retention_days': state['retention_days'],
        'restore_check': restore,
        'test_database': settings.postgres_db,
        'production_accessed': False,
    }
    destination = Path('../output/knowledge-center/backup-auto-acceptance.json')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    destination.chmod(0o600)
    shutil.rmtree(backup_root)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
