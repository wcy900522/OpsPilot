"""Compatibility API for session recording and playback pages.

The platform currently persists terminal session output in ``OpsSession`` and
``OpsSessionRecord``. These endpoints expose that data under the newer
``/ops/recordings`` contract used by the frontend without requiring a separate
recording table.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
from app.database.session import get_db
from app.models.user import User
from app.models.operations import OpsCommandLog, OpsSession, OpsSessionRecord
from app.schemas.common import ApiResponse, ok
from app.core.exceptions import AppException
from app.services.rbac_service import RBACService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


def _recording_with_access(
    db: Session, user: User, recording_id: int, permission: str
) -> OpsSession:
    """Resolve a recording and enforce its resource-level permission."""
    recording = db.get(OpsSession, recording_id)
    if not recording:
        raise AppException("Recording not found", status_code=404)
    RBACService.require_resource_access(db, user, recording.resource_id, permission)
    return recording


def _audit_recording_snapshot(session: OpsSession) -> dict:
    """Allowlist recording lifecycle state and exclude replay content."""
    return {
        "id": session.id,
        "session_id": session.session_id,
        "user_id": session.user_id,
        "resource_id": session.resource_id,
        "protocol": session.protocol,
        "status": session.status,
        "duration_seconds": session.duration_seconds,
    }


@router.get(
    "/recordings",
    response_model=ApiResponse[dict],
    summary="获取会话录制列表",
)
def list_recordings(
    session_id: Optional[int] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """List session recordings."""
    try:
        filters = []
        if session_id:
            _recording_with_access(db, user, session_id, "audit")
            filters.append(OpsSession.id == session_id)
            resource_ids: set[int] | None = None
        else:
            resource_ids = RBACService.accessible_resource_ids(db, user, "audit")
        if resource_ids is not None:
            filters.append(OpsSession.resource_id.in_(resource_ids))
        if keyword:
            filters.append(OpsSession.session_id.ilike(f"%{keyword}%"))

        total_stmt = select(func.count(OpsSession.id))
        if filters:
            total_stmt = total_stmt.where(*filters)
        total = db.scalar(total_stmt) or 0

        stmt = (
            select(OpsSession)
            .order_by(OpsSession.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        if filters:
            stmt = stmt.where(*filters)
        recordings = db.execute(stmt).scalars().all()
        recording_ids = [recording.id for recording in recordings]

        command_counts = _count_by_session(db, OpsCommandLog, recording_ids)
        record_counts = _count_by_session(db, OpsSessionRecord, recording_ids)

        return ok({
            "items": [
                _session_to_recording(
                    recording,
                    command_count=command_counts.get(recording.id, 0),
                    record_count=record_counts.get(recording.id, 0),
                )
                for recording in recordings
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        })
    except Exception as e:
        logger.error(f"Error listing recordings: {e}")
        raise AppException(f"Failed to list recordings: {str(e)}", status_code=500)


@router.get(
    "/recordings/{recording_id}",
    response_model=ApiResponse[dict],
    summary="获取录制详情",
)
def get_recording(
    recording_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Get recording details."""
    try:
        recording = _recording_with_access(db, user, recording_id, "audit")

        command_count = db.scalar(
            select(func.count(OpsCommandLog.id)).where(OpsCommandLog.session_id == recording.id)
        ) or 0
        record_count = db.scalar(
            select(func.count(OpsSessionRecord.id)).where(OpsSessionRecord.session_id == recording.id)
        ) or 0

        return ok(
            _session_to_recording(
                recording,
                command_count=int(command_count),
                record_count=int(record_count),
            )
        )
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Error getting recording: {e}")
        raise AppException(f"Failed to get recording: {str(e)}", status_code=500)


@router.get(
    "/recordings/{recording_id}/playback",
    response_model=ApiResponse[dict],
    summary="获取录制回放数据",
)
def get_recording_playback(
    recording_id: int,
    start: int = Query(0, ge=0),
    end: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
):
    """Get recording playback data."""
    try:
        recording = _recording_with_access(db, user, recording_id, "audit")

        started_at = recording.started_at or recording.created_at
        if end is None:
            end = recording.duration_seconds or 3600

        command_query = select(OpsCommandLog).where(OpsCommandLog.session_id == recording.id)
        if started_at:
            window_start = started_at + timedelta(seconds=start)
            window_end = started_at + timedelta(seconds=end)
            command_query = command_query.where(
                OpsCommandLog.created_at >= window_start,
                OpsCommandLog.created_at <= window_end,
            )
        command_query = command_query.order_by(OpsCommandLog.created_at)

        commands = []
        for command in db.execute(command_query).scalars().all():
            offset = 0
            if started_at and command.created_at:
                offset = max(0, int((command.created_at - started_at).total_seconds()))
            if start <= offset <= end:
                commands.append((offset, command))

        record_query = select(OpsSessionRecord).where(
            OpsSessionRecord.session_id == recording.id
        )
        if started_at:
            record_time = func.coalesce(OpsSessionRecord.event_time, OpsSessionRecord.created_at)
            record_query = record_query.where(
                record_time >= window_start,
                record_time <= window_end,
            )
        record_query = record_query.order_by(
            OpsSessionRecord.event_time,
            OpsSessionRecord.created_at,
        )
        records = db.execute(record_query).scalars().all()

        return ok({
            "recording_id": recording_id,
            "session_id": recording.session_id,
            "duration": recording.duration_seconds,
            "commands": [
                {
                    "timestamp": offset,
                    "command": c.command,
                    "output": c.result[:1000] if c.result else "",
                    "risk_level": c.risk_level,
                } for offset, c in commands
            ],
            "records": [
                {
                    "timestamp": (
                        r.event_time.isoformat()
                        if r.event_time
                        else r.created_at.isoformat() if r.created_at else None
                    ),
                    "event_type": r.record_type,
                    "data": r.content or "",
                }
                for r in records
            ],
            "total_commands": len(commands),
        })
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Error getting playback: {e}")
        raise AppException(f"Failed to get playback: {str(e)}", status_code=500)


@router.post(
    "/recordings/{recording_id}/start",
    response_model=ApiResponse[dict],
    summary="启动会话录制",
)
def start_recording(
    recording_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "session_manage")),
):
    """Start session recording."""
    try:
        recording = _recording_with_access(db, user, recording_id, "terminal")

        before = _audit_recording_snapshot(recording)
        recording.status = "online"
        recording.started_at = datetime.utcnow()
        db.commit()
        record_audit_change(
            request, entity="ops_session_recording", entity_id=recording.id,
            before=before, after=_audit_recording_snapshot(recording),
        )

        return ok({"message": "Recording started"})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Error starting recording: {e}")
        raise AppException(f"Failed to start recording: {str(e)}", status_code=500)


@router.post(
    "/recordings/{recording_id}/stop",
    response_model=ApiResponse[dict],
    summary="停止会话录制",
)
def stop_recording(
    recording_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "session_manage")),
):
    """Stop session recording."""
    try:
        recording = _recording_with_access(db, user, recording_id, "terminal")

        before = _audit_recording_snapshot(recording)
        recording.status = "closed"
        recording.ended_at = datetime.utcnow()

        if recording.started_at and recording.ended_at:
            recording.duration_seconds = int(
                (recording.ended_at - recording.started_at).total_seconds()
            )

        db.commit()
        record_audit_change(
            request, entity="ops_session_recording", entity_id=recording.id,
            before=before, after=_audit_recording_snapshot(recording),
        )

        return ok({
            "message": "Recording stopped",
            "duration": recording.duration_seconds
        })
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Error stopping recording: {e}")
        raise AppException(f"Failed to stop recording: {str(e)}", status_code=500)


@router.delete(
    "/recordings/{recording_id}",
    response_model=ApiResponse[dict],
    summary="删除录制",
)
def delete_recording(
    recording_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "session_manage")),
):
    """Delete recording."""
    try:
        recording = _recording_with_access(db, user, recording_id, "terminal")

        before = _audit_recording_snapshot(recording)
        db.delete(recording)
        db.commit()
        record_audit_change(
            request, entity="ops_session_recording", entity_id=recording_id,
            before=before, after={"deleted": True},
        )

        return ok({"message": "Recording deleted"})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Error deleting recording: {e}")
        raise AppException(f"Failed to delete recording: {str(e)}", status_code=500)


def _session_to_recording(
    session: OpsSession,
    command_count: int = 0,
    record_count: int = 0,
) -> dict:
    return {
        "id": session.id,
        "session_id": session.session_id,
        "user_id": session.user_id,
        "resource_id": session.resource_id,
        "protocol": session.protocol,
        "status": "recording" if session.status == "online" else "stopped",
        "duration": session.duration_seconds,
        "command_count": command_count,
        "record_count": record_count,
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "created_at": session.created_at.isoformat() if session.created_at else None,
    }


def _count_by_session(db: Session, model, session_ids: list[int]) -> dict[int, int]:
    if not session_ids:
        return {}

    rows = db.execute(
        select(model.session_id, func.count(model.id))
        .where(model.session_id.in_(session_ids))
        .group_by(model.session_id)
    ).all()
    return {int(session_id): int(count) for session_id, count in rows}
