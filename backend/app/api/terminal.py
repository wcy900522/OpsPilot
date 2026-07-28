"""SSH terminal API endpoints."""
from __future__ import annotations

import logging
import json
import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.database.session import get_db
from app.models.operations import OpsHostCredential, OpsLoginLog, OpsSession
from app.models.user import User
from app.schemas.common import ApiResponse, Page, ok
from app.schemas.operations import (
    ResourceSessionListItem,
    HostCredentialResponse,
)
from app.services.credential_encryption import CredentialEncryptionService
from app.services.ssh_connection import SSHConnectionManager
from app.core.ws_terminal_manager import WebSocketManager, TerminalSession
from app.core.exceptions import AppException
from app.core.ws_auth import authenticate_websocket_message

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])

# Global WebSocket manager
ws_manager = WebSocketManager()


class TerminalConnectRequest:
    """Terminal connection request."""

    def __init__(self, resource_id: int, credential_id: int):
        self.resource_id = resource_id
        self.credential_id = credential_id


def normalize_session_identifier(session_identifier: str) -> str | None:
    """Normalize public session identifiers from path params."""
    value = (session_identifier or "").strip()
    if not value or value.lower() in {"undefined", "null", "none"}:
        return None
    return value


def get_terminal_session_record(db: Session, session_identifier: str) -> OpsSession | None:
    """Find a terminal session by public session_id, with legacy numeric id fallback."""
    session_identifier = normalize_session_identifier(session_identifier)
    if not session_identifier:
        return None
    session = db.query(OpsSession).filter_by(session_id=session_identifier).first()
    if session or not session_identifier.isdigit():
        return session
    return db.query(OpsSession).filter_by(id=int(session_identifier)).first()


def elapsed_seconds(start, end) -> int:
    """Return a non-negative duration for mixed naive/aware datetimes."""
    if not start:
        return 0
    if start.tzinfo and not end.tzinfo:
        end = end.replace(tzinfo=start.tzinfo)
    elif end.tzinfo and not start.tzinfo:
        start = start.replace(tzinfo=end.tzinfo)
    return max(0, int((end - start).total_seconds()))


def mark_terminal_session_closed(db: Session, session: OpsSession) -> None:
    """Mark a terminal session and its login audit record as closed."""
    from datetime import datetime

    ended_at = datetime.utcnow()
    session.status = "closed"
    session.ended_at = ended_at
    session.duration_seconds = elapsed_seconds(session.started_at, ended_at)

    login_log = db.query(OpsLoginLog).filter_by(
        session_id=session.id
    ).order_by(OpsLoginLog.login_at.desc()).first()
    if login_log and not login_log.logout_at:
        login_log.logout_at = ended_at
        login_log.duration_seconds = elapsed_seconds(login_log.login_at, ended_at)


def split_host_candidates(value: str | None) -> list[str]:
    """Split provider IP fields while preserving priority order."""
    if not value:
        return []
    normalized = (
        value.replace("，", ",")
        .replace(";", ",")
        .replace("；", ",")
        .replace("\n", ",")
        .replace("\t", ",")
        .replace(" ", ",")
    )
    result: list[str] = []
    for item in normalized.split(","):
        host = item.strip()
        if host and host not in result:
            result.append(host)
    return result


def get_ssh_host_candidates(resource) -> list[str]:
    """Prefer private addresses, then public addresses as fallback."""
    candidates = split_host_candidates(resource.private_ip)
    for host in split_host_candidates(resource.public_ip):
        if host not in candidates:
            candidates.append(host)
    return candidates


@router.post(
    "/terminal/connect",
    response_model=ApiResponse[dict],
    summary="创建SSH连接",
)
def create_terminal_connection(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    cols: int = Query(120, description="终端宽度"),
    rows: int = Query(40, description="终端高度"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "terminal_connect")),
):
    """Create SSH terminal session.

    Returns session_id for WebSocket connection.
    """
    # Validate credential exists and belongs to resource
    credential = db.query(OpsHostCredential).filter_by(
        id=credential_id, resource_id=resource_id
    ).first()
    if not credential:
        raise AppException("Credential not found", status_code=404)

    # Validate resource exists
    from app.models.cloud_resource import CloudResource
    resource = db.query(CloudResource).filter_by(id=resource_id).first()
    if not resource:
        raise AppException("Resource not found", status_code=404)

    # Object-level authorization: a coarse ops:terminal_connect permission is
    # not enough — the user must hold a per-resource "terminal" grant (or be an
    # admin) for THIS server, otherwise any operator could SSH anywhere.
    from app.services.rbac_service import RBACService
    RBACService.require_resource_access(db, user, resource_id, "terminal")

    # Determine connection hosts: private IPs first, public IPs as fallback.
    host_candidates = get_ssh_host_candidates(resource)
    if not host_candidates:
        raise AppException("Resource has no IP address", status_code=400)
    host = host_candidates[0]

    try:
        # Decrypt credential
        encryption_service = CredentialEncryptionService()
        ssh_port = credential.ssh_port or 22

        if credential.auth_type == "password":
            password = encryption_service.decrypt(credential.password_encrypted)
            ssh_manager = SSHConnectionManager(
                host=host,
                host_candidates=host_candidates,
                port=ssh_port,
                username=credential.username,
                password=password,
            )
        else:
            private_key = encryption_service.decrypt(credential.private_key_encrypted)
            ssh_manager = SSHConnectionManager(
                host=host,
                host_candidates=host_candidates,
                port=ssh_port,
                username=credential.username,
                private_key=private_key,
            )

        # Create session
        session_id = ws_manager.create_session(
            user_id=user.id,
            resource_id=resource_id,
            credential_id=credential_id,
            ssh_manager=ssh_manager,
        )

        return ok({
            "session_id": session_id,
            "ws_url": f"/api/ops/terminal/ws/{session_id}",
        })

    except AppException:
        raise
    except Exception as e:
        logger.error(f"Error creating terminal connection: {e}")
        raise AppException(f"Failed to create connection: {str(e)}", status_code=500)


@router.websocket("/terminal/ws/{session_id}")
async def websocket_terminal(
    session_id: str,
    websocket: WebSocket,
):
    """WebSocket endpoint for terminal interaction."""
    await websocket.accept()
    user = await authenticate_websocket_message(websocket)
    if user is None:
        await websocket.close(code=1008, reason="Unauthorized")
        return

    session = ws_manager.get_session(session_id)
    if not session:
        await websocket.close(code=1008, reason="会话不存在或已断开，请重新建立连接")
        return
    if session.user_id != user.id and user.role != "admin":
        await websocket.close(code=1008, reason="Forbidden")
        return

    # Connect WebSocket and SSH
    if not await session.connect(websocket, accepted=True):
        await session.disconnect()
        ws_manager.remove_session(session_id)
        return

    async def output_pump() -> None:
        while True:
            await session.poll_output()
            await asyncio.sleep(0.03)

    output_task = asyncio.create_task(output_pump())

    try:
        # 用于检测完整命令的缓冲区
        command_buffer = ""

        while True:
            # Receive from WebSocket
            data = await websocket.receive_text()
            if data.startswith("{"):
                try:
                    message = json.loads(data)
                except json.JSONDecodeError:
                    await session.send_message("error", "Invalid terminal message")
                    continue
                if not isinstance(message, dict):
                    await session.send_message("error", "Invalid terminal message")
                    continue
            else:
                message = {"type": "input", "data": data}

            # Handle different message types
            msg_type = message.get("type", "input")
            if msg_type == "input":
                user_input = message.get("data", "")

                # xterm 回车通常是 \r；同时兼容 \n，并跳过方向键等 ESC 控制序列。
                commands_to_log = []
                index = 0
                while index < len(user_input):
                    char = user_input[index]
                    if char == "\x1b":
                        index += 1
                        if index < len(user_input) and user_input[index] == "[":
                            index += 1
                            while index < len(user_input) and not ("@" <= user_input[index] <= "~"):
                                index += 1
                            if index < len(user_input):
                                index += 1
                        continue
                    if char in ("\r", "\n"):
                        if command_buffer.strip():
                            commands_to_log.append(command_buffer.strip())
                        command_buffer = ""
                    elif char in ("\x7f", "\b"):
                        command_buffer = command_buffer[:-1]
                    elif char >= " ":
                        command_buffer += char
                    index += 1

                # 发送输入到 SSH；xterm 已经包含回车等控制字符。
                await session.handle_input(user_input)

                for cmd in commands_to_log:
                    await session.log_command(cmd)

            elif msg_type == "resize":
                await session.handle_resize(
                    max(20, min(int(message.get("cols", 120)), 300)),
                    max(10, min(int(message.get("rows", 40)), 100)),
                )
            elif msg_type == "heartbeat":
                await session.send_message("pong", "")

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {session_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await session.send_message("error", str(e))
    finally:
        output_task.cancel()
        try:
            await output_task
        except asyncio.CancelledError:
            pass
        await session.disconnect()
        ws_manager.remove_session(session_id)


@router.get(
    "/terminal/sessions",
    response_model=ApiResponse[Page[ResourceSessionListItem]],
    summary="在线会话列表",
)
def list_terminal_sessions(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "session_manage")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user_id: Optional[int] = Query(None),
    resource_id: Optional[int] = Query(None),
    status: str = Query("online", description="会话状态"),
):
    """List terminal sessions."""
    from sqlalchemy import select, func

    query = select(OpsSession).where(OpsSession.status == status)

    if user_id:
        query = query.where(OpsSession.user_id == user_id)
    if resource_id:
        query = query.where(OpsSession.resource_id == resource_id)

    # Count total
    count_query = select(func.count()).select_from(OpsSession).where(OpsSession.status == status)
    if user_id:
        count_query = count_query.where(OpsSession.user_id == user_id)
    if resource_id:
        count_query = count_query.where(OpsSession.resource_id == resource_id)
    total = db.execute(count_query).scalar()

    # Apply pagination
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(OpsSession.started_at.desc())

    sessions = db.execute(query).scalars().all()

    return ok(Page.create(
        items=[ResourceSessionListItem.from_orm(s) for s in sessions],
        total=total,
        page=page,
        page_size=page_size,
    ))


@router.get(
    "/terminal/sessions/{session_id}",
    response_model=ApiResponse[ResourceSessionListItem],
    summary="会话详情",
)
def get_terminal_session(
    session_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "session_manage")),
):
    """Get terminal session details."""
    session = get_terminal_session_record(db, session_id)
    if not session:
        raise AppException("会话不存在或已清理", status_code=404)
    return ok(ResourceSessionListItem.from_orm(session))


@router.post(
    "/terminal/sessions/{session_id}/close",
    response_model=ApiResponse[dict],
    summary="关闭会话",
)
async def close_terminal_session(
    session_id: str,
    reason: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "session_manage")),
):
    """Close terminal session."""
    session = get_terminal_session_record(db, session_id)
    if not session:
        logger.warning("Terminal session close ignored; session not found: %s", session_id)
        return ok({
            "message": "会话已断开或不存在",
            "already_closed": True,
        })

    # Close WebSocket session if it is still tracked (disconnect also releases
    # the session's dedicated DB session, so run it even when not active).
    ws_session = ws_manager.get_session(session.session_id)
    if ws_session:
        await ws_session.disconnect()
        ws_manager.remove_session(session.session_id)

    # Update database
    mark_terminal_session_closed(db, session)
    db.commit()

    return ok({"message": "会话已断开", "already_closed": False})


@router.post(
    "/terminal/sessions/{session_id}/terminate",
    response_model=ApiResponse[dict],
    summary="强制断开会话",
)
async def terminate_terminal_session(
    session_id: str,
    reason: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "session_manage")),
):
    """Forcefully terminate session."""
    return await close_terminal_session(session_id, reason, db, _)


@router.get(
    "/terminal/stats",
    response_model=ApiResponse[dict],
    summary="会话统计",
)
def get_terminal_stats(
    _: User = Depends(require_permission("ops", "read")),
):
    """Get terminal session statistics."""
    return ok({
        "active_sessions": ws_manager.count_active_sessions(),
        "total_sessions": len(ws_manager.sessions),
    })


@router.get(
    "/terminal/audit",
    response_model=ApiResponse[Page],
    summary="命令审计日志",
)
def list_command_audit(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "audit_read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    session_id: Optional[str] = Query(None),
    user_id: Optional[int] = Query(None),
    resource_id: Optional[int] = Query(None),
    risk_level: Optional[str] = Query(None),
):
    """Get command audit logs."""
    from app.models.operations import OpsCommandLog, OpsSession
    from sqlalchemy import select, func

    query = select(OpsCommandLog)

    if session_id:
        session_row = db.query(OpsSession).filter_by(session_id=session_id).first()
        query = query.where(OpsCommandLog.session_id == (session_row.id if session_row else -1))
    if user_id:
        query = query.where(OpsCommandLog.user_id == user_id)
    if resource_id:
        query = query.where(OpsCommandLog.resource_id == resource_id)
    if risk_level:
        query = query.where(OpsCommandLog.risk_level == risk_level)

    # Count total
    count_query = select(func.count()).select_from(OpsCommandLog)
    if session_id:
        session_row = db.query(OpsSession).filter_by(session_id=session_id).first()
        count_query = count_query.where(OpsCommandLog.session_id == (session_row.id if session_row else -1))
    if user_id:
        count_query = count_query.where(OpsCommandLog.user_id == user_id)
    if resource_id:
        count_query = count_query.where(OpsCommandLog.resource_id == resource_id)
    if risk_level:
        count_query = count_query.where(OpsCommandLog.risk_level == risk_level)
    total = db.execute(count_query).scalar()

    # Apply pagination and sorting
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(
        OpsCommandLog.created_at.desc()
    )

    audits = db.execute(query).scalars().all()

    return ok(Page.create(
        items=[{
            "id": a.id,
            "session_id": a.session_id,
            "user_id": a.user_id,
            "resource_id": a.resource_id,
            "command": a.command,
            "command_type": "shell",
            "result": a.result[:200] if a.result else "",  # 限制长度
            "exit_code": a.exit_code,
            "risk_level": a.risk_level,
            "execution_time_ms": None,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        } for a in audits],
        total=total,
        page=page,
        page_size=page_size,
    ))
