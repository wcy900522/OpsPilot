"""Local PostgreSQL and attachment backups with an isolated restore check."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.database.session import engine
from app.services.knowledge.storage import (
    ATTACHMENT_SNAPSHOT_LOCK_ID,
    ATTACHMENT_SNAPSHOT_LOCK_NAMESPACE,
    root as attachment_root,
)

STATUS_NAME = 'knowledge-backup-status.json'
BACKUP_PREFIX = 'knowledge-'


def _now():
    return datetime.now(timezone.utc).isoformat()


def _root():
    configured = Path(settings.knowledge_backup_dir).expanduser()
    if not configured.is_absolute():
        configured = Path.cwd() / configured
    for parent in (configured, *configured.parents):
        if parent.exists() and parent.is_symlink():
            raise RuntimeError('Knowledge backup path must not contain symlinks')
    path = configured.resolve()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)
    if path.stat().st_mode & 0o077:
        raise RuntimeError('Knowledge backup directory permissions must be 0700')
    return path


def _write_json(path: Path, value: dict):
    temporary = path.with_name(f'.{path.name}.{uuid4().hex}.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    path.chmod(0o600)


def _sha256(path: Path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _client_env():
    env = os.environ.copy()
    env['PGPASSWORD'] = settings.postgres_password
    env['PGCONNECT_TIMEOUT'] = '10'
    return env


def _connection_args(database=None):
    return [
        '--host', settings.postgres_host,
        '--port', str(settings.postgres_port),
        '--username', settings.postgres_user,
        '--dbname', database or settings.postgres_db,
    ]


def _maintenance_args(database):
    return [
        '--host', settings.postgres_host,
        '--port', str(settings.postgres_port),
        '--username', settings.postgres_user,
        '--maintenance-db', database,
    ]


def _run(args, *, timeout=3600):
    result = subprocess.run(args, env=_client_env(), text=True, capture_output=True, timeout=timeout)
    if result.returncode:
        detail = (result.stderr or result.stdout or 'command failed').strip()[-3000:]
        if settings.postgres_password:
            detail = detail.replace(settings.postgres_password, '[redacted]')
        raise RuntimeError(f'{Path(args[0]).name} failed ({result.returncode}): {detail}')
    return result.stdout


def _write_attachment_archive(destination: Path, attachment_rows):
    source_root = attachment_root()
    manifest_rows = []
    with tarfile.open(destination, mode='w:gz', compresslevel=6) as archive:
        for attachment_id, expected_size, expected_digest in attachment_rows:
            if not re.fullmatch(r'[a-f0-9]{32}', attachment_id):
                raise RuntimeError('Database returned an invalid attachment ID')
            source = source_root / attachment_id
            if source.is_symlink() or not source.is_file():
                raise RuntimeError(f'Attachment file is missing or unsafe: {attachment_id}')
            digest = hashlib.sha256()
            size = 0
            with source.open('rb') as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b''):
                    digest.update(chunk)
                    size += len(chunk)
            actual_digest = digest.hexdigest()
            if size != expected_size or actual_digest != expected_digest:
                raise RuntimeError(f'Attachment metadata does not match file bytes: {attachment_id}')
            archive.add(source, arcname=f'attachments/{attachment_id}', recursive=False)
            manifest_rows.append({'id': attachment_id, 'size': size, 'sha256': actual_digest})
    destination.chmod(0o600)
    return manifest_rows


def _prune(root: Path, keep_path: Path):
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.knowledge_backup_retention_days)
    removed = 0
    for path in root.iterdir():
        if path == keep_path or path.is_symlink() or not path.is_dir() or not path.name.startswith(BACKUP_PREFIX):
            continue
        try:
            created = datetime.fromisoformat(path.name.removeprefix(BACKUP_PREFIX).replace('_', ':'))
        except ValueError:
            created = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        if created < cutoff:
            shutil.rmtree(path)
            removed += 1
    return removed


def create_backup():
    root = _root()
    started_at = _now()
    backup_id = f"{BACKUP_PREFIX}{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
    temp_path = root / f'.{backup_id}.tmp'
    final_path = root / backup_id
    state = {'status': 'running', 'started_at': started_at, 'backup_id': backup_id}
    _write_json(root / STATUS_NAME, state)
    temp_path.mkdir(mode=0o700)
    try:
        database_path = temp_path / 'database.dump'
        attachments_path = temp_path / 'attachments.tar.gz'
        with engine.connect() as connection:
            with connection.begin():
                connection.exec_driver_sql('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                connection.execute(text('SELECT pg_advisory_xact_lock(:namespace, :lock_id)'), {
                    'namespace': ATTACHMENT_SNAPSHOT_LOCK_NAMESPACE,
                    'lock_id': ATTACHMENT_SNAPSHOT_LOCK_ID,
                })
                snapshot_id = connection.execute(text('SELECT pg_export_snapshot()')).scalar_one()
                attachment_rows = connection.execute(text(
                    'SELECT id, size, digest FROM knowledge_attachments ORDER BY id'
                )).all()
                attachment_manifest = _write_attachment_archive(attachments_path, attachment_rows)
                _run([
                    settings.knowledge_pg_dump_bin,
                    *_connection_args(),
                    '--format=custom', '--no-owner', '--no-acl',
                    f'--snapshot={snapshot_id}', f'--file={database_path}',
                ])
                database_path.chmod(0o600)

        manifest = {
            'format_version': 1,
            'backup_id': backup_id,
            'created_at': _now(),
            'database': settings.postgres_db,
            'snapshot_id': snapshot_id,
            'files': {
                'database.dump': {'sha256': _sha256(database_path), 'bytes': database_path.stat().st_size},
                'attachments.tar.gz': {'sha256': _sha256(attachments_path), 'bytes': attachments_path.stat().st_size},
            },
            'attachments': attachment_manifest,
        }
        _write_json(temp_path / 'manifest.json', manifest)
        os.replace(temp_path, final_path)
        final_path.chmod(0o700)
        removed = _prune(root, final_path)
        state = {
            'status': 'success', 'started_at': started_at, 'completed_at': _now(),
            'backup_id': backup_id, 'path': str(final_path),
            'database_sha256': manifest['files']['database.dump']['sha256'],
            'attachments_sha256': manifest['files']['attachments.tar.gz']['sha256'],
            'attachment_count': len(attachment_manifest),
            'retention_days': settings.knowledge_backup_retention_days,
            'expired_backups_removed': removed,
            'restore_check': {'status': 'not_run'},
        }
        _write_json(root / STATUS_NAME, state)
        print(json.dumps(state, ensure_ascii=False))
        return state
    except Exception as exc:
        shutil.rmtree(temp_path, ignore_errors=True)
        state.update({'status': 'failed', 'failed_at': _now(), 'error': str(exc)[:3000]})
        _write_json(root / STATUS_NAME, state)
        raise


def _resolve_backup(root: Path, backup_id: str):
    if backup_id == 'latest':
        directories = [p for p in root.iterdir() if p.is_dir() and not p.is_symlink() and p.name.startswith(BACKUP_PREFIX)]
        if not directories:
            raise RuntimeError('No completed knowledge backup is available')
        return max(directories, key=lambda p: p.name)
    if not re.fullmatch(r'knowledge-[A-Za-z0-9T_-]{16,64}', backup_id):
        raise RuntimeError('Invalid backup ID')
    path = root / backup_id
    if path.is_symlink() or not path.is_dir() or path.parent != root:
        raise RuntimeError('Backup does not exist under the configured local directory')
    return path


def _verify_attachment_archive(archive_path: Path, attachment_manifest, temp_dir: Path):
    expected = {f"attachments/{item['id']}": item for item in attachment_manifest}
    seen = set()
    with tarfile.open(archive_path, mode='r:gz') as archive:
        for member in archive:
            item = expected.get(member.name)
            if item is None or not member.isfile() or member.issym() or member.islnk():
                raise RuntimeError(f'Unexpected or unsafe attachment archive member: {member.name}')
            if member.name in seen:
                raise RuntimeError(f'Duplicate attachment archive member: {member.name}')
            seen.add(member.name)
            stream = archive.extractfile(member)
            if stream is None:
                raise RuntimeError(f'Unreadable attachment archive member: {member.name}')
            destination = temp_dir / item['id']
            digest = hashlib.sha256()
            size = 0
            with destination.open('xb') as output:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
                    size += len(chunk)
                    output.write(chunk)
            if size != item['size'] or digest.hexdigest() != item['sha256']:
                raise RuntimeError(f'Attachment restore checksum mismatch: {item["id"]}')
    if seen != set(expected):
        raise RuntimeError('Attachment archive is missing one or more manifest files')
    return len(seen)


def verify_backup(backup_id='latest'):
    root = _root()
    backup_path = _resolve_backup(root, backup_id)
    started_at = _now()
    status_path = root / STATUS_NAME
    state = json.loads(status_path.read_text(encoding='utf-8')) if status_path.exists() else {'status': 'unknown'}
    restore_state = {'status': 'running', 'backup_id': backup_path.name, 'started_at': started_at}
    state['restore_check'] = restore_state
    _write_json(status_path, state)
    restore_db = f"kc_restore_{uuid4().hex[:16]}"
    created = False
    verified = False
    try:
        manifest_path = backup_path / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if manifest.get('backup_id') != backup_path.name or manifest.get('format_version') != 1:
            raise RuntimeError('Backup manifest identity or version is invalid')
        database_path = backup_path / 'database.dump'
        attachments_path = backup_path / 'attachments.tar.gz'
        for path in (database_path, attachments_path):
            expected = manifest['files'][path.name]
            if path.is_symlink() or not path.is_file() or path.stat().st_size != expected['bytes'] or _sha256(path) != expected['sha256']:
                raise RuntimeError(f'Backup file integrity check failed: {path.name}')
        _run([settings.knowledge_pg_restore_bin, '--list', str(database_path)])
        with TemporaryDirectory(prefix='knowledge-restore-', dir=root) as temporary:
            restored_attachments = _verify_attachment_archive(
                attachments_path, manifest['attachments'], Path(temporary)
            )
            _run([
                'createdb', *_maintenance_args('template1'),
                '--template=template0', '--encoding=UTF8', restore_db,
            ])
            created = True
            _run([
                settings.knowledge_pg_restore_bin,
                '--exit-on-error', '--no-owner', '--no-acl',
                *_connection_args(database=restore_db), str(database_path),
            ], timeout=7200)
            restore_engine = create_engine(make_url(settings.database_url).set(database=restore_db))
            try:
                with restore_engine.connect() as connection:
                    rows = connection.execute(text(
                        'SELECT id, size, digest FROM knowledge_attachments ORDER BY id'
                    )).all()
                    revision = connection.execute(text('SELECT version_num FROM alembic_version LIMIT 1')).scalar_one()
            finally:
                restore_engine.dispose()
            restored_rows = [{'id': row.id, 'size': row.size, 'sha256': row.digest} for row in rows]
            if restored_rows != manifest['attachments']:
                raise RuntimeError('Restored database attachment metadata does not match the snapshot manifest')
        restore_state.update({
            'status': 'success', 'completed_at': _now(), 'temporary_database': restore_db,
            'temporary_database_dropped': False, 'schema_revision': revision,
            'attachment_count': restored_attachments,
        })
        state['restore_check'] = restore_state
        state['status'] = 'success'
        verified = True
    except Exception as exc:
        restore_state.update({'status': 'failed', 'failed_at': _now(), 'error': str(exc)[:3000]})
        state['restore_check'] = restore_state
        state['status'] = 'restore_check_failed'
        raise
    finally:
        if created:
            try:
                _run(['dropdb', *_maintenance_args('template1'), '--if-exists', restore_db])
                restore_state['temporary_database_dropped'] = True
            except Exception as exc:
                restore_state['temporary_database_dropped'] = False
                restore_state['cleanup_error'] = str(exc)[:1000]
                state['restore_check'] = restore_state
                state['status'] = 'restore_check_failed'
        if verified and not restore_state['temporary_database_dropped']:
            state['restore_check'] = restore_state
            state['status'] = 'restore_check_failed'
            _write_json(status_path, state)
            raise RuntimeError('Restore check passed but its isolated database could not be removed')
        if verified:
            state['restore_check'] = restore_state
            state['status'] = 'success'
            _write_json(status_path, state)
            print(json.dumps(restore_state, ensure_ascii=False))
        else:
            state['restore_check'] = restore_state
            state['status'] = 'restore_check_failed'
            _write_json(status_path, state)
    return restore_state


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('backup')
    verify = commands.add_parser('verify')
    verify.add_argument('backup_id', nargs='?', default='latest')
    args = parser.parse_args()
    if args.command == 'backup':
        create_backup()
    else:
        verify_backup(args.backup_id)


if __name__ == '__main__':
    main()
