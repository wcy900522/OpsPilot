"""Permission management API endpoints."""
from __future__ import annotations

import logging
from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import String, desc, func, select, and_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.models.user import User
from app.models.role import Role
from app.models.operations import OpsResourceGrant
from app.models.cloud_resource import CloudResource
from app.schemas.common import ApiResponse, Page, ok
from app.core.exceptions import AppException, PermissionDeniedError
from app.core.audit_change import record_audit_change
from app.services import auth_security_service
from app.services.rbac_service import RBACService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])

# Grants are the access-control data plane itself; only administrators may read
# or mutate them, and only this vocabulary of permissions is accepted.
ALLOWED_SUBJECT_TYPES = {"user", "role"}
ALLOWED_PERMISSIONS = {"view", "terminal", "file", "audit", "execute", "admin"}
# Operation-log rows are deliberately capped at 8 KiB.  Accept only a batch
# whose complete, allowlisted grant trail fits below that cap; silently keeping
# the first N items creates an authorization change that cannot be fully
# reconstructed during an incident.  The limit is intentionally below the
# middleware's 50-list-item sanitizer cap to leave room for request metadata.
MAX_COMPLETE_BATCH_GRANTS = 45


def _validate_grant_input(subject_type: str, permissions: List[str]) -> None:
    if subject_type not in ALLOWED_SUBJECT_TYPES:
        raise AppException("subject_type 非法（仅 user/role）", status_code=400)
    invalid = [p for p in permissions if p not in ALLOWED_PERMISSIONS]
    if invalid:
        raise AppException(f"权限取值非法: {', '.join(invalid)}", status_code=400)


def _audit_grant_snapshot(grant: OpsResourceGrant) -> dict:
    return {
        "id": grant.id,
        "subject_type": grant.subject_type,
        "subject_id": grant.subject_id,
        "resource_id": grant.resource_id,
        "permission": grant.permission,
        "status": grant.status,
        "granted_by": grant.granted_by,
    }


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
    filters = []
    if keyword:
        filters.append(OpsResourceGrant.subject_id.cast(String).ilike(f"%{keyword}%"))
    if subject_type:
        filters.append(OpsResourceGrant.subject_type == subject_type)
    if status:
        filters.append(OpsResourceGrant.status == status)

    query = select(OpsResourceGrant).where(*filters)
    count_query = select(func.count()).select_from(OpsResourceGrant).where(*filters)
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
    request: Request,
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
    before = []
    for permission in permissions:
        # 检查是否已存在
        existing = db.query(OpsResourceGrant).filter_by(
            subject_type=subject_type,
            subject_id=subject_id,
            resource_id=resource_id,
            permission=permission,
        ).first()

        if existing:
            before.append(_audit_grant_snapshot(existing))
        else:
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
    after = before + [_audit_grant_snapshot(grant) for grant in created_grants]
    record_audit_change(
        request,
        entity="ops_resource_grant",
        entity_id=f"{subject_type}:{subject_id}:{resource_id}",
        before={"grants": before},
        after={"grants": after},
    )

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
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    """Revoke a permission grant."""
    grant = db.query(OpsResourceGrant).filter_by(id=grant_id).first()
    if not grant:
        raise AppException("Permission not found", status_code=404)
    before = _audit_grant_snapshot(grant)

    if grant.subject_type == "user":
        auth_security_service.revoke_user_tokens(grant.subject_id)
    elif grant.subject_type == "role":
        role = db.get(Role, grant.subject_id)
        if role is not None:
            RBACService.revoke_role_tokens(db, role.code)
    db.delete(grant)
    db.commit()
    record_audit_change(
        request, entity="ops_resource_grant", entity_id=grant_id, before=before, after={"deleted": True}
    )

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
    request: Request,
    subject_type: str = Query(...),
    subject_ids: List[int] = Query(...),
    resource_ids: List[int] = Query(...),
    permissions: List[str] = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    """Batch grant permissions to multiple subjects for multiple resources."""
    _validate_grant_input(subject_type, permissions)
    # De-duplicate input before querying so repeated query parameters cannot
    # multiply work or audit rows.
    subject_ids = sorted(set(subject_ids))
    resource_ids = sorted(set(resource_ids))
    permissions = sorted(set(permissions))
    requested_count = len(subject_ids) * len(resource_ids) * len(permissions)
    if not requested_count:
        raise AppException("批量授权至少需要一个主体、资源和权限", status_code=422)
    if requested_count > MAX_COMPLETE_BATCH_GRANTS:
        raise AppException(
            f"单次批量授权最多允许 {MAX_COMPLETE_BATCH_GRANTS} 项；请拆分后重试",
            status_code=422,
        )

    # Reject dangling grants before making any changes.  The old per-item
    # lookup did neither this validation nor a bounded batch read.
    existing_resource_ids = set(db.scalars(
        select(CloudResource.id).where(CloudResource.id.in_(resource_ids))
    ).all())
    missing_resource_ids = set(resource_ids) - existing_resource_ids
    if missing_resource_ids:
        raise AppException("Resource not found", status_code=404)

    existing = db.execute(
        select(
            OpsResourceGrant.subject_id,
            OpsResourceGrant.resource_id,
            OpsResourceGrant.permission,
        ).where(
            OpsResourceGrant.subject_type == subject_type,
            OpsResourceGrant.subject_id.in_(subject_ids),
            OpsResourceGrant.resource_id.in_(resource_ids),
            OpsResourceGrant.permission.in_(permissions),
        )
    ).all()
    existing_keys = {(row.subject_id, row.resource_id, row.permission) for row in existing}
    created_count = 0
    created_grants = []

    for subject_id in subject_ids:
        for resource_id in resource_ids:
            for permission in permissions:
                if (subject_id, resource_id, permission) not in existing_keys:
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
                    created_count += 1

    # Assign IDs while the objects are still live. Building snapshots after a
    # commit expires each object and creates one extra SELECT per new grant.
    db.flush()
    created_snapshots = [_audit_grant_snapshot(grant) for grant in created_grants]
    db.commit()
    record_audit_change(
        request,
        entity="ops_resource_grant_batch",
        entity_id=subject_type,
        before={"grants": []},
        after={
            "created_count": created_count,
            # Every accepted item is retained.  The route rejects a larger
            # requested matrix before any database mutation, so this flag is a
            # verifiable invariant rather than a best-effort hint.
            "grants": created_snapshots,
            "grants_truncated": False,
        },
    )

    return ok({
        "message": f"Batch granted permissions",
        "total_grants": created_count,
    })
