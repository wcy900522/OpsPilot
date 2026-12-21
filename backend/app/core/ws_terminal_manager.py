"""WebSocket management for terminal sessions."""
from __future__ import annotations

import logging
import uuid
import asyncio
from datetime import datetime
from typing import Dict, Optional

from fastapi import WebSocket
from app.database.session import SessionLocal
from app.models.operations import OpsLoginLog, OpsSession, OpsSessionRecord
from app.services.ssh_connection import SSHConnectionManager
from app.core.ws_auth import run_sync_off_loop

logger = logging.getLogger(__name__)


def elapsed_seconds(start: datetime | None, end: datetime) -> int:
    """Return a non-negative duration for mixed naive/aware datetimes."""
    if not start:
        return 0
    if start.tzinfo and not end.tzinfo:
        end = end.replace(tzinfo=start.tzinfo)
    elif end.tzinfo and not start.tzinfo:
        start = start.replace(tzinfo=end.tzinfo)
    return max(0, int((end - start).total_seconds()))


class TerminalSession:
    """Manages a single terminal session (SSH + WebSocket)."""

    def __init__(
        self,
        session_id: str,
        user_id: int,
        resource_id: int,
        credential_id: int,
        ssh_manager: SSHConnectionManager,
    ):
        """Initialize terminal session.

        Args:
            session_id: Unique session identifier
            user_id: User ID
            resource_id: Cloud resource ID
            credential_id: SSH credential ID
            ssh_manager: SSH connection manager
        """
        self.session_id = session_id
        self.user_id = user_id
        self.resource_id = resource_id
        self.credential_id = credential_id
        self.ssh_manager = ssh_manager
        # A terminal outlives the HTTP request that created it, so it must NOT
        # borrow the request-scoped session (which get_db closes on return).
        self.ws: Optional[WebSocket] = None
        self.channel = None
        self.created_at = datetime.utcnow()
        self.client_ip: str | None = None
        self.is_active = False
        self._send_lock = asyncio.Lock()
        self._session_db_id: int | None = None
        self._record_buffer: list[str] = []
        self._record_buffer_size = 0
        self._last_record_flush = self.created_at

    async def connect(self, websocket: WebSocket, *, accepted: bool = False) -> bool:
        """Accept WebSocket connection and open SSH shell.

        Args:
            websocket: FastAPI WebSocket

        Returns:
            True if connection successful
        """
        try:
            if not accepted:
                await websocket.accept()
            self.ws = websocket
            self.client_ip = websocket.client.host if websocket.client else None

            # Connect SSH
            if not await run_sync_off_loop(self.ssh_manager.connect):
                await run_sync_off_loop(self._save_session_to_db, status="failed")
                await run_sync_off_loop(self._save_login_log, status="failed", failure_reason="SSH connection failed")
                await self.send_message("error", "SSH connection failed")
                return False

            # Open interactive shell
            self.channel = await run_sync_off_loop(self.ssh_manager.open_shell)
            if not self.channel:
                await run_sync_off_loop(self._save_session_to_db, status="failed")
                await run_sync_off_loop(self._save_login_log, status="failed", failure_reason="Failed to open shell")
                await self.send_message("error", "Failed to open shell")
                return False

            self.is_active = True

            # Save session to DB
            await run_sync_off_loop(self._save_session_to_db, status="online")
            await run_sync_off_loop(self._save_login_log, status="success")

            logger.info(f"Terminal session {self.session_id} connected")
            return True

        except Exception as e:
            logger.error(f"WebSocket connection error: {e}")
            return False

    async def disconnect(self) -> None:
        """Close WebSocket and SSH connection."""
        # Release the remote shell before any audit database operation. An
        # unavailable database must never leave the privileged channel alive.
        self.is_active = False
        try:
            if self.channel:
                await run_sync_off_loop(self.channel.close)
        finally:
            self.channel = None
            try:
                await run_sync_off_loop(self.ssh_manager.disconnect)
            finally:
                try:
                    if self.ws:
                        await self.ws.close(code=1000, reason="Session closed")
                except Exception:
                    logger.debug("WebSocket already closed: %s", self.session_id)
                finally:
                    self.ws = None
                    await run_sync_off_loop(self._close_audit_record)

        logger.info("Terminal session %s disconnected", self.session_id)

    async def send_message(self, msg_type: str, data: str) -> None:
        """Send message to WebSocket client.

        Args:
            msg_type: Message type (output, error, session_closed)
            data: Message data
        """
        if not self.ws:
            return

        try:
            message = {
                "type": msg_type,
                "data": data,
                "timestamp": datetime.utcnow().isoformat(),
            }
            async with self._send_lock:
                if self.ws:
                    await self.ws.send_json(message)
        except Exception as e:
            logger.error(f"Error sending message: {e}")

    async def handle_input(self, command: str) -> None:
        """Send input to SSH shell.

        Args:
            command: Command/input to send
        """
        if not self.channel:
            await self.send_message("error", "Channel not connected")
            return

        await run_sync_off_loop(self.ssh_manager.send_command, self.channel, command)

    async def handle_resize(self, cols: int, rows: int) -> None:
        """Resize terminal.

        Args:
            cols: Terminal width
            rows: Terminal height
        """
        if self.channel:
            await run_sync_off_loop(self.ssh_manager.resize_terminal, self.channel, cols, rows)

    async def poll_output(self) -> None:
        """Poll SSH channel for output and send to WebSocket."""
        if not self.channel or not self.ws:
            return

        output = await run_sync_off_loop(self.ssh_manager.receive_output, self.channel, timeout=0.1)
        if output:
            await self.record_output(output)
            await self.send_message("output", output)

    async def log_command(self, command: str) -> None:
        """Log command execution for audit trail."""
        await run_sync_off_loop(self._log_command, command)

    def _log_command(self, command: str) -> None:
        from app.services.command_audit_service import CommandAuditService

        try:
            with SessionLocal() as db:
                session_record = db.query(OpsSession).filter_by(
                    session_id=self.session_id
                ).first()
                service = CommandAuditService(db)
                service.log_command(
                    session_id=session_record.id if session_record else None,
                    user_id=self.user_id,
                    resource_id=self.resource_id,
                    command=command,
                    result="",  # 待执行后更新
                    exit_code=None,
                    client_ip=self.client_ip,
                )

            logger.info("Command audit recorded for session %s", self.session_id)

        except Exception:
            logger.error("Command audit recording failed for session %s", self.session_id)

    def _save_session_to_db(self, status: str = "active") -> int | None:
        """Save/update session in database."""
        try:
            with SessionLocal() as db:
                session_record = db.query(OpsSession).filter_by(
                    session_id=self.session_id
                ).first()
                if session_record:
                    session_record.status = status
                    session_record.user_id = self.user_id
                    session_record.resource_id = self.resource_id
                    session_record.credential_id = self.credential_id
                    session_record.started_at = session_record.started_at or self.created_at
                else:
                    session_record = OpsSession(
                        session_id=self.session_id,
                        user_id=self.user_id,
                        resource_id=self.resource_id,
                        credential_id=self.credential_id,
                        status=status,
                        client_ip=self.client_ip,
                        started_at=self.created_at,
                    )
                    db.add(session_record)
                db.commit()
                self._session_db_id = session_record.id
                return session_record.id
        except Exception as e:
            logger.error(f"Error saving session to DB: {e}")
            return None

    async def record_output(self, output: str) -> None:
        """Buffer terminal output for replay recording."""
        if not output:
            return
        self._record_buffer.append(output)
        self._record_buffer_size += len(output)
        now = datetime.utcnow()
        should_flush = (
            self._record_buffer_size >= 4096
            or (now - self._last_record_flush).total_seconds() >= 1
        )
        if should_flush:
            await run_sync_off_loop(self.flush_record_buffer, event_time=now)

    def flush_record_buffer(self, event_time: datetime | None = None) -> None:
        """Persist buffered terminal output as one replay event."""
        if not self._record_buffer:
            return
        try:
            with SessionLocal() as db:
                session_record = db.get(OpsSession, self._session_db_id) if self._session_db_id else None
                if not session_record:
                    session_record = db.query(OpsSession).filter_by(session_id=self.session_id).first()
                if not session_record:
                    return
                content = "".join(self._record_buffer)
                db.add(OpsSessionRecord(
                    session_id=session_record.id,
                    record_type="output",
                    content=content,
                    event_time=event_time or datetime.utcnow(),
                ))
                db.commit()
                self._session_db_id = session_record.id
                self._record_buffer.clear()
                self._record_buffer_size = 0
                self._last_record_flush = event_time or datetime.utcnow()
        except Exception as e:
            logger.error(f"Error recording terminal output: {e}")

    def _save_login_log(self, status: str, failure_reason: str | None = None) -> None:
        """Persist one remote login audit record for the terminal session."""
        try:
            with SessionLocal() as db:
                session_record = db.query(OpsSession).filter_by(session_id=self.session_id).first()
                if not session_record:
                    return
                existing_log = db.query(OpsLoginLog).filter_by(session_id=session_record.id).first()
                if existing_log:
                    existing_log.status = status
                    existing_log.failure_reason = failure_reason
                    existing_log.client_ip = self.client_ip
                    existing_log.login_at = existing_log.login_at or datetime.utcnow()
                else:
                    db.add(OpsLoginLog(
                        session_id=session_record.id,
                        user_id=self.user_id,
                        resource_id=self.resource_id,
                        credential_id=self.credential_id,
                        login_at=datetime.utcnow(),
                        client_ip=self.client_ip,
                        status=status,
                        failure_reason=failure_reason,
                    ))
                db.commit()
        except Exception as e:
            logger.error(f"Error logging terminal login: {e}")

    def _close_audit_record(self) -> None:
        try:
            self.flush_record_buffer()
            with SessionLocal() as db:
                session_record = db.query(OpsSession).filter_by(session_id=self.session_id).first()
                if session_record:
                    session_record.status = "closed"
                    session_record.ended_at = datetime.utcnow()
                    session_record.duration_seconds = elapsed_seconds(
                        session_record.started_at, session_record.ended_at,
                    )
                    self._close_login_log(db, session_record)
                    db.commit()
        except Exception:
            logger.exception("Failed to close terminal audit record: %s", self.session_id)

    def _close_login_log(self, db, session_record: OpsSession) -> None:
        """Update logout time and duration for the login audit record."""
        login_log = db.query(OpsLoginLog).filter_by(
            session_id=session_record.id
        ).order_by(OpsLoginLog.login_at.desc()).first()
        if not login_log or login_log.logout_at:
            return

        logout_at = datetime.utcnow()
        login_log.logout_at = logout_at
        login_log.duration_seconds = elapsed_seconds(login_log.login_at, logout_at)


class WebSocketManager:
    """Manages all active terminal sessions."""

    def __init__(self):
        """Initialize WebSocket manager."""
        self.sessions: Dict[str, TerminalSession] = {}

    def create_session(
        self,
        user_id: int,
        resource_id: int,
        credential_id: int,
        ssh_manager: SSHConnectionManager,
    ) -> str:
        """Create new terminal session.

        Args:
            user_id: User ID
            resource_id: Cloud resource ID
            credential_id: SSH credential ID
            ssh_manager: SSH connection manager

        Returns:
            Session ID
        """
        session_id = str(uuid.uuid4())
        session = TerminalSession(
            session_id=session_id,
            user_id=user_id,
            resource_id=resource_id,
            credential_id=credential_id,
            ssh_manager=ssh_manager,
        )
        self.sessions[session_id] = session
        logger.info(f"Created session {session_id}")
        return session_id

    def get_session(self, session_id: str) -> Optional[TerminalSession]:
        """Get terminal session.

        Args:
            session_id: Session ID

        Returns:
            TerminalSession or None if not found
        """
        return self.sessions.get(session_id)

    def remove_session(self, session_id: str) -> None:
        """Remove terminal session.

        Args:
            session_id: Session ID
        """
        if session_id in self.sessions:
            del self.sessions[session_id]
            logger.info(f"Removed session {session_id}")

    def get_active_sessions(self) -> list[TerminalSession]:
        """Get all active sessions.

        Returns:
            List of active TerminalSession objects
        """
        return [s for s in self.sessions.values() if s.is_active]

    def get_user_sessions(self, user_id: int) -> list[TerminalSession]:
        """Get all sessions for a user.

        Args:
            user_id: User ID

        Returns:
            List of user's TerminalSession objects
        """
        return [s for s in self.sessions.values() if s.user_id == user_id]

    def get_resource_sessions(self, resource_id: int) -> list[TerminalSession]:
        """Get all sessions for a resource.

        Args:
            resource_id: Resource ID

        Returns:
            List of resource's TerminalSession objects
        """
        return [s for s in self.sessions.values() if s.resource_id == resource_id]

    def count_active_sessions(self) -> int:
        """Get count of active sessions.

        Returns:
            Number of active sessions
        """
        return len(self.get_active_sessions())

    async def cleanup_idle_sessions(self, timeout: int = 600) -> int:
        """Close idle sessions.

        Args:
            timeout: Idle timeout in seconds

        Returns:
            Number of sessions closed
        """
        closed_count = 0
        session_ids_to_remove = []

        for session_id, session in self.sessions.items():
            if session.ssh_manager.is_idle(timeout):
                await session.disconnect()
                session_ids_to_remove.append(session_id)
                closed_count += 1
                logger.info(f"Closed idle session {session_id}")

        for session_id in session_ids_to_remove:
            self.remove_session(session_id)

        return closed_count
