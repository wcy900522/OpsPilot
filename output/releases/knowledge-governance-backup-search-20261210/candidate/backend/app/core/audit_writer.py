"""Durable local audit outbox; delivery to PostgreSQL is at least once.

Private files survive process restarts. A host-local file lock serializes batch
consumers across workers; producers do not need that lock. A crash between the
DB commit and file deletion may replay a record, but never acknowledges it early.
"""
from __future__ import annotations

import asyncio
import fcntl
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.operation_log import OperationLog
from app.models.user import User

logger = logging.getLogger("opspilot.audit")
_BATCH_SIZE = 50


class AuditWriter:
    def __init__(self, directory: str | Path | None = None):
        self.directory = Path(directory or settings.operation_audit_spool_dir)
        self._task: asyncio.Task | None = None
        self._wake: asyncio.Event | None = None
        self._closing = False

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._closing = False
            self._wake = asyncio.Event()
            self._task = asyncio.create_task(self._run(), name="audit-log-writer")

    async def submit(self, record: dict) -> None:
        # Await durable acceptance, not remote DB availability. Filesystem IO
        # runs off the event loop; there is no bounded RAM queue that drops rows.
        await asyncio.to_thread(self._append, record)
        if not self._closing:
            self.start()
            self._wake.set()

    def _prepare(self) -> None:
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.directory.chmod(0o700)

    def _sync_directory(self) -> None:
        descriptor = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _append(self, record: dict) -> None:
        self._prepare()
        payload = dict(record)
        payload.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        name = uuid4().hex
        temporary = self.directory / f".{name}.tmp"
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            temporary.replace(self.directory / f"{name}.json")
            self._sync_directory()
        finally:
            temporary.unlink(missing_ok=True)

    def _deliver_batch(self) -> int:
        self._prepare()
        descriptor = os.open(self.directory / ".consumer.lock", os.O_RDWR | os.O_CREAT, 0o600)
        with os.fdopen(descriptor, "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 0  # Another process owns delivery; files remain durable.
            paths, records = [], []
            with os.scandir(self.directory) as entries:
                for entry in entries:
                    if not entry.name.endswith(".json") or not entry.is_file(follow_symlinks=False):
                        continue
                    path = Path(entry.path)
                    try:
                        record = json.loads(path.read_text(encoding="utf-8"))
                        if not isinstance(record, dict):
                            raise ValueError("invalid audit record")
                        record["created_at"] = datetime.fromisoformat(record["created_at"])
                    except (ValueError, TypeError, KeyError, UnicodeError):
                        # Keep corrupt input for operator recovery without
                        # permanently blocking all other audit records.
                        path.rename(path.with_suffix(".invalid"))
                        logger.error("audit outbox record quarantined: %s", path.name)
                        continue
                    paths.append(path)
                    records.append(record)
                    if len(records) == _BATCH_SIZE:
                        break
            if records:
                self._persist(records)  # Leave files untouched on any failure.
                for path in paths:
                    path.unlink()
                self._sync_directory()
            return len(records)

    @staticmethod
    def _persist(batch: list[dict]) -> None:
        with SessionLocal() as db:
            ids = {record.get("user_id") for record in batch} - {None}
            existing = set(db.scalars(select(User.id).where(User.id.in_(ids)))) if ids else set()
            db.add_all(OperationLog(**{
                **record, "user_id": record.get("user_id") if record.get("user_id") in existing else None,
            }) for record in batch)
            db.commit()

    async def _run(self) -> None:
        delay = 1.0
        while True:
            self._wake.clear()
            try:
                count = await asyncio.to_thread(self._deliver_batch)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # Avoid driver exception strings containing SQL parameters.
                logger.error("audit delivery failed (%s); pending files retained", type(exc).__name__)
                if self._closing:
                    return
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)
                continue
            delay = 1.0
            if count:
                continue
            if self._closing:
                return
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=1)
            except asyncio.TimeoutError:
                pass

    async def close(self, timeout: float | None = None) -> None:
        self._closing = True
        if self._task is None:
            return
        self._wake.set()
        try:
            await asyncio.wait_for(
                asyncio.shield(self._task),
                timeout=timeout if timeout is not None else settings.operation_audit_shutdown_seconds,
            )
        except asyncio.TimeoutError:
            logger.error("audit shutdown timed out; pending files retained for replay")
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
