"""Windows system management API endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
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
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "windows_manage")),
    service: WindowsManagementService = Depends(get_windows_service),
):
    RBACService.require_resource_access(db, user, resource_id, "terminal")
    result = service.test_connection(resource_id)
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
    return ok({k: v for k, v in data.items() if k != "rdp"})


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
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
