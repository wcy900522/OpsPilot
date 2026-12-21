"""Operations center API endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.audit_change import record_audit_change
from app.database.session import get_db
from app.models.operations import OpsHostCredential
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


def _audit_credential_snapshot(credential: OpsHostCredential) -> dict:
    """Return credential metadata suitable for an immutable audit trail.

    A host credential is intentionally more restrictive than an ordinary
    configuration object: its value, encrypted value and free-form remark can
    all contain secrets.  Retain only the fields needed to establish which
    host identity and connection method changed.
    """
    return {
        "id": credential.id,
        "resource_id": credential.resource_id,
        "username": credential.username,
        "auth_type": credential.auth_type,
        "protocol": credential.protocol,
        "domain": credential.domain,
        "port": credential.port,
        "ssh_port": credential.ssh_port,
        "rdp_port": credential.rdp_port,
        "status": credential.status,
        "password_configured": bool(credential.password_encrypted),
        "private_key_configured": bool(credential.private_key_encrypted),
    }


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
    body: HostCredentialCreate,
    resource_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
    request: Request = None,
):
    target_resource_id = resource_id or body.resource_id
    if not target_resource_id:
        from app.core.exceptions import AppException
        raise AppException("resource_id is required", status_code=422)
    # Managing a host's credentials is an admin-level action on that resource.
    RBACService.require_resource_access(db, user, target_resource_id, "admin")

    credential = service.create_credential(
        resource_id=target_resource_id,
        username=body.username,
        auth_type=body.auth_type,
        password=body.password,
        private_key=body.private_key,
        protocol=body.protocol,
        domain=body.domain,
        port=body.port,
        winrm_https=body.winrm_https,
        remark=body.remark,
    )
    stored = db.get(OpsHostCredential, credential.id)
    if stored:
        record_audit_change(
            request,
            entity="ops_host_credential",
            entity_id=stored.id,
            before=None,
            after=_audit_credential_snapshot(stored),
        )
    return ok(credential)


@router.get(
    "/credentials",
    response_model=ApiResponse[Page[HostCredentialResponse]],
    summary="凭据列表",
)
def list_credentials(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    resource_id: Optional[int] = Query(None),
    keyword: Optional[str] = Query(None, description="搜索用户名"),
    status: Optional[str] = Query(None, description="凭据状态"),
):
    if resource_id is not None:
        RBACService.require_resource_access(db, user, resource_id, "view")
        resource_ids: set[int] | None = {resource_id}
    else:
        resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    result = service.list_credentials(
        page=page,
        page_size=page_size,
        resource_id=resource_id,
        resource_ids=resource_ids,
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
    body: HostCredentialUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: OperationsService = Depends(get_operations_service),
    request: Request = None,
):
    _require_credential_access(db, user, credential_id, "admin")
    existing = db.get(OpsHostCredential, credential_id)
    # _require_credential_access above has already established existence.
    before = _audit_credential_snapshot(existing)
    credential = service.update_credential(
        credential_id=credential_id,
        username=body.username,
        auth_type=body.auth_type,
        protocol=body.protocol,
        domain=body.domain,
        port=body.port,
        ssh_port=body.ssh_port,
        winrm_https=body.winrm_https,
        rdp_port=body.rdp_port,
        password=body.password,
        private_key=body.private_key,
        remark=body.remark,
    )
    stored = db.get(OpsHostCredential, credential_id)
    if stored:
        record_audit_change(
            request,
            entity="ops_host_credential",
            entity_id=stored.id,
            before=before,
            after=_audit_credential_snapshot(stored),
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
    request: Request = None,
):
    _require_credential_access(db, user, credential_id, "admin")
    existing = db.get(OpsHostCredential, credential_id)
    before = _audit_credential_snapshot(existing)
    service.delete_credential(credential_id)
    record_audit_change(
        request,
        entity="ops_host_credential",
        entity_id=credential_id,
        before=before,
        after={"deleted": True},
    )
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
    request: Request = None,
):
    credential = db.get(OpsHostCredential, credential_id)
    _require_credential_access(db, user, credential_id, "admin")
    if credential.protocol in {"rdp", "winrm"}:
        if not RBACService.check_permission(db, user.id, "ops", "windows_manage"):
            from app.core.exceptions import PermissionDeniedError
            raise PermissionDeniedError("缺少 Windows 管理权限")
    result = service.test_connection(credential_id)
    record_audit_change(
        request,
        entity="ops_host_credential_connection_test",
        entity_id=credential_id,
        before=None,
        after={
            "resource_id": credential.resource_id if credential else None,
            "connection_tested": True,
            "success": bool(result.get("success")),
        },
    )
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
    user: User = Depends(require_permission("ops", "read")),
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
    resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    result = service.list_resources(
        page=page,
        page_size=page_size,
        resource_ids=resource_ids,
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
    user: User = Depends(require_permission("ops", "read")),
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
    resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    result = service.list_resources(
        page=page,
        page_size=page_size,
        resource_ids=resource_ids,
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
    user: User = Depends(require_permission("ops", "read")),
    service: OperationsService = Depends(get_operations_service),
):
    resource_ids = RBACService.accessible_resource_ids(db, user, "view")
    return ok(service.get_server_statistics(resource_ids=resource_ids))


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
