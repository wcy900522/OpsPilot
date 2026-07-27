"""Cloud account management endpoints."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.enums import SyncTrigger
from app.models.user import User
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


@router.get("", response_model=ApiResponse[List[CloudAccountOut]], summary="云账号列表")
def list_accounts(
    db: Session = Depends(get_db), _: User = Depends(require_permission("cloud_resource", "view"))
):
    return ok(account_service.list_accounts(db))


@router.post("", response_model=ApiResponse[CloudAccountOut], summary="新增云账号")
def create_account(
    payload: CloudAccountCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage")),
):
    created = account_service.create_account(db, payload)
    account = account_service.get_account_or_404(db, created.id)
    sync_service.start_sync(
        db, account, background_tasks, trigger=SyncTrigger.MANUAL
    )
    return ok(created, message="创建成功，已开始全资源区同步")


@router.put("/{account_id}", response_model=ApiResponse[CloudAccountOut], summary="编辑云账号")
def update_account(
    account_id: int,
    payload: CloudAccountUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage")),
):
    return ok(account_service.update_account(db, account_id, payload), message="更新成功")


@router.delete("/{account_id}", response_model=ApiResponse[Message], summary="删除云账号")
def delete_account(
    account_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage")),
):
    account_service.delete_account(db, account_id)
    return ok(Message(message="删除成功"))


@router.post(
    "/{account_id}/test",
    response_model=ApiResponse[TestConnectionResult],
    summary="测试连接",
)
def test_connection(
    account_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("cloud_provider", "manage")),
):
    result = account_service.test_connection(db, account_id)
    return ok(result, message=result.message)


@router.post(
    "/{account_id}/sync",
    response_model=ApiResponse[SyncTriggerResult],
    summary="立即同步",
)
def sync_account(
    account_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("resource", "sync")),
):
    account = account_service.get_account_or_404(db, account_id)
    task = sync_service.start_sync(
        db, account, background_tasks, trigger=SyncTrigger.MANUAL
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
