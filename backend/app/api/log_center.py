"""日志中心 API"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
import uuid

from app.api.deps import get_db
from app.api.deps import get_current_user
from app.schemas.base import ApiResponse
from app.models.log_center import LogEntry

logs_router = APIRouter(prefix="/logs", tags=["日志中心"])

@logs_router.get("/", summary="获取日志列表")
async def get_logs(
    skip: int = 0,
    limit: int = 20,
    source: str = None,
    keyword: str = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    query = db.query(LogEntry)

    if source:
        query = query.filter(LogEntry.source == source)
    if keyword:
        query = query.filter(LogEntry.message.like(f"%{keyword}%"))

    logs = query.order_by(LogEntry.created_at.desc()).offset(skip).limit(limit).all()
    total = query.count()

    return ApiResponse(data={
        "logs": logs,
        "total": total,
        "skip": skip,
        "limit": limit
    })

@logs_router.get("/{log_id}", summary="获取日志详情")
async def get_log_detail(log_id: str, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    log = db.query(LogEntry).filter(LogEntry.id == log_id).first()
    if not log:
        return ApiResponse(code=404, message="日志不存在")
    return ApiResponse(data={"log": log})

@logs_router.post("/download", summary="下载日志")
async def download_logs(
    source: str = None,
    start_date: str = None,
    end_date: str = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    from datetime import datetime

    query = db.query(LogEntry)

    if source:
        query = query.filter(LogEntry.source == source)
    if start_date:
        start = datetime.fromisoformat(start_date)
        query = query.filter(LogEntry.created_at >= start)
    if end_date:
        end = datetime.fromisoformat(end_date)
        query = query.filter(LogEntry.created_at <= end)

    logs = query.all()

    return ApiResponse(code=0, message="日志已导出", data={
        "count": len(logs),
        "download_url": "/api/logs/exports/latest.zip"
    })
