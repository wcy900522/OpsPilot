"""Windows system management API endpoints."""
from __future__ import annotations

from typing import Optional
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
from app.core.config import settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse, ok
from app.schemas.operations import (
    WindowsManagementCreate,
    WindowsManagementResponse,
    WindowsCommandExecutionRequest,
    WindowsCommandExecutionResult,
    WindowsServiceAction,
    WindowsServiceStatus,
    WindowsFileOperation,
    WindowsFileOperationResult,
)
from app.services.windows_management_service import WindowsManagementService
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/windows", tags=["Windows系统管理"])


def _record_windows_action(
    request: Request,
    *,
    entity: str,
    resource_id: int,
    after: dict,
) -> None:
    """Attach a safe external-action outcome without command or path content."""
    record_audit_change(
        request, entity=entity, entity_id=resource_id, before=None,
        after={"resource_id": resource_id, **after},
    )


def get_windows_service(db: Session = Depends(get_db)) -> WindowsManagementService:
    """Dependency to get Windows management service."""
    return WindowsManagementService(db)


# ============================================================================
# Windows Management Configuration Endpoints
# ============================================================================


@router.post(
    "/management",
    response_model=ApiResponse[WindowsManagementResponse],
    summary="创建Windows管理配置",
)
def create_windows_management(
    request: WindowsManagementCreate,
    http_request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, request.resource_id, "terminal")
    management = service.create_windows_management(
        resource_id=request.resource_id,
        credential_id=request.credential_id,
        management_type=request.management_type,
        winrm_port=request.winrm_port,
        rdp_port=request.rdp_port,
        enable_encryption=request.enable_encryption,
        auth_method=request.auth_method,
        kerberos_realm=request.kerberos_realm,
        certificate_thumbprint=request.certificate_thumbprint,
    )
    _record_windows_action(
        http_request, entity="windows_management", resource_id=request.resource_id,
        after={
            "id": management.id, "management_type": management.management_type,
            "winrm_port": management.winrm_port, "rdp_port": management.rdp_port,
            "enable_encryption": management.enable_encryption, "auth_method": management.auth_method,
            "certificate_configured": bool(management.certificate_thumbprint),
        },
    )
    return ok(management)


@router.get(
    "/management/{resource_id}",
    response_model=ApiResponse[WindowsManagementResponse],
    summary="获取Windows管理配置",
)
def get_windows_management(
    resource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "view")
    management = service.get_windows_management(resource_id)
    return ok(management)


@router.post(
    "/management/{resource_id}/test-connection",
    response_model=ApiResponse[dict],
    summary="测试Windows连接",
)
def test_windows_connection(
    resource_id: int,
    http_request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "terminal")
    result = service.test_connection(resource_id)
    _record_windows_action(
        http_request, entity="windows_connection_test", resource_id=resource_id,
        after={
            "success": bool(result.get("success")), "protocol": result.get("protocol"),
            "port": result.get("port"),
        },
    )
    return ok(result)


# ============================================================================
# Windows Command Execution Endpoints
# ============================================================================


@router.post(
    "/command/execute",
    response_model=ApiResponse[WindowsCommandExecutionResult],
    summary="执行Windows命令",
)
def execute_windows_command(
    request: WindowsCommandExecutionRequest,
    http_request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, request.resource_id, "terminal")
    result = service.execute_command(
        resource_id=request.resource_id,
        command=request.command,
        timeout_seconds=request.timeout_seconds,
        user_id=user.id,
    )
    _record_windows_action(
        http_request, entity="windows_command_action", resource_id=request.resource_id,
        after={
            "success": bool(result.get("success")), "exit_code": result.get("exit_code"),
            "execution_time_ms": result.get("execution_time_ms"),
        },
    )
    return ok(result)


@router.get(
    "/command/audit",
    response_model=ApiResponse[list[dict]],
    summary="命令执行审计日志",
)
def get_command_audit_logs(
    resource_id: int = Query(...),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "audit")
    logs = service.get_command_audit_logs(resource_id, limit=limit, offset=offset)
    return ok(logs)


# ============================================================================
# Windows Service Management Endpoints
# ============================================================================


@router.post(
    "/service/action",
    response_model=ApiResponse[WindowsServiceStatus],
    summary="执行Windows服务操作",
)
def execute_service_action(
    request: WindowsServiceAction,
    resource_id: int = Query(...),
    http_request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "terminal")
    result = service.execute_service_action(
        resource_id=resource_id,
        service_name=request.service_name,
        action=request.action,
        user_id=user.id,
    )
    _record_windows_action(
        http_request, entity="windows_service_action", resource_id=resource_id,
        after={"action": request.action, "state": result.get("state")},
    )
    return ok(result)


@router.get(
    "/service/list",
    response_model=ApiResponse[list[WindowsServiceStatus]],
    summary="获取Windows服务列表",
)
def get_services(
    resource_id: int = Query(...),
    filter_name: Optional[str] = Query(None, description="服务名称过滤"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "terminal")
    services = service.get_services(resource_id, filter_name=filter_name)
    return ok(services)


@router.get(
    "/service/audit",
    response_model=ApiResponse[list[dict]],
    summary="服务操作审计日志",
)
def get_service_audit_logs(
    resource_id: int = Query(...),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "audit")
    logs = service.get_service_audit_logs(resource_id, limit=limit, offset=offset)
    return ok(logs)


# ============================================================================
# Windows File Management Endpoints
# ============================================================================


@router.post(
    "/file/operation",
    response_model=ApiResponse[WindowsFileOperationResult],
    summary="执行Windows文件操作",
)
def execute_file_operation(
    request: WindowsFileOperation,
    resource_id: int = Query(...),
    http_request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "file")
    result = service.execute_file_operation(
        resource_id=resource_id,
        operation=request.operation,
        file_path=request.file_path,
        target_path=request.target_path,
        user_id=user.id,
    )
    _record_windows_action(
        http_request, entity="windows_file_action", resource_id=resource_id,
        after={"operation": request.operation, "success": bool(result.get("success"))},
    )
    return ok(result)


@router.get(
    "/file/audit",
    response_model=ApiResponse[list[dict]],
    summary="文件操作审计日志",
)
def get_file_audit_logs(
    resource_id: int = Query(...),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "audit_read")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "audit")
    logs = service.get_file_audit_logs(resource_id, limit=limit, offset=offset)
    return ok(logs)


@router.get(
    "/rdp/{resource_id}",
    response_model=ApiResponse[dict],
    summary="获取RDP连接信息",
)
def get_rdp_connection(
    resource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "terminal")
    data = service.get_rdp_connection(resource_id)
    info = {k: v for k, v in data.items() if k != "rdp"}
    base = settings.rdp_gateway_base_url.rstrip("/")
    target = settings.rdp_gateway_connections.get(resource_id)
    url = urlsplit(base)
    info["browser_url"] = None
    if target and url.scheme == "https" and url.hostname and not (url.username or url.password or url.query or url.fragment):
        info["browser_url"] = f"{base}/#/client/{quote(target, safe='')}"
    return ok(info)


@router.get(
    "/rdp/{resource_id}/file",
    summary="下载RDP连接文件",
)
def download_rdp_file(
    resource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "terminal")
    data = service.get_rdp_connection(resource_id)
    filename = data["filename"].replace('"', "")
    return Response(
        content=data["rdp"],
        media_type="application/x-rdp",
        headers={"Content-Disposition": f"attachment; filename=desktop.rdp; filename*=UTF-8''{quote(filename, safe='')}"},
    )
