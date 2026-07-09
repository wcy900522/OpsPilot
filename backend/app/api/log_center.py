"""Log Center API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.log_center import LogArchive, LogProviderConfig, LogSavedQuery, LogSourceConfig
from app.models.user import User
from app.schemas.common import ApiResponse, Page, ok
from app.schemas.log_center import (
    LogArchiveCreate,
    LogArchiveOut,
    LogProviderCreate,
    LogProviderOut,
    LogProviderUpdate,
    LogSearchRequest,
    LogSearchResult,
    LogSourceCreate,
    LogSourceOut,
    LogSourceUpdate,
    LogTailRequest,
    SavedQueryCreate,
    SavedQueryOut,
)
from app.services.log_center_service import LogCenterService, LogProviderClient


router = APIRouter(prefix="/log-center", tags=["日志中心 Log Center"])


@router.get("/overview", response_model=ApiResponse[dict], summary="日志概览")
def overview(db: Session = Depends(get_db), _: User = Depends(require_permission("log", "view"))):
    providers = LogCenterService.list_rows(db, LogProviderConfig, page=1, page_size=1)
    sources = LogCenterService.list_rows(db, LogSourceConfig, page=1, page_size=1)
    archives = LogCenterService.list_rows(db, LogArchive, page=1, page_size=1)
    return ok({"provider_count": providers.total, "source_count": sources.total, "archive_count": archives.total})


@router.get("/providers", response_model=ApiResponse[Page[LogProviderOut]], summary="Provider列表")
def list_providers(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), keyword: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_permission("log", "view"))):
    return ok(LogCenterService.list_rows(db, LogProviderConfig, page=page, page_size=page_size, keyword=keyword))


@router.post("/providers", response_model=ApiResponse[LogProviderOut], summary="新增Provider")
def create_provider(payload: LogProviderCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("log_provider", "manage"))):
    return ok(LogCenterService.create_provider(db, payload.model_dump(), user.id))


@router.put("/providers/{provider_id}", response_model=ApiResponse[LogProviderOut], summary="编辑Provider")
def update_provider(provider_id: int, payload: LogProviderUpdate, db: Session = Depends(get_db), user: User = Depends(require_permission("log_provider", "manage"))):
    return ok(LogCenterService.update_provider(db, provider_id, payload.model_dump(exclude_unset=True), user.id))


@router.delete("/providers/{provider_id}", response_model=ApiResponse[dict], summary="删除Provider")
def delete_provider(provider_id: int, db: Session = Depends(get_db), user: User = Depends(require_permission("log_provider", "manage"))):
    LogCenterService.soft_delete(db, LogProviderConfig, provider_id, user.id)
    return ok({"deleted": True})


@router.post("/providers/{provider_id}/test", response_model=ApiResponse[dict], summary="测试Provider连接")
def test_provider(provider_id: int, db: Session = Depends(get_db), _: User = Depends(require_permission("log_provider", "manage"))):
    return ok(LogCenterService.test_provider(db, provider_id))


@router.get("/sources", response_model=ApiResponse[Page[LogSourceOut]], summary="日志源列表")
def list_sources(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), source_type: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_permission("log", "view"))):
    filters = [LogSourceConfig.source_type == source_type] if source_type else None
    return ok(LogCenterService.list_rows(db, LogSourceConfig, page=page, page_size=page_size, filters=filters))


@router.post("/sources", response_model=ApiResponse[LogSourceOut], summary="新增日志源")
def create_source(payload: LogSourceCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("log", "manage"))):
    row = LogSourceConfig(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(row)


@router.put("/sources/{source_id}", response_model=ApiResponse[LogSourceOut], summary="编辑日志源")
def update_source(source_id: int, payload: LogSourceUpdate, db: Session = Depends(get_db), user: User = Depends(require_permission("log", "manage"))):
    return ok(_update_source(db, source_id, payload, user.id))


def _update_source(db: Session, source_id: int, payload: LogSourceUpdate, user_id: int):
    row = LogCenterService.get_or_404(db, LogSourceConfig, source_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    row.updated_by = user_id
    db.commit()
    db.refresh(row)
    return row


@router.delete("/sources/{source_id}", response_model=ApiResponse[dict], summary="删除日志源")
def delete_source(source_id: int, db: Session = Depends(get_db), user: User = Depends(require_permission("log", "manage"))):
    LogCenterService.soft_delete(db, LogSourceConfig, source_id, user.id)
    return ok({"deleted": True})


@router.post("/search", response_model=ApiResponse[LogSearchResult], summary="日志检索")
def search_logs(payload: LogSearchRequest, db: Session = Depends(get_db), user: User = Depends(require_permission("log", "view"))):
    return ok(LogCenterService.search(db, payload, user.id))


@router.post("/tail", response_model=ApiResponse[LogSearchResult], summary="实时Tail")
def tail_logs(payload: LogTailRequest, db: Session = Depends(get_db), _: User = Depends(require_permission("log", "view"))):
    provider = LogCenterService.get_or_404(db, LogProviderConfig, payload.provider_id)
    return ok(LogProviderClient(provider).tail(payload.query, payload.lines))


@router.get("/audit", response_model=ApiResponse[Page[dict]], summary="审计日志统一入口")
def audit_logs(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), keyword: str | None = None, db: Session = Depends(get_db), _: User = Depends(require_permission("log", "view"))):
    return ok(LogCenterService.audit_logs(db, page, page_size, keyword))


@router.get("/archives", response_model=ApiResponse[Page[LogArchiveOut]], summary="归档列表")
def list_archives(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), db: Session = Depends(get_db), _: User = Depends(require_permission("log_archive", "manage"))):
    return ok(LogCenterService.list_rows(db, LogArchive, page=page, page_size=page_size))


@router.post("/archives", response_model=ApiResponse[LogArchiveOut], summary="创建归档任务")
def create_archive(payload: LogArchiveCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("log_archive", "manage"))):
    row = LogArchive(**payload.model_dump(), status="pending", created_by=user.id, updated_by=user.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(row)


@router.get("/saved-queries", response_model=ApiResponse[Page[SavedQueryOut]], summary="保存查询列表")
def list_saved_queries(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), db: Session = Depends(get_db), _: User = Depends(require_permission("log", "view"))):
    return ok(LogCenterService.list_rows(db, LogSavedQuery, page=page, page_size=page_size))


@router.post("/saved-queries", response_model=ApiResponse[SavedQueryOut], summary="保存查询")
def create_saved_query(payload: SavedQueryCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("log", "manage"))):
    row = LogSavedQuery(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(row)
