"""System management APIs for dictionaries and operation audit logs."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_any_permission, require_permission
from app.core.audit_change import record_audit_change
from app.core.exceptions import AppException
from app.database.session import get_db
from app.models.operation_log import OperationLog
from app.models.system_dictionary import SystemDictionary
from app.models.user import User
from app.schemas.system import DictionaryCreate, DictionaryUpdate

router = APIRouter(tags=["系统管理 System"])


@router.get("/system/assignees", summary="业务负责人选项")
def list_assignees(keyword: str | None = Query(None, max_length=128), db: Session = Depends(get_db), _: User = Depends(require_any_permission(("app", "create"), ("app", "update"), ("finops", "governance_manage"), ("finops", "recommendation_manage")))):
    stmt = select(User).where(User.is_active.is_(True))
    if keyword:
        term = "%" + keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(or_(User.username.ilike(term, escape="\\"), User.full_name.ilike(term, escape="\\")))
    return {"code": 0, "message": "success", "data": [{"id": row.id, "name": row.full_name or row.username} for row in db.scalars(stmt.order_by(User.username, User.id).limit(50))]}


def _dict_out(item: SystemDictionary) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "key": item.key,
        "value": item.value,
        "sort": item.sort,
        "description": item.description,
        "enabled": item.enabled,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def _audit_dictionary_snapshot(item: SystemDictionary) -> dict:
    """Dictionary state without arbitrary value/description text."""
    return {
        "id": item.id,
        "name": item.name,
        "key": item.key,
        "sort": item.sort,
        "enabled": item.enabled,
    }


@router.get("/dictionaries/", summary="数据字典列表")
def list_dictionaries(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dict", "read")),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=200),
    name: str | None = Query(None),
    key: str | None = Query(None),
):
    query = select(SystemDictionary)
    count_query = select(func.count(SystemDictionary.id))
    if name:
        condition = SystemDictionary.name.ilike(f"%{name}%")
        query = query.where(condition)
        count_query = count_query.where(condition)
    if key:
        condition = SystemDictionary.key.ilike(f"%{key}%")
        query = query.where(condition)
        count_query = count_query.where(condition)

    total = db.scalar(count_query) or 0
    items = db.scalars(
        query.order_by(SystemDictionary.sort, SystemDictionary.id)
        .offset(skip)
        .limit(limit)
    ).all()
    return {"code": 0, "message": "ok", "data": {"total": total, "items": [_dict_out(i) for i in items]}}


@router.post("/dictionaries/", summary="创建数据字典")
def create_dictionary(
    body: DictionaryCreate,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dict", "manage")),
):
    if db.scalar(select(SystemDictionary).where(SystemDictionary.key == body.key)):
        raise AppException("字典键已存在", status_code=409)

    item = SystemDictionary(
        **body.model_dump(),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    record_audit_change(
        request,
        entity="system_dictionary",
        entity_id=item.id,
        before=None,
        after=_audit_dictionary_snapshot(item),
    )
    return {"code": 0, "message": "创建成功", "data": _dict_out(item)}


@router.put("/dictionaries/{dict_id}", summary="更新数据字典")
def update_dictionary(
    dict_id: int,
    body: DictionaryUpdate,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dict", "manage")),
):
    item = db.get(SystemDictionary, dict_id)
    if not item:
        raise AppException("字典不存在", status_code=404)

    changes = body.model_dump(exclude_unset=True)
    new_key = changes.get("key", item.key)
    duplicated = db.scalar(
        select(SystemDictionary).where(
            SystemDictionary.key == new_key,
            SystemDictionary.id != dict_id,
        )
    )
    if duplicated:
        raise AppException("字典键已存在", status_code=409)

    before = _audit_dictionary_snapshot(item)
    for field, value in changes.items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    record_audit_change(
        request,
        entity="system_dictionary",
        entity_id=item.id,
        before=before,
        after=_audit_dictionary_snapshot(item),
    )
    return {"code": 0, "message": "更新成功", "data": _dict_out(item)}


@router.delete("/dictionaries/{dict_id}", summary="删除数据字典")
def delete_dictionary(
    dict_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dict", "manage")),
):
    item = db.get(SystemDictionary, dict_id)
    if not item:
        raise AppException("字典不存在", status_code=404)
    before = _audit_dictionary_snapshot(item)
    db.delete(item)
    db.commit()
    record_audit_change(
        request,
        entity="system_dictionary",
        entity_id=dict_id,
        before=before,
        after=None,
    )
    return {"code": 0, "message": "删除成功", "data": None}


@router.get("/audit-logs/", summary="操作审计日志列表")
def list_audit_logs(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("audit", "read")),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=200),
    user: str | None = Query(None),
    action: str | None = Query(None),
    resource: str | None = Query(None),
):
    query = select(OperationLog)
    count_query = select(func.count(OperationLog.id))
    if user:
        condition = OperationLog.username.ilike(f"%{user}%")
        query = query.where(condition)
        count_query = count_query.where(condition)
    if action:
        condition = OperationLog.operation.ilike(f"%{action}%")
        query = query.where(condition)
        count_query = count_query.where(condition)
    if resource:
        condition = OperationLog.request_path.ilike(f"%{resource}%")
        query = query.where(condition)
        count_query = count_query.where(condition)

    total = db.scalar(count_query) or 0
    logs = db.scalars(
        query.order_by(OperationLog.created_at.desc()).offset(skip).limit(limit)
    ).all()
    items = [
        {
            "id": log.id,
            "user_id": log.username,
            "action": log.operation,
            "resource": log.request_path,
            "resource_id": None,
            "status": "success" if (log.status_code or 500) < 400 else "failed",
            "changes": f"{log.method or ''} {log.request_path or ''} -> {log.status_code}",
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in logs
    ]
    return {"code": 0, "message": "ok", "data": {"total": total, "items": items}}
