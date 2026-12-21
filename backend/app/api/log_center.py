"""Log Center API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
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
from app.services.rbac_service import RBACService


router = APIRouter(prefix="/log-center", tags=["日志中心 Log Center"])
_unscoped_log_reader = require_permission("log", "view", min_role="admin")
_log_provider_manager = require_permission("log_provider", "manage", min_role="admin")
_log_source_manager = require_permission("log", "manage", min_role="admin")


def _audit_provider_snapshot(row: LogProviderConfig) -> dict:
    # Omit URL, labels, query patterns and errors, even if their keys look safe.
    return {
        "id": row.id, "name": row.name, "provider_type": row.provider_type,
        "auth_type": row.auth_type, "username": row.username,
        "verify_tls": row.verify_tls, "enabled": row.enabled,
        "authentication_configured": bool(row.password_encrypted or row.token_encrypted),
        "endpoint_configured": bool(row.base_url), "is_deleted": row.is_deleted,
    }


def _audit_source_snapshot(row: LogSourceConfig) -> dict:
    # Paths, query text and labels are deliberately excluded from the audit.
    return {
        "id": row.id, "name": row.name, "provider_id": row.provider_id,
        "source_type": row.source_type, "collection_mode": row.collection_mode,
        "resource_id": row.resource_id, "application_id": row.application_id,
        "environment_id": row.environment_id, "cluster_id": row.cluster_id,
        "enabled": row.enabled, "is_deleted": row.is_deleted,
        "path_configured": bool(row.path_pattern), "query_configured": bool(row.query_template),
    }


def _audit_archive_snapshot(row: LogArchive) -> dict:
    # Scope and storage paths can disclose retained data and infrastructure layout.
    return {
        "id": row.id, "name": row.name, "provider_id": row.provider_id,
        "compression": row.compression, "storage_type": row.storage_type,
        "status": row.status, "scope_configured": bool(row.scope),
        "storage_configured": bool(row.storage_path),
        "period_start_recorded": row.period_start is not None,
        "period_end_recorded": row.period_end is not None,
    }


def _audit_saved_query_snapshot(row: LogSavedQuery) -> dict:
    # Query and description are free-form and can contain sensitive search terms.
    return {
        "id": row.id, "name": row.name, "is_public": row.is_public,
        "query_configured": bool(row.query), "description_configured": bool(row.description),
        "created_by": row.created_by,
    }


@router.get("/overview", response_model=ApiResponse[dict], summary="日志概览")
def overview(db: Session = Depends(get_db), _: User = Depends(_unscoped_log_reader)):
    providers = LogCenterService.list_rows(db, LogProviderConfig, page=1, page_size=1)
    sources = LogCenterService.list_rows(db, LogSourceConfig, page=1, page_size=1)
    archives = LogCenterService.list_rows(db, LogArchive, page=1, page_size=1)
    return ok({"provider_count": providers.total, "source_count": sources.total, "archive_count": archives.total})


@router.get("/providers", response_model=ApiResponse[Page[LogProviderOut]], summary="Provider列表")
def list_providers(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), keyword: str | None = None, db: Session = Depends(get_db), _: User = Depends(_unscoped_log_reader)):
    return ok(LogCenterService.list_rows(db, LogProviderConfig, page=page, page_size=page_size, keyword=keyword))


@router.post("/providers", response_model=ApiResponse[LogProviderOut], summary="新增Provider")
def create_provider(payload: LogProviderCreate, db: Session = Depends(get_db), user: User = Depends(_log_provider_manager), request: Request = None):
    changes = []
    try:
        return ok(LogCenterService.create_provider(db, payload.model_dump(), user.id, audit_changes=changes))
    finally:
        for change in changes:
            record_audit_change(request, **change)


@router.put("/providers/{provider_id}", response_model=ApiResponse[LogProviderOut], summary="编辑Provider")
def update_provider(provider_id: int, payload: LogProviderUpdate, db: Session = Depends(get_db), user: User = Depends(_log_provider_manager), request: Request = None):
    changes = []
    try:
        return ok(LogCenterService.update_provider(db, provider_id, payload.model_dump(exclude_unset=True), user.id, audit_changes=changes))
    finally:
        for change in changes:
            record_audit_change(request, **change)


@router.delete("/providers/{provider_id}", response_model=ApiResponse[dict], summary="删除Provider")
def delete_provider(provider_id: int, db: Session = Depends(get_db), user: User = Depends(_log_provider_manager), request: Request = None):
    before = _audit_provider_snapshot(LogCenterService.get_or_404(db, LogProviderConfig, provider_id))
    LogCenterService.soft_delete(db, LogProviderConfig, provider_id, user.id)
    record_audit_change(request, entity="log_provider", entity_id=provider_id,
                        before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.post("/providers/{provider_id}/test", response_model=ApiResponse[dict], summary="测试Provider连接")
def test_provider(provider_id: int, db: Session = Depends(get_db), _: User = Depends(_log_provider_manager), request: Request = None):
    changes = []
    try:
        return ok(LogCenterService.test_provider(db, provider_id, audit_changes=changes))
    finally:
        for change in changes:
            record_audit_change(request, **change)


@router.get("/sources", response_model=ApiResponse[Page[LogSourceOut]], summary="日志源列表")
def list_sources(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), source_type: str | None = None, db: Session = Depends(get_db), _: User = Depends(_unscoped_log_reader)):
    filters = [LogSourceConfig.source_type == source_type] if source_type else None
    return ok(LogCenterService.list_rows(db, LogSourceConfig, page=page, page_size=page_size, filters=filters))


@router.post("/sources", response_model=ApiResponse[LogSourceOut], summary="新增日志源")
def create_source(payload: LogSourceCreate, db: Session = Depends(get_db), user: User = Depends(_log_source_manager), request: Request = None):
    row = LogSourceConfig(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(row)
    db.flush()
    after = _audit_source_snapshot(row)
    db.commit()
    record_audit_change(request, entity="log_source", entity_id=after["id"], before=None, after=after)
    db.refresh(row)
    return ok(row)


@router.put("/sources/{source_id}", response_model=ApiResponse[LogSourceOut], summary="编辑日志源")
def update_source(source_id: int, payload: LogSourceUpdate, db: Session = Depends(get_db), user: User = Depends(_log_source_manager), request: Request = None):
    row = LogCenterService.get_or_404(db, LogSourceConfig, source_id)
    before = _audit_source_snapshot(row)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    row.updated_by = user.id
    after = _audit_source_snapshot(row)
    db.commit()
    record_audit_change(request, entity="log_source", entity_id=after["id"], before=before, after=after)
    db.refresh(row)
    return ok(row)


@router.delete("/sources/{source_id}", response_model=ApiResponse[dict], summary="删除日志源")
def delete_source(source_id: int, db: Session = Depends(get_db), user: User = Depends(_log_source_manager), request: Request = None):
    before = _audit_source_snapshot(LogCenterService.get_or_404(db, LogSourceConfig, source_id))
    LogCenterService.soft_delete(db, LogSourceConfig, source_id, user.id)
    record_audit_change(request, entity="log_source", entity_id=source_id,
                        before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.post("/search", response_model=ApiResponse[LogSearchResult], summary="日志检索")
def search_logs(payload: LogSearchRequest, db: Session = Depends(get_db), user: User = Depends(_unscoped_log_reader)):
    return ok(LogCenterService.search(db, payload, user.id))


@router.post("/tail", response_model=ApiResponse[LogSearchResult], summary="实时Tail")
def tail_logs(payload: LogTailRequest, db: Session = Depends(get_db), _: User = Depends(_unscoped_log_reader)):
    provider = LogCenterService.get_enabled_provider(db, payload.provider_id)
    return ok(LogProviderClient(provider).tail(payload.query, payload.lines))


@router.get("/audit", response_model=ApiResponse[Page[dict]], summary="审计日志统一入口")
def audit_logs(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), keyword: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_permission("ops", "audit_read"))):
    resource_ids = RBACService.accessible_resource_ids(db, user, "audit")
    return ok(LogCenterService.audit_logs(db, page, page_size, keyword, resource_ids=resource_ids))


@router.get("/archives", response_model=ApiResponse[Page[LogArchiveOut]], summary="归档列表")
def list_archives(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), db: Session = Depends(get_db), _: User = Depends(require_permission("log_archive", "manage"))):
    return ok(LogCenterService.list_rows(db, LogArchive, page=page, page_size=page_size))


@router.post("/archives", response_model=ApiResponse[LogArchiveOut], summary="创建归档任务")
def create_archive(payload: LogArchiveCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("log_archive", "manage")), request: Request = None):
    row = LogArchive(**payload.model_dump(), status="pending", created_by=user.id, updated_by=user.id)
    db.add(row)
    db.flush()
    after = _audit_archive_snapshot(row)
    db.commit()
    record_audit_change(request, entity="log_archive", entity_id=after["id"], before=None, after=after)
    db.refresh(row)
    return ok(row)


@router.get("/saved-queries", response_model=ApiResponse[Page[SavedQueryOut]], summary="保存查询列表")
def list_saved_queries(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("log", "view")),
):
    """Show explicitly shared searches and the current user's private searches."""
    return ok(LogCenterService.list_rows(
        db,
        LogSavedQuery,
        page=page,
        page_size=page_size,
        filters=[or_(LogSavedQuery.is_public.is_(True), LogSavedQuery.created_by == user.id)],
    ))


@router.post("/saved-queries", response_model=ApiResponse[SavedQueryOut], summary="保存查询")
def create_saved_query(payload: SavedQueryCreate, db: Session = Depends(get_db), user: User = Depends(require_permission("log", "manage")), request: Request = None):
    row = LogSavedQuery(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(row)
    db.flush()
    after = _audit_saved_query_snapshot(row)
    db.commit()
    record_audit_change(request, entity="log_saved_query", entity_id=after["id"], before=None, after=after)
    db.refresh(row)
    return ok(row)
