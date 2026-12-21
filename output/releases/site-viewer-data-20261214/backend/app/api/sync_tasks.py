"""Sync task (log) endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.site_viewer import SITE_VIEWER
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse, Page, ok
from app.schemas.sync_task import SyncTaskOut
from app.services import sync_task_service

router = APIRouter(prefix="/sync-tasks", tags=["同步日志 SyncTasks"])


@router.get(
    "",
    response_model=ApiResponse[Page[SyncTaskOut]],
    summary="同步日志列表",
)
def list_sync_tasks(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(
        "cloud_resource", "view", min_role="admin", allow_site_viewer=True,
    )),
    account_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    status: str | None = None,
    observed_at: AwareDatetime | None = None,
):
    return ok(
        sync_task_service.list_sync_tasks(
            db, account_id=account_id, page=page, page_size=page_size,
            status=status, observed_at=observed_at, summary_only=user.role == SITE_VIEWER,
        )
    )
