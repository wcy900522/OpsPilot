"""Operations center API endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse, Page, ok
from app.schemas.operations import (
    HostCredentialCreate,
    HostCredentialResponse,
    HostCredentialTestResult,
    HostCredentialUpdate,
    ResourceCredentialsListItem,
    ResourceSessionListItem,
    ServerResourceDetail,
    ServerResourceListItem,
)
from app.services.credential_encryption import CredentialEncryptionService
from app.services.operations_service import OperationsService
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


def get_operations_service(db: Session = Depends(get_db)) -> OperationsService:
    """Dependency to get operations service with encryption."""
    encryption_service = CredentialEncryptionService()
    return OperationsService(db, encryption_service)


def _require_credential_access(
    db: Session, user: User, credential_id: int, permission: str
) -> None:
    """Resolve a credential's owning resource and enforce a per-resource grant.

    Credential endpoints are keyed by ``credential_id``; object-level
    authorization is expressed against the resource the credential belongs to,
    so a coarse ops:credential_manage permission cannot be abused to manage
    credentials of arbitrary hosts.
    """
    from app.models.operations import OpsHostCredential
    from app.core.exceptions import AppException

    credential = db.query(OpsHostCredential).filter_by(id=credential_id).first()
    if not credential:
        raise AppException("凭据不存在", status_code=404)
    RBACService.require_resource_access(db, user, credential.resource_id, permission)


# ============================================================================
# Host Credentials Endpoints
# ============================================================================


@router.post(
    "/credentials",
    response_model=ApiResponse[HostCredentialResponse],
    summary="创建主机凭据",
)
def create_credential(
    request: HostCredentialCreate,
    resource_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
):
    target_resource_id = resource_id or request.resource_id
    if not target_resource_id:
        from app.core.exceptions import AppException
        raise AppException("resource_id is required", status_code=422)
    # Managing a host's credentials is an admin-level action on that resource.
    RBACService.require_resource_access(db, user, target_resource_id, "admin")

    credential = service.create_credential(
        resource_id=target_resource_id,
        username=request.username,
        auth_type=request.auth_type,
        password=request.password,
        private_key=request.private_key,
        protocol=request.protocol,
        domain=request.domain,
        port=request.port,
        remark=request.remark,
    )
    return ok(credential)


@router.get(
    "/credentials",
    response_model=ApiResponse[Page[HostCredentialResponse]],
    summary="凭据列表",
)
def list_credentials(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    resource_id: Optional[int] = Query(None),
    keyword: Optional[str] = Query(None, description="搜索用户名"),
    status: Optional[str] = Query(None, description="凭据状态"),
):
    result = service.list_credentials(
        page=page,
        page_size=page_size,
        resource_id=resource_id,
        keyword=keyword,
        status=status,
    )
    return ok(result)


@router.get(
    "/credentials/{credential_id}",
    response_model=ApiResponse[HostCredentialResponse],
    summary="凭据详情",
)
def get_credential(
    credential_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
):
    _require_credential_access(db, user, credential_id, "view")
    credential = service.get_credential(credential_id)
    return ok(credential)


@router.put(
    "/credentials/{credential_id}",
    response_model=ApiResponse[HostCredentialResponse],
    summary="更新凭据",
)
def update_credential(
    credential_id: int,
    request: HostCredentialUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
):
    _require_credential_access(db, user, credential_id, "admin")
    credential = service.update_credential(
        credential_id=credential_id,
        username=request.username,
        auth_type=request.auth_type,
        protocol=request.protocol,
        domain=request.domain,
        port=request.port,
        ssh_port=request.ssh_port,
        rdp_port=request.rdp_port,
        password=request.password,
        private_key=request.private_key,
        remark=request.remark,
    )
    return ok(credential)


@router.delete(
    "/credentials/{credential_id}",
    response_model=ApiResponse[dict],
    summary="删除凭据",
)
def delete_credential(
    credential_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
):
    _require_credential_access(db, user, credential_id, "admin")
    service.delete_credential(credential_id)
    return ok({})


@router.post(
    "/credentials/{credential_id}/test-connection",
    response_model=ApiResponse[HostCredentialTestResult],
    summary="测试连接",
)
def test_connection(
    credential_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
):
    _require_credential_access(db, user, credential_id, "admin")
    result = service.test_connection(credential_id)
    return ok(HostCredentialTestResult(**result))


# ============================================================================
# Server Resources Endpoints
# ============================================================================


@router.get(
    "/resources",
    response_model=ApiResponse[Page[ServerResourceListItem]],
    summary="资源列表",
)
def list_resources(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "read")),
    service: OperationsService = Depends(get_operations_service),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="实例名称/ID/IP搜索"),
    cloud_type: Optional[str] = Query(None),
    cloud: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    os_type: Optional[str] = Query(None),
    region: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    sort_by: str = Query("sync_time"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
):
    cloud_type = cloud_type or cloud
    result = service.list_resources(
        page=page,
        page_size=page_size,
        keyword=keyword,
        cloud_type=cloud_type,
        resource_type=resource_type,
        os_type=os_type,
        region=region,
        status=status,
        sort_by=sort_by,
        order=order,
    )
    return ok(result)


@router.get(
    "/servers",
    response_model=ApiResponse[Page[ServerResourceListItem]],
    summary="服务器列表兼容接口",
)
def list_servers_compat(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "read")),
    service: OperationsService = Depends(get_operations_service),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="实例名称/ID/IP搜索"),
    os_type: Optional[str] = Query(None),
    cloud_type: Optional[str] = Query(None),
    region: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    sort_by: str = Query("sync_time"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
):
    result = service.list_resources(
        page=page,
        page_size=page_size,
        keyword=keyword,
        cloud_type=cloud_type,
        region=region,
        status=status,
        sort_by=sort_by,
        order=order,
    )
    if os_type:
        result.items = [
            item for item in result.items
            if (item.os_type or "linux").lower() == os_type.lower()
        ]
        result.total = len(result.items)
        result.pages = 1 if result.total else 0
    return ok(result)


@router.get(
    "/statistics",
    response_model=ApiResponse[dict],
    summary="服务器统计兼容接口",
)
def get_server_statistics_compat(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "read")),
    service: OperationsService = Depends(get_operations_service),
):
    return ok(service.get_server_statistics())


@router.get(
    "/resources/{resource_id}",
    response_model=ApiResponse[ServerResourceDetail],
    summary="资源详情",
)
def get_resource(
    resource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "read")),
    service: OperationsService = Depends(get_operations_service),
):
    RBACService.require_resource_access(db, user, resource_id, "view")
    resource = service.get_resource_detail(resource_id)
    return ok(resource)


@router.get(
    "/resources/{resource_id}/credentials",
    response_model=ApiResponse[list[ResourceCredentialsListItem]],
    summary="资源凭据列表",
)
def get_resource_credentials(
    resource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
):
    RBACService.require_resource_access(db, user, resource_id, "view")
    credentials = service.get_resource_credentials(resource_id)
    return ok(credentials)


@router.get(
    "/resources/{resource_id}/sessions",
    response_model=ApiResponse[list[ResourceSessionListItem]],
    summary="资源在线会话",
)
def get_resource_sessions(
    resource_id: int,
    status: str = Query("online", description="会话状态"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "session_manage")),
    service: OperationsService = Depends(get_operations_service),
):
    RBACService.require_resource_access(db, user, resource_id, "view")
    sessions = service.get_resource_sessions(resource_id, status=status)
    return ok(sessions)
