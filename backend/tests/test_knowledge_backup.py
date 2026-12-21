import hashlib
import tarfile

import pytest

from app.core.config import settings
from scripts import knowledge_backup


def test_attachment_archive_is_private_and_manifest_matches_bytes(tmp_path, monkeypatch):
    attachment_root = tmp_path / 'attachments'
    attachment_root.mkdir(mode=0o700)
    payload = b'isolated backup fixture\n'
    attachment_id = 'a' * 32
    (attachment_root / attachment_id).write_bytes(payload)
    (attachment_root / attachment_id).chmod(0o600)
    monkeypatch.setattr(settings, 'knowledge_storage_dir', str(attachment_root))
    archive_path = tmp_path / 'attachments.tar.gz'

    manifest = knowledge_backup._write_attachment_archive(archive_path, [
        (attachment_id, len(payload), hashlib.sha256(payload).hexdigest()),
    ])

    assert archive_path.stat().st_mode & 0o777 == 0o600
    assert manifest == [{'id': attachment_id, 'size': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}]
    with tarfile.open(archive_path, 'r:gz') as archive:
        assert archive.getnames() == [f'attachments/{attachment_id}']


def test_attachment_archive_fails_closed_on_metadata_mismatch(tmp_path, monkeypatch):
    attachment_root = tmp_path / 'attachments'
    attachment_root.mkdir(mode=0o700)
    (attachment_root / ('b' * 32)).write_bytes(b'content')
    monkeypatch.setattr(settings, 'knowledge_storage_dir', str(attachment_root))

    with pytest.raises(RuntimeError, match='metadata does not match'):
        knowledge_backup._write_attachment_archive(tmp_path / 'bad.tar.gz', [
            ('b' * 32, 8, hashlib.sha256(b'content').hexdigest()),
        ])


def test_backup_lookup_rejects_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'knowledge_backup_dir', str(tmp_path))
    with pytest.raises(RuntimeError, match='Invalid backup ID'):
        knowledge_backup._resolve_backup(tmp_path, '../outside')
