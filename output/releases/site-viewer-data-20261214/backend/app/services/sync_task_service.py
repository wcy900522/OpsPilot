"""Sync task (log) query service."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.cloud_account import CloudAccount
from app.models.sync_task import SyncTask
from app.schemas.common import Page
from app.schemas.sync_task import SyncTaskOut


def list_sync_tasks(
    db: Session,
    *,
    account_id: Optional[int] = None,
    status: str | None = None,
    observed_at: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
    summary_only: bool = False,
) -> Page[SyncTaskOut]:
    filters = []
    if account_id:
        filters.append(SyncTask.account_id == account_id)
    if status:
        filters.append(SyncTask.status == status)
    if observed_at is not None:
        end = observed_at.astimezone(timezone.utc)
        filters.append(SyncTask.start_time.between(end - timedelta(hours=24), end))

    total = db.execute(
        select(func.count()).select_from(SyncTask).where(*filters)
    ).scalar_one()

    fields = [
        SyncTask.id, SyncTask.account_id, SyncTask.trigger_type, SyncTask.status,
        SyncTask.start_time, SyncTask.end_time, SyncTask.resource_count,
        SyncTask.success_count, SyncTask.failed_count,
        CloudAccount.name.label('account_name'), CloudAccount.cloud_type,
    ]
    if not summary_only:
        fields.append(SyncTask.error_message)
    stmt = (
        select(*fields)
        .join(CloudAccount, CloudAccount.id == SyncTask.account_id)
        .where(*filters)
        .order_by(SyncTask.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    items = [SyncTaskOut.model_validate(dict(row)) for row in db.execute(stmt).mappings()]

    return Page.create(items, total=total, page=page, page_size=page_size)
