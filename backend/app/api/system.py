"""System management APIs for dictionaries and operation audit logs."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.exceptions import AppException
from app.database.session import get_db
from app.models.operation_log import OperationLog
from app.models.system_dictionary import SystemDictionary
from app.models.user import User

router = APIRouter(tags=["系统管理 System"])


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
    body: dict,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dict", "manage")),
):
    name = (body.get("name") or "").strip()
    key = (body.get("key") or "").strip()
    if not name or not key:
        raise AppException("字典名称和字典键不能为空", status_code=400)
    if db.scalar(select(SystemDictionary).where(SystemDictionary.key == key)):
        raise AppException("字典键已存在", status_code=409)

    item = SystemDictionary(
        name=name,
        key=key,
        value=body.get("value"),
        sort=int(body.get("sort") or 0),
        description=body.get("description"),
        enabled=bool(body.get("enabled", True)),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"code": 0, "message": "创建成功", "data": _dict_out(item)}


@router.put("/dictionaries/{dict_id}", summary="更新数据字典")
def update_dictionary(
    dict_id: int,
    body: dict,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dict", "manage")),
):
    item = db.get(SystemDictionary, dict_id)
    if not item:
        raise AppException("字典不存在", status_code=404)

    new_key = (body.get("key") or item.key).strip()
    duplicated = db.scalar(
        select(SystemDictionary).where(
            SystemDictionary.key == new_key,
            SystemDictionary.id != dict_id,
        )
    )
    if duplicated:
        raise AppException("字典键已存在", status_code=409)

    item.name = (body.get("name") or item.name).strip()
    item.key = new_key
    item.value = body.get("value")
    item.sort = int(body.get("sort") or 0)
    item.description = body.get("description")
    item.enabled = bool(body.get("enabled", True))
    db.commit()
    db.refresh(item)
    return {"code": 0, "message": "更新成功", "data": _dict_out(item)}


@router.delete("/dictionaries/{dict_id}", summary="删除数据字典")
def delete_dictionary(
    dict_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dict", "manage")),
):
    item = db.get(SystemDictionary, dict_id)
    if not item:
        raise AppException("字典不存在", status_code=404)
    db.delete(item)
    db.commit()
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
