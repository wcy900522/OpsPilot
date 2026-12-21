"""Server management API - unified Linux SSH and Windows RDP management."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, desc, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
from app.core.exceptions import AppException
from app.database.session import get_db
from app.models.cloud_resource import CloudResource
from app.models.operations import OpsCommandAuditUnified, OpsHostCredential, OpsSessionUnified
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
from app.services.rbac_service import RBACService

router = APIRouter(prefix="/ops", tags=["服务器管理 Server Management"])


def _audit_credential_snapshot(credential: OpsHostCredential) -> dict:
    """Allowlist credential identity and connection metadata for audits.

    Credential values, encrypted values and remarks are deliberately omitted:
    each can carry a secret even when it is not named like one.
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


def _credential_with_access(
    db: Session, user: User, credential_id: int, permission: str
) -> OpsHostCredential:
    credential = db.get(OpsHostCredential, credential_id)
    if not credential:
        raise AppException("凭据不存在", status_code=404)
    RBACService.require_resource_access(db, user, credential.resource_id, permission)
    return credential


def _audit_session_snapshot(session: OpsSessionUnified) -> dict:
    """Allowlist session lifecycle fields without recording terminal content."""
    return {
        "id": session.id,
        "session_id": session.session_id,
        "user_id": session.user_id,
        "resource_id": session.resource_id,
        "credential_id": session.credential_id,
        "session_type": session.session_type,
        "protocol": session.protocol,
        "status": session.status,
        "duration_seconds": session.duration_seconds,
    }


def _session_with_access(
    db: Session, user: User, session_id: str, permission: str
) -> OpsSessionUnified:
    session = db.scalar(select(OpsSessionUnified).where(OpsSessionUnified.session_id == session_id))
    if not session:
        raise AppException("会话不存在或已清理", status_code=404)
    RBACService.require_resource_access(db, user, session.resource_id, permission)
    return session


def _command_audit_with_access(
    db: Session, user: User, command_id: int
) -> OpsCommandAuditUnified:
    command = db.get(OpsCommandAuditUnified, command_id)
    if not command:
        raise AppException("命令审计不存在", status_code=404)
    RBACService.require_resource_access(db, user, command.resource_id, "audit")
    return command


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
    user: User = Depends(require_permission("ops", "read")),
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
    resource_ids = RBACService.accessible_resource_ids(db, user, "view")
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
        resource_ids=resource_ids,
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
    user: User = Depends(require_permission("ops", "read")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get server details."""
    RBACService.require_resource_access(db, user, server_id, "view")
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
    body: SessionCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "terminal_connect")),
    service: ServerManagementService = Depends(get_server_management_service),
    request: Request = None,
):
    """Create a new unified session (SSH or RDP)."""
    RBACService.require_resource_access(db, user, body.resource_id, "terminal")
    session = service.create_session(
        resource_id=body.resource_id,
        credential_id=body.credential_id,
        session_type=body.session_type,
        user_id=user.id,
        terminal_rows=body.terminal_rows,
        terminal_cols=body.terminal_cols,
    )
    stored = db.scalar(select(OpsSessionUnified).where(OpsSessionUnified.session_id == session.session_id))
    if stored:
        record_audit_change(
            request,
            entity="ops_session",
            entity_id=stored.id,
            before=None,
            after=_audit_session_snapshot(stored),
        )
    return ok(session)


@router.get(
    "/sessions",
    response_model=ApiResponse[SessionListResponse],
    summary="会话列表",
)
def list_sessions(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "session_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
    session_type: Optional[str] = Query(None, description="会话类型: ssh, rdp"),
    status: str = Query("online", description="会话状态: online, offline, suspended"),
    limit: int = Query(20, ge=1, le=100),
):
    """List sessions."""
    resource_ids = RBACService.accessible_resource_ids(db, user, "terminal")
    result = service.list_sessions(
        session_type=session_type,
        status=status,
        limit=limit,
        resource_ids=resource_ids,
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
    user: User = Depends(require_permission("ops", "session_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get session details."""
    _session_with_access(db, user, session_id, "terminal")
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
    user: User = Depends(require_permission("ops", "session_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
    request: Request = None,
):
    """Disconnect a session."""
    before = _audit_session_snapshot(_session_with_access(db, user, session_id, "terminal"))
    disconnected = service.disconnect_session(session_id)
    stored = db.scalar(select(OpsSessionUnified).where(OpsSessionUnified.session_id == session_id))
    if disconnected and stored:
        record_audit_change(
            request,
            entity="ops_session",
            entity_id=stored.id,
            before=before,
            after=_audit_session_snapshot(stored),
        )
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
    user: User = Depends(require_permission("ops", "audit_read")),
    service: ServerManagementService = Depends(get_server_management_service),
    resource_id: Optional[int] = Query(None, description="资源ID"),
    session_id: Optional[int] = Query(None, description="会话ID"),
    risk_level: Optional[str] = Query(None, description="风险等级"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List command audit logs."""
    if resource_id is not None:
        RBACService.require_resource_access(db, user, resource_id, "audit")
    resource_ids = RBACService.accessible_resource_ids(db, user, "audit")
    result = service.list_command_audits(
        resource_id=resource_id,
        session_id=session_id,
        risk_level=risk_level,
        limit=limit,
        offset=offset,
        resource_ids=resource_ids,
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
    user: User = Depends(require_permission("ops", "audit_read")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get command audit details."""
    _command_audit_with_access(db, user, command_id)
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
    body: CredentialCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
    request: Request = None,
):
    """Create a new credential with support for custom SSH/RDP ports."""
    RBACService.require_resource_access(db, user, body.resource_id, "admin")
    credential = service.create_credential(
        resource_id=body.resource_id,
        username=body.username,
        auth_type=body.auth_type,
        password=body.password,
        private_key=body.private_key,
        protocol=body.protocol,
        ssh_port=body.ssh_port,
        rdp_port=body.rdp_port,
        winrm_port=body.winrm_port,
        winrm_https=body.winrm_https,
        domain=body.domain,
        remark=body.remark or "",
    )
    stored = db.get(OpsHostCredential, credential["id"])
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
    "/unified/credentials/{credential_id}",
    response_model=ApiResponse[CredentialResponse],
    summary="获取凭据详情",
)
def get_credential(
    credential_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get credential details."""
    _credential_with_access(db, user, credential_id, "view")
    credential = service.get_credential(credential_id)
    return ok(credential)


@router.put(
    "/unified/credentials/{credential_id}",
    response_model=ApiResponse[CredentialResponse],
    summary="更新凭据",
)
def update_credential(
    credential_id: int,
    body: CredentialCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
    request: Request = None,
):
    """Update a credential with support for custom ports."""
    before = _audit_credential_snapshot(_credential_with_access(db, user, credential_id, "admin"))
    credential = service.update_credential(
        credential_id=credential_id,
        username=body.username,
        auth_type=body.auth_type,
        password=body.password,
        private_key=body.private_key,
        protocol=body.protocol if "protocol" in body.model_fields_set else None,
        ssh_port=body.ssh_port if "ssh_port" in body.model_fields_set else None,
        rdp_port=body.rdp_port if "rdp_port" in body.model_fields_set else None,
        winrm_port=body.winrm_port,
        winrm_https=body.winrm_https,
        domain=body.domain,
        remark=body.remark or "",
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
    "/unified/credentials/{credential_id}",
    response_model=ApiResponse[dict],
    summary="删除凭据",
)
def delete_credential(
    credential_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "credential_manage")),
    service: ServerManagementService = Depends(get_server_management_service),
    request: Request = None,
):
    """Delete a credential."""
    before = _audit_credential_snapshot(_credential_with_access(db, user, credential_id, "admin"))
    service.delete_credential(credential_id)
    record_audit_change(
        request,
        entity="ops_host_credential",
        entity_id=credential_id,
        before=before,
        after={"deleted": True},
    )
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
    user: User = Depends(require_permission("ops", "read")),
    service: ServerManagementService = Depends(get_server_management_service),
):
    """Get server management statistics."""
    stats = service.get_statistics(
        resource_ids=RBACService.accessible_resource_ids(db, user, "view"),
        session_resource_ids=RBACService.accessible_resource_ids(db, user, "terminal"),
        audit_resource_ids=RBACService.accessible_resource_ids(db, user, "audit"),
    )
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
