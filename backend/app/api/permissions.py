"""Permission management API endpoints."""
from __future__ import annotations

import logging
from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select, and_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.models.user import User
from app.models.operations import OpsResourceGrant
from app.models.cloud_resource import CloudResource
from app.schemas.common import ApiResponse, Page, ok
from app.core.exceptions import AppException, PermissionDeniedError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])

# Grants are the access-control data plane itself; only administrators may read
# or mutate them, and only this vocabulary of permissions is accepted.
ALLOWED_SUBJECT_TYPES = {"user", "role"}
ALLOWED_PERMISSIONS = {"view", "terminal", "file", "audit", "admin"}


def _validate_grant_input(subject_type: str, permissions: List[str]) -> None:
    if subject_type not in ALLOWED_SUBJECT_TYPES:
        raise AppException("subject_type 非法（仅 user/role）", status_code=400)
    invalid = [p for p in permissions if p not in ALLOWED_PERMISSIONS]
    if invalid:
        raise AppException(f"权限取值非法: {', '.join(invalid)}", status_code=400)


@router.get(
    "/permissions",
    response_model=ApiResponse[Page[dict]],
    summary="权限列表",
)
def list_permissions(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="搜索主体"),
    subject_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    """List resource grants/permissions."""
    query = select(OpsResourceGrant)

    # 应用过滤
    if keyword:
        query = query.where(
            OpsResourceGrant.subject_id.cast(str).ilike(f"%{keyword}%")
        )
    if subject_type:
        query = query.where(OpsResourceGrant.subject_type == subject_type)
    if status:
        query = query.where(OpsResourceGrant.status == status)

    # 计数
    count_query = select(func.count()).select_from(OpsResourceGrant)
    if subject_type:
        count_query = count_query.where(OpsResourceGrant.subject_type == subject_type)
    if status:
        count_query = count_query.where(OpsResourceGrant.status == status)
    total = db.execute(count_query).scalar()

    # 排序和分页
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(desc(OpsResourceGrant.id))

    grants = db.execute(query).scalars().all()

    items = [
        {
            "id": g.id,
            "subject_type": g.subject_type,  # user or role
            "subject_id": g.subject_id,
            "resource_id": g.resource_id,
            "permission": g.permission,  # view, terminal, file, audit, admin
            "status": g.status,  # active, inactive
            "granted_at": g.created_at.isoformat() if g.created_at else None,
            "granted_by": g.granted_by,
        }
        for g in grants
    ]

    return ok(Page.create(items=items, total=total or 0, page=page, page_size=page_size))


@router.post(
    "/permissions/grant",
    response_model=ApiResponse[dict],
    summary="授予权限",
)
def grant_permission(
    subject_type: str = Query(...),  # user or role
    subject_id: int = Query(...),
    resource_id: int = Query(...),
    permissions: List[str] = Query(...),  # view, terminal, file, audit, admin
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    """Grant permissions to a user or role for a resource."""
    _validate_grant_input(subject_type, permissions)
    # 验证资源存在
    resource = db.query(CloudResource).filter_by(id=resource_id).first()
    if not resource:
        raise AppException("Resource not found", status_code=404)

    # 对每个权限创建一个授权记录
    created_grants = []
    for permission in permissions:
        # 检查是否已存在
        existing = db.query(OpsResourceGrant).filter_by(
            subject_type=subject_type,
            subject_id=subject_id,
            resource_id=resource_id,
            permission=permission,
        ).first()

        if not existing:
            grant = OpsResourceGrant(
                subject_type=subject_type,
                subject_id=subject_id,
                resource_id=resource_id,
                permission=permission,
                status="active",
                granted_by=user.id,
            )
            db.add(grant)
            created_grants.append(grant)

    db.commit()

    return ok({
        "message": f"Granted {len(created_grants)} permission(s)",
        "grants_created": len(created_grants),
    })


@router.delete(
    "/permissions/{grant_id}",
    response_model=ApiResponse[dict],
    summary="撤销权限",
)
def revoke_permission(
    grant_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    """Revoke a permission grant."""
    grant = db.query(OpsResourceGrant).filter_by(id=grant_id).first()
    if not grant:
        raise AppException("Permission not found", status_code=404)

    db.delete(grant)
    db.commit()

    return ok({"message": "Permission revoked"})


@router.get(
    "/permissions/user/{user_id}/resources",
    response_model=ApiResponse[list],
    summary="获取用户资源权限",
)
def get_user_resource_permissions(
    user_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """Get all resources a user has access to."""
    # A user may inspect only their own grants; admins may inspect anyone.
    if current.role != "admin" and current.id != user_id:
        raise PermissionDeniedError("只能查看本人的资源授权")
    grants = db.query(OpsResourceGrant).filter_by(
        subject_type="user",
        subject_id=user_id,
        status="active",
    ).all()

    resources = {}
    for grant in grants:
        resource_id = grant.resource_id
        if resource_id not in resources:
            resources[resource_id] = {
                "resource_id": resource_id,
                "permissions": []
            }
        if grant.permission not in resources[resource_id]["permissions"]:
            resources[resource_id]["permissions"].append(grant.permission)

    return ok(list(resources.values()))


@router.post(
    "/permissions/batch-grant",
    response_model=ApiResponse[dict],
    summary="批量授予权限",
)
def batch_grant_permissions(
    subject_type: str = Query(...),
    subject_ids: List[int] = Query(...),
    resource_ids: List[int] = Query(...),
    permissions: List[str] = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    """Batch grant permissions to multiple subjects for multiple resources."""
    _validate_grant_input(subject_type, permissions)
    created_count = 0

    for subject_id in subject_ids:
        for resource_id in resource_ids:
            for permission in permissions:
                existing = db.query(OpsResourceGrant).filter_by(
                    subject_type=subject_type,
                    subject_id=subject_id,
                    resource_id=resource_id,
                    permission=permission,
                ).first()

                if not existing:
                    grant = OpsResourceGrant(
                        subject_type=subject_type,
                        subject_id=subject_id,
                        resource_id=resource_id,
                        permission=permission,
                        status="active",
                        granted_by=user.id,
                    )
                    db.add(grant)
                    created_count += 1

    db.commit()

    return ok({
        "message": f"Batch granted permissions",
        "total_grants": created_count,
    })
