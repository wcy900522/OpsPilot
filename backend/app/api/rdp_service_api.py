"""Windows RDP remote desktop API endpoints."""
from __future__ import annotations

import logging
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.models.operations import OpsWindowsDevice, OpsRdpSession
from app.schemas.common import ApiResponse, ok
from app.core.exceptions import AppException
from datetime import datetime

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


@router.get(
    "/rdp/devices",
    response_model=ApiResponse[dict],
    summary="获取 Windows 设备列表",
)
def list_rdp_devices(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """List Windows devices for RDP."""
    try:
        query = db.query(OpsWindowsDevice)
        total = query.count()
        
        devices = query.offset((page - 1) * page_size).limit(page_size).all()
        
        return ok({
            "items": [d.to_dict() for d in devices],
            "total": total,
            "page": page,
            "page_size": page_size,
        })
    except Exception as e:
        logger.error(f"Error listing devices: {e}")
        raise AppException(f"Failed to list devices: {str(e)}", status_code=500)


@router.post(
    "/rdp/connections",
    response_model=ApiResponse[dict],
    summary="创建 RDP 连接",
)
def create_rdp_connection(
    device_id: int = Query(...),
    credential_id: int = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Create RDP connection."""
    try:
        # 获取设备
        device = db.query(OpsWindowsDevice).filter_by(id=device_id).first()
        if not device:
            raise AppException("Device not found", status_code=404)
        
        # 创建 RDP 会话
        session = OpsRdpSession(
            user_id=user.id,
            device_id=device_id,
            credential_id=credential_id,
            status="connecting",
            started_at=datetime.utcnow(),
        )
        db.add(session)
        db.commit()
        
        return ok({
            "session_id": session.id,
            "device": device.to_dict(),
            "status": "connecting",
        })
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Connection failed: {e}")
        raise AppException(f"Failed to create connection: {str(e)}", status_code=500)


@router.get(
    "/rdp/sessions",
    response_model=ApiResponse[dict],
    summary="获取 RDP 会话列表",
)
def list_rdp_sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """List RDP sessions."""
    try:
        query = db.query(OpsRdpSession).filter_by(user_id=user.id)
        total = query.count()
        
        sessions = query.order_by(
            OpsRdpSession.started_at.desc()
        ).offset((page - 1) * page_size).limit(page_size).all()
        
        return ok({
            "items": [s.to_dict() for s in sessions],
            "total": total,
            "page": page,
            "page_size": page_size,
        })
    except Exception as e:
        logger.error(f"Error listing sessions: {e}")
        raise AppException(f"Failed to list sessions: {str(e)}", status_code=500)


@router.post(
    "/rdp/sessions/{session_id}/disconnect",
    response_model=ApiResponse[dict],
    summary="断开 RDP 连接",
)
def disconnect_rdp_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Disconnect RDP session."""
    try:
        session = db.query(OpsRdpSession).filter_by(
            id=session_id, user_id=user.id
        ).first()
        if not session:
            return ok({
                "message": "RDP 会话已断开或不存在",
                "already_disconnected": True,
            })
        
        session.status = "disconnected"
        session.ended_at = datetime.utcnow()
        db.commit()
        
        return ok({"message": "RDP 会话已断开", "already_disconnected": False})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Disconnect failed: {e}")
        raise AppException(f"Failed to disconnect: {str(e)}", status_code=500)


@router.get(
    "/rdp/sessions/{session_id}",
    response_model=ApiResponse[dict],
    summary="获取 RDP 会话详情",
)
def get_rdp_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get RDP session details."""
    try:
        session = db.query(OpsRdpSession).filter_by(
            id=session_id, user_id=user.id
        ).first()
        if not session:
            raise AppException("RDP 会话不存在或已清理", status_code=404)
        
        return ok(session.to_dict())
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Error getting session: {e}")
        raise AppException(f"Failed to get session: {str(e)}", status_code=500)
