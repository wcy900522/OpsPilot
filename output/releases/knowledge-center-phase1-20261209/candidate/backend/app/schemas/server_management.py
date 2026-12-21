"""Schemas for unified server management."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ============================================================================
# Server List and Info Schemas
# ============================================================================


class ServerInfoBase(BaseModel):
    """Base server info model."""

    instance_id: str = Field(..., description="Instance ID from CMDB")
    instance_name: str = Field(..., description="Instance name")
    cloud_type: str = Field(..., description="Cloud provider")
    os_type: str = Field(..., description="Operating system: linux or windows")
    region: Optional[str] = None
    zone: Optional[str] = None
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None


class ServerInfoResponse(ServerInfoBase):
    """Server info response."""

    id: int
    status: Optional[str] = None
    environment: Optional[str] = None
    sync_time: datetime

    class Config:
        from_attributes = True


class ServerListResponse(BaseModel):
    """Server list response."""

    items: list[ServerInfoResponse]
    total: int
    page: int
    page_size: int


# ============================================================================
# Unified Session Schemas
# ============================================================================


class SessionCreateRequest(BaseModel):
    """Create a unified session."""

    resource_id: int = Field(..., description="Server resource ID")
    credential_id: int = Field(..., description="Credential ID")
    session_type: str = Field(..., description="Session type: ssh or rdp")
    terminal_rows: Optional[int] = Field(None, description="Terminal rows for SSH")
    terminal_cols: Optional[int] = Field(None, description="Terminal cols for SSH")


class SessionResponse(BaseModel):
    """Session info response."""

    id: int
    session_id: str
    user_id: Optional[int] = None
    resource_id: int
    session_type: str
    protocol: str
    status: str
    client_ip: Optional[str] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_seconds: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SessionListResponse(BaseModel):
    """Session list response."""

    items: list[SessionResponse]
    total: int
    active_count: int


# ============================================================================
# Unified Command Audit Schemas
# ============================================================================


class CommandAuditResponse(BaseModel):
    """Command audit info response."""

    id: int
    session_id: Optional[int] = None
    user_id: Optional[int] = None
    resource_id: int
    command_type: str
    command: str
    result: Optional[str] = None
    exit_code: Optional[int] = None
    client_ip: Optional[str] = None
    execution_time_ms: Optional[int] = None
    risk_level: str
    risk_reason: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class CommandAuditListResponse(BaseModel):
    """Command audit list response."""

    items: list[CommandAuditResponse]
    total: int
    page: int
    page_size: int
    risk_summary: dict = Field(default_factory=dict, description="Risk level summary")


# ============================================================================
# Credential Management Schemas (Enhanced)
# ============================================================================


class CredentialCreateRequest(BaseModel):
    """Create credential request."""

    resource_id: int = Field(..., description="Resource ID")
    username: str = Field(..., description="Username")
    auth_type: str = Field(default="password", description="password or private_key")
    password: Optional[str] = Field(None, description="Password (plaintext in request only)")
    private_key: Optional[str] = Field(None, description="Private key (plaintext in request only)")
    domain: Optional[str] = Field(None, description="Windows domain")
    protocol: Optional[str] = Field(default="ssh", description="ssh, rdp, or winrm")
    ssh_port: Optional[int] = Field(default=22, ge=1, le=65535, description="SSH port")
    rdp_port: Optional[int] = Field(default=3389, ge=1, le=65535, description="RDP port")
    winrm_port: Optional[int] = Field(default=None, ge=1, le=65535)
    winrm_https: bool | None = None
    remark: Optional[str] = None


class CredentialResponse(BaseModel):
    """Credential response (no sensitive data)."""

    id: int
    resource_id: int
    username: str
    auth_type: str
    protocol: str
    ssh_port: Optional[int] = None
    rdp_port: Optional[int] = None
    domain: Optional[str] = None
    status: str
    last_used_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============================================================================
# Statistics Schemas
# ============================================================================


class ServerStatistics(BaseModel):
    """Server statistics."""

    total_servers: int = 0
    linux_servers: int = 0
    windows_servers: int = 0
    online_servers: int = 0
    offline_servers: int = 0
    active_sessions: int = 0
    ssh_sessions: int = 0
    rdp_sessions: int = 0
    today_logins: int = 0
    critical_commands: int = 0


# ============================================================================
# Permission Schemas
# ============================================================================


class PermissionNode(BaseModel):
    """Permission node."""

    code: str = Field(..., description="Permission code")
    name: str = Field(..., description="Permission name")
    description: Optional[str] = None


# Available permissions for server management
SERVER_MANAGEMENT_PERMISSIONS = [
    PermissionNode(
        code="ops:server_management",
        name="服务器管理",
        description="Unified server management access"
    ),
    PermissionNode(
        code="ops:linux_terminal",
        name="Linux终端",
        description="SSH terminal access"
    ),
    PermissionNode(
        code="ops:windows_rdp",
        name="Windows远程桌面",
        description="RDP desktop access"
    ),
    PermissionNode(
        code="ops:file_manager",
        name="文件管理",
        description="File upload/download/manage"
    ),
    PermissionNode(
        code="ops:session_audit",
        name="会话审计",
        description="View session logs"
    ),
    PermissionNode(
        code="ops:session_replay",
        name="会话回放",
        description="Replay recorded sessions"
    ),
    PermissionNode(
        code="ops:command_audit",
        name="命令审计",
        description="View command audit logs"
    ),
]
