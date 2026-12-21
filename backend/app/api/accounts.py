"""Cloud account management endpoints."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.site_viewer import SITE_VIEWER
from app.database.session import get_db
from app.models.enums import SyncTrigger
from app.models.cloud_account import CloudAccount
from app.models.user import User
from app.core.audit_change import record_audit_change
from app.schemas.cloud_account import (
    CloudAccountCreate,
    CloudAccountOut,
    CloudAccountUpdate,
    SyncTriggerResult,
    TestConnectionResult,
)
from app.schemas.common import ApiResponse, Message, ok
from app.services import account_service, sync_service

router = APIRouter(prefix="/accounts", tags=["云账号 Accounts"])


def _audit_account_snapshot(account: CloudAccount) -> dict:
    """Audit account state without exposing encrypted or plaintext credentials."""
    return {
        "id": account.id,
        "name": account.name,
        "cloud_type": account.cloud_type,
        "status": account.status,
        "remark_configured": bool(account.remark),
        "provider_configured": bool(account.provider_config),
        "credentials_configured": bool(account.access_key and account.secret_key),
    }


@router.get("", response_model=ApiResponse[List[CloudAccountOut]], summary="云账号列表")
def list_accounts(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(
        "cloud_resource", "view", min_role="admin", allow_site_viewer=True,
    )),
):
    if user.role == SITE_VIEWER:
        return ok(account_service.list_account_summaries(db))
    return ok(account_service.list_accounts(db))


@router.post("", response_model=ApiResponse[CloudAccountOut], summary="新增云账号")
def create_account(
    payload: CloudAccountCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage", min_role="admin")),
):
    created = account_service.create_account(db, payload)
    account = account_service.get_account_or_404(db, created.id)
    record_audit_change(
        request, entity="cloud_account", entity_id=account.id, before=None, after=_audit_account_snapshot(account)
    )
    sync_service.start_sync(
        db, account, background_tasks, trigger=SyncTrigger.MANUAL
    )
    return ok(created, message="创建成功，已开始全资源区同步")


@router.put("/{account_id}", response_model=ApiResponse[CloudAccountOut], summary="编辑云账号")
def update_account(
    account_id: int,
    payload: CloudAccountUpdate,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage", min_role="admin")),
):
    before = _audit_account_snapshot(account_service.get_account_or_404(db, account_id))
    updated = account_service.update_account(db, account_id, payload)
    account = account_service.get_account_or_404(db, account_id)
    record_audit_change(
        request, entity="cloud_account", entity_id=account.id, before=before, after=_audit_account_snapshot(account)
    )
    return ok(updated, message="更新成功")


@router.delete("/{account_id}", response_model=ApiResponse[Message], summary="删除云账号")
def delete_account(
    account_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage", min_role="admin")),
):
    account = account_service.get_account_or_404(db, account_id)
    before = _audit_account_snapshot(account)
    account_service.delete_account(db, account_id)
    record_audit_change(
        request, entity="cloud_account", entity_id=account_id, before=before, after={"deleted": True}
    )
    return ok(Message(message="删除成功"))


@router.post(
    "/{account_id}/test",
    response_model=ApiResponse[TestConnectionResult],
    summary="测试连接",
)
def test_connection(
    account_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage", min_role="admin")),
):
    account = account_service.get_account_or_404(db, account_id)
    before = _audit_account_snapshot(account)
    result = account_service.test_connection(db, account_id)
    account = account_service.get_account_or_404(db, account_id)
    record_audit_change(
        request, entity="cloud_account", entity_id=account.id, before=before, after=_audit_account_snapshot(account)
    )
    return ok(result, message=result.message)


@router.post(
    "/{account_id}/sync",
    response_model=ApiResponse[SyncTriggerResult],
    summary="立即同步",
)
def sync_account(
    account_id: int,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("resource", "sync", min_role="admin")),
):
    account = account_service.get_account_or_404(db, account_id)
    task = sync_service.start_sync(
        db, account, background_tasks, trigger=SyncTrigger.MANUAL
    )
    # A sync may immediately invoke a provider in the background.  Keep the
    # operation record to task lifecycle metadata only; account configuration
    # and credentials are intentionally never copied into audit snapshots.
    record_audit_change(
        request,
        entity="cloud_account_sync",
        entity_id=account.id,
        before=None,
        after={
            "account_id": account.id,
            "sync_task_id": task.id,
            "sync_status": task.status,
            "trigger": SyncTrigger.MANUAL.value,
        },
    )
    return ok(
        SyncTriggerResult(
            task_id=task.id,
            account_id=account.id,
            status=task.status,
            message="同步任务已触发，正在后台执行",
        ),
        message="同步任务已触发",
    )
