"""Server management API - unified Linux SSH and Windows RDP management."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.cloud_resource import CloudResource
from app.models.user import User
from app.schemas.common import ApiResponse, Page, ok
from app.schemas.server_management import (
    CredentialCreateRequest,
    CredentialResponse,
    ServerListResponse,
    SessionCreateRequest,
    SessionResponse,
    SessionListResponse,
    CommandAuditListResponse,
    CommandAuditResponse,
    ServerStatistics,
    SERVER_MANAGEMENT_PERMISSIONS,
)
from app.services.server_management_service import ServerManagementService

router = APIRouter(prefix="/ops", tags=["服务器管理 Server Management"])


def get_server_management_service(db: Session = Depends(get_db)) -> ServerManagementService:
    """Dependency to get server management service."""
    return ServerManagementService(db)


# ============================================================================
# Server List Endpoints
# ============================================================================


@router.get(
    "/unified/servers",
    response_model=ApiResponse[ServerListResponse],
    summary="服务器列表",
)
def list_servers(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "read")),
    service: ServerManagementService = Depends(get_server_management_service),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None, description="实例名称/IP搜索"),
    os_type: Optional[str] = Query(None, description="操作系统: linux, windows"),
    cloud_type: Optional[str] = Query(None, description="云厂商"),
    region: Optional[str] = Query(None, description="地域"),
    status: Optional[str] = Query(None, description="状态: online, offline"),
    environment: Optional[str] = Query(None, description="环境: production, testing"),
    sort_by: str = Query("sync_time", description="排序字段"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
):
    """List all servers with unified interface."""
    result = service.list_servers(
        page=page,
        page_size=page_size,
        keyword=keyword,
        os_type=os_type,
        cloud_type=cloud_type,
        region=region,
        status=status,
        environment=environment,
        sort_by=sort_by,
        order=order,
    )
    return ok(result)


@router.get(
    "/unified/servers/{server_id}",
    response_model=ApiResponse[dict],
    summary="服务器详情",
)
def get_server(
    server_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "read")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get server details."""
    server = service.get_server_detail(server_id)
    return ok(server)


# ============================================================================
# Unified Session Management Endpoints
# ============================================================================


@router.post(
    "/sessions",
    response_model=ApiResponse[SessionResponse],
    summary="创建会话",
)
def create_session(
    request: SessionCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "terminal_connect")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Create a new unified session (SSH or RDP)."""
    session = service.create_session(
        resource_id=request.resource_id,
        credential_id=request.credential_id,
        session_type=request.session_type,
        user_id=user.id,
        terminal_rows=request.terminal_rows,
        terminal_cols=request.terminal_cols,
    )
    return ok(session)


@router.get(
    "/sessions",
    response_model=ApiResponse[SessionListResponse],
    summary="会话列表",
)
def list_sessions(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "session_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
    session_type: Optional[str] = Query(None, description="会话类型: ssh, rdp"),
    status: str = Query("online", description="会话状态: online, offline, suspended"),
    limit: int = Query(20, ge=1, le=100),
):
    """List sessions."""
    result = service.list_sessions(
        session_type=session_type,
        status=status,
        limit=limit,
    )
    return ok(result)


@router.get(
    "/sessions/{session_id}",
    response_model=ApiResponse[SessionResponse],
    summary="获取会话详情",
)
def get_session(
    session_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "session_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get session details."""
    session = service.get_session(session_id)
    return ok(session)


@router.post(
    "/sessions/{session_id}/disconnect",
    response_model=ApiResponse[dict],
    summary="断开会话",
)
def disconnect_session(
    session_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "session_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Disconnect a session."""
    disconnected = service.disconnect_session(session_id)
    return ok({
        "message": "会话已断开" if disconnected else "会话已断开或不存在",
        "already_disconnected": not disconnected,
    })


# ============================================================================
# Unified Command Audit Endpoints
# ============================================================================


@router.get(
    "/commands",
    response_model=ApiResponse[CommandAuditListResponse],
    summary="命令审计日志",
)
def list_command_audits(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "audit_read")),
    service: ServerManagementService = Depends(get_server_management_service),
    resource_id: Optional[int] = Query(None, description="资源ID"),
    session_id: Optional[int] = Query(None, description="会话ID"),
    risk_level: Optional[str] = Query(None, description="风险等级"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List command audit logs."""
    result = service.list_command_audits(
        resource_id=resource_id,
        session_id=session_id,
        risk_level=risk_level,
        limit=limit,
        offset=offset,
    )
    return ok(result)


@router.get(
    "/commands/{command_id}",
    response_model=ApiResponse[CommandAuditResponse],
    summary="获取命令详情",
)
def get_command_audit(
    command_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "audit_read")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get command audit details."""
    command = service.get_command_audit(command_id)
    return ok(command)


# ============================================================================
# Enhanced Credential Management Endpoints
# ============================================================================


@router.post(
    "/unified/credentials",
    response_model=ApiResponse[CredentialResponse],
    summary="创建凭据",
)
def create_credential(
    request: CredentialCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "credential_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Create a new credential with support for custom SSH/RDP ports."""
    credential = service.create_credential(
        resource_id=request.resource_id,
        username=request.username,
        auth_type=request.auth_type,
        password=request.password,
        private_key=request.private_key,
        protocol=request.protocol,
        ssh_port=request.ssh_port,
        rdp_port=request.rdp_port,
        domain=request.domain,
        remark=request.remark or "",
    )
    return ok(credential)


@router.get(
    "/unified/credentials/{credential_id}",
    response_model=ApiResponse[CredentialResponse],
    summary="获取凭据详情",
)
def get_credential(
    credential_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "credential_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get credential details."""
    credential = service.get_credential(credential_id)
    return ok(credential)


@router.put(
    "/unified/credentials/{credential_id}",
    response_model=ApiResponse[CredentialResponse],
    summary="更新凭据",
)
def update_credential(
    credential_id: int,
    request: CredentialCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "credential_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Update a credential with support for custom ports."""
    credential = service.update_credential(
        credential_id=credential_id,
        username=request.username,
        auth_type=request.auth_type,
        password=request.password,
        private_key=request.private_key,
        protocol=request.protocol,
        ssh_port=request.ssh_port,
        rdp_port=request.rdp_port,
        domain=request.domain,
        remark=request.remark or "",
    )
    return ok(credential)


@router.delete(
    "/unified/credentials/{credential_id}",
    response_model=ApiResponse[dict],
    summary="删除凭据",
)
def delete_credential(
    credential_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "credential_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Delete a credential."""
    service.delete_credential(credential_id)
    return ok({"message": "Credential deleted"})


# ============================================================================
# Statistics Endpoints
# ============================================================================


@router.get(
    "/unified/statistics",
    response_model=ApiResponse[ServerStatistics],
    summary="运维统计",
)
def get_statistics(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "read")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get server management statistics."""
    stats = service.get_statistics()
    return ok(stats)


# ============================================================================
# Permission Endpoints
# ============================================================================


@router.get(
    "/unified/permissions",
    response_model=ApiResponse[list],
    summary="权限节点",
)
def get_permissions(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ops", "read")),
):
    """Get available permission nodes for server management."""
    return ok([p.dict() for p in SERVER_MANAGEMENT_PERMISSIONS])
