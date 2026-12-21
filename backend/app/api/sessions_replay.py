"""Session replay API endpoints for reviewing recorded terminal sessions."""
from __future__ import annotations

import logging
from typing import Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.operations import OpsCommandLog, OpsSession, OpsSessionRecord
from app.models.user import User
from app.schemas.common import ApiResponse, Page, ok
from app.core.exceptions import AppException
from app.services.rbac_service import RBACService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


def _session_with_audit_access(db: Session, user: User, session_id: int) -> OpsSession:
    """Resolve a replay session and enforce the resource audit boundary."""
    session = db.get(OpsSession, session_id)
    if not session:
        raise AppException("会话录像不存在或已清理", status_code=404)
    RBACService.require_resource_access(db, user, session.resource_id, "audit")
    return session


@router.get(
    "/session-records",
    response_model=ApiResponse[Page[dict]],
    summary="会话回放列表",
)
def list_session_records(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="搜索会话ID"),
    user_id: Optional[int] = Query(None),
    resource_id: Optional[int] = Query(None),
    start_time: Optional[str] = Query(None),
    end_time: Optional[str] = Query(None),
):
    """List recorded session replays."""
    if resource_id is not None:
        RBACService.require_resource_access(db, user, resource_id, "audit")
        resource_ids: set[int] | None = {resource_id}
    else:
        resource_ids = RBACService.accessible_resource_ids(db, user, "audit")

    def apply_filters(stmt):
        if resource_ids is not None:
            stmt = stmt.where(OpsSession.resource_id.in_(resource_ids))
        if keyword:
            stmt = stmt.where(OpsSession.session_id.ilike(f"%{keyword}%"))
        if user_id:
            stmt = stmt.where(OpsSession.user_id == user_id)
        if resource_id:
            stmt = stmt.where(OpsSession.resource_id == resource_id)
        if start_time:
            try:
                start = datetime.fromisoformat(start_time)
                stmt = stmt.where(OpsSession.started_at >= start)
            except ValueError:
                pass
        if end_time:
            try:
                end = datetime.fromisoformat(end_time)
                stmt = stmt.where(OpsSession.started_at <= end)
            except ValueError:
                pass
        return stmt

    record_count = (
        select(func.count())
        .select_from(OpsSessionRecord)
        .where(OpsSessionRecord.session_id == OpsSession.id)
        .correlate(OpsSession)
        .scalar_subquery()
        .label("record_count")
    )
    command_count = (
        select(func.count())
        .select_from(OpsCommandLog)
        .where(OpsCommandLog.session_id == OpsSession.id)
        .correlate(OpsSession)
        .scalar_subquery()
        .label("command_count")
    )
    query = apply_filters(select(OpsSession, record_count, command_count))

    # 只显示已结束且有录像输出或命令审计的会话。
    query = query.where(OpsSession.status == "closed")
    query = query.where(
        or_(
            select(OpsSessionRecord.id)
            .where(OpsSessionRecord.session_id == OpsSession.id)
            .exists(),
            select(OpsCommandLog.id)
            .where(OpsCommandLog.session_id == OpsSession.id)
            .exists(),
        )
    )

    # 计数
    count_query = apply_filters(select(func.count()).select_from(OpsSession)).where(
        OpsSession.status == "closed"
    )
    count_query = count_query.where(
        or_(
            select(OpsSessionRecord.id)
            .where(OpsSessionRecord.session_id == OpsSession.id)
            .exists(),
            select(OpsCommandLog.id)
            .where(OpsCommandLog.session_id == OpsSession.id)
            .exists(),
        )
    )
    total = db.execute(count_query).scalar()

    # 排序和分页
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(desc(OpsSession.started_at))

    sessions = db.execute(query).all()

    items = []
    for s, record_count, command_count in sessions:
        items.append({
            "id": s.id,
            "session_id": s.session_id,
            "user_id": s.user_id,
            "resource_id": s.resource_id,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            "duration_seconds": (
                int((s.ended_at - s.started_at).total_seconds())
                if s.ended_at and s.started_at
                else 0
            ),
            "terminal_rows": None,
            "terminal_cols": None,
            "record_count": record_count,
            "command_count": command_count,
            "has_replay": bool(record_count or command_count),
            "replay_source": "terminal" if record_count else "command_audit",
        })

    return ok(Page.create(items=items, total=total or 0, page=page, page_size=page_size))


@router.get(
    "/session-records/{session_id}",
    response_model=ApiResponse[dict],
    summary="会话回放详情",
)
def get_session_record(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Get session record details."""
    session = _session_with_audit_access(db, user, session_id)

    # 获取会话记录
    records = db.query(OpsSessionRecord).filter_by(session_id=session_id).order_by(
        OpsSessionRecord.created_at
    ).all()
    commands = db.query(OpsCommandLog).filter_by(session_id=session_id).order_by(
        OpsCommandLog.created_at
    ).all()

    if records:
        replay_records = [
            {
                "id": r.id,
                "timestamp": (
                    r.event_time.isoformat()
                    if r.event_time
                    else r.created_at.isoformat() if r.created_at else None
                ),
                "offset": _offset_seconds(session.started_at, r.event_time or r.created_at),
                "data": r.content or "",
                "event_type": r.record_type,
            }
            for r in records
        ]
        replay_source = "terminal"
    else:
        replay_records = [
            {
                "id": f"cmd-{c.id}",
                "timestamp": c.created_at.isoformat() if c.created_at else None,
                "offset": _offset_seconds(session.started_at, c.created_at),
                "data": _command_to_replay_text(c),
                "event_type": "command",
            }
            for c in commands
        ]
        replay_source = "command_audit"

    return ok({
        "id": session.id,
        "session_id": session.session_id,
        "user_id": session.user_id,
        "resource_id": session.resource_id,
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "duration_seconds": (
            int((session.ended_at - session.started_at).total_seconds())
            if session.ended_at and session.started_at
            else 0
        ),
        "terminal_rows": None,
        "terminal_cols": None,
        "record_count": len(records),
        "command_count": len(commands),
        "replay_source": replay_source,
        "records": replay_records,
        "commands": [
            {
                "id": c.id,
                "timestamp": c.created_at.isoformat() if c.created_at else None,
                "offset": _offset_seconds(session.started_at, c.created_at),
                "command": c.command,
                "output": c.result or "",
                "risk_level": c.risk_level,
            }
            for c in commands
        ],
    })


def _offset_seconds(started_at, event_at) -> int:
    if not started_at or not event_at:
        return 0
    if started_at.tzinfo and not event_at.tzinfo:
        event_at = event_at.replace(tzinfo=started_at.tzinfo)
    elif event_at.tzinfo and not started_at.tzinfo:
        started_at = started_at.replace(tzinfo=event_at.tzinfo)
    return max(0, int((event_at - started_at).total_seconds()))


def _command_to_replay_text(command: OpsCommandLog) -> str:
    result = command.result or ""
    if result:
        return f"$ {command.command}\n{result}\n"
    return f"$ {command.command}\n"


@router.get(
    "/session-records/{session_id}/download",
    summary="下载会话录像",
)
def download_session_record(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Download session record as archive."""
    import io
    import tarfile
    from datetime import datetime

    session = _session_with_audit_access(db, user, session_id)

    # 获取会话记录
    records = db.query(OpsSessionRecord).filter_by(session_id=session_id).order_by(
        OpsSessionRecord.created_at
    ).all()

    # 创建内存中的tar.gz文件
    tar_buffer = io.BytesIO()
    with tarfile.open(fileobj=tar_buffer, mode="w:gz") as tar:
        # 添加会话元数据
        metadata = f"""Session ID: {session.session_id}
User ID: {session.user_id}
Resource ID: {session.resource_id}
Started: {session.started_at}
Ended: {session.ended_at}
Duration: {(session.ended_at - session.started_at).total_seconds() if session.ended_at else 0} seconds
Terminal Size: unknown
Record Count: {len(records)}
"""
        metadata_info = tarfile.TarInfo(name="session_metadata.txt")
        metadata_bytes = metadata.encode("utf-8")
        metadata_info.size = len(metadata_bytes)
        tar.addfile(metadata_info, io.BytesIO(metadata_bytes))

        # 添加会话记录
        content = "\n".join([
            f"[{r.event_time or r.created_at}] {r.record_type}: {r.content or ''}"
            if (r.event_time or r.created_at) else f"{r.record_type}: {r.content or ''}"
            for r in records
        ])
        content_info = tarfile.TarInfo(name="session_log.txt")
        content_bytes = content.encode("utf-8")
        content_info.size = len(content_bytes)
        tar.addfile(content_info, io.BytesIO(content_bytes))

    tar_buffer.seek(0)

    return StreamingResponse(
        tar_buffer,
        media_type="application/gzip",
        headers={
            "Content-Disposition": f'attachment; filename="session-{session.session_id}.tar.gz"'
        },
    )
