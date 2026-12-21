"""Request/response schemas for operations center endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ============================================================================
# Host Credentials Schemas
# ============================================================================


class HostCredentialBase(BaseModel):
    """Base credential model."""

    username: str = Field(..., description="SSH username")
    auth_type: str = Field(
        default="password", description="Authentication type: 'password' or 'private_key'"
    )
    protocol: Optional[str] = Field(
        default="ssh", description="Protocol: 'ssh' or 'winrm' or 'rdp'"
    )
    domain: Optional[str] = Field(None, description="Windows domain (for Windows authentication)")
    port: Optional[int] = Field(None, ge=1, le=65535, description="Custom port for the protocol")
    remark: Optional[str] = Field(None, description="Credential description/remarks")


class HostCredentialCreate(HostCredentialBase):
    """Create credential request."""

    resource_id: Optional[int] = Field(None, description="Target resource ID")
    winrm_https: bool | None = None
    password: Optional[str] = Field(
        None, description="SSH password (plaintext, only in request)"
    )
    private_key: Optional[str] = Field(
        None, description="SSH private key (plaintext, only in request)"
    )


class HostCredentialUpdate(BaseModel):
    """Update credential request."""

    username: Optional[str] = None
    winrm_https: bool | None = None
    auth_type: Optional[str] = None
    protocol: Optional[str] = None
    domain: Optional[str] = None
    port: Optional[int] = Field(None, ge=1, le=65535)
    ssh_port: Optional[int] = Field(None, ge=1, le=65535)
    rdp_port: Optional[int] = Field(None, ge=1, le=65535)
    password: Optional[str] = None
    private_key: Optional[str] = None
    remark: Optional[str] = None


class HostCredentialTestConnection(BaseModel):
    """Test connection request."""

    resource_id: int = Field(..., description="Target resource ID")


class HostCredentialTestResult(BaseModel):
    """Test connection result."""

    success: bool
    message: str
    error: Optional[str] = None


class HostCredentialResponse(HostCredentialBase):
    """Credential response (no sensitive data)."""

    id: int
    resource_id: int
    status: str = Field(description="'active' or 'inactive'")
    last_used_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============================================================================
# Server Resources Schemas
# ============================================================================


class ServerResourceBase(BaseModel):
    """Base server resource model."""

    instance_name: Optional[str] = None
    instance_id: str
    cloud_type: str
    resource_type: str
    os_type: Optional[str] = "linux"
    region: Optional[str] = None
    zone: Optional[str] = None
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None
    status: Optional[str] = None


class ServerResourceListItem(ServerResourceBase):
    """Server resource in list view."""

    id: int
    sync_time: datetime

    class Config:
        from_attributes = True


class ServerResourceDetail(ServerResourceBase):
    """Complete server resource details."""

    id: int
    account_id: int
    cpu: Optional[int] = None
    memory: Optional[int] = None
    disk: Optional[int] = None
    environment: Optional[str] = None
    project: Optional[str] = None
    owner: Optional[str] = None
    tags: Optional[dict] = None
    created_time: Optional[datetime] = None
    sync_time: datetime

    class Config:
        from_attributes = True


class ResourceCredentialsListItem(BaseModel):
    """Credential item in resource credentials list."""

    id: int
    shared_ssh_id: int | None = None
    protocol: str = "ssh"
    connection_port: int | None = None
    username: str
    auth_type: str
    status: str
    last_used_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ResourceSessionListItem(BaseModel):
    """Session item in resource sessions list."""

    id: int
    session_id: str
    user_id: Optional[int] = None
    resource_id: int
    credential_id: Optional[int] = None
    protocol: Optional[str] = None
    status: str
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_seconds: int

    class Config:
        from_attributes = True


# ============================================================================
# Windows Management Schemas
# ============================================================================


class WindowsManagementBase(BaseModel):
    """Base Windows management model."""

    management_type: str = Field(default="winrm", description="winrm, rdp, wmi")
    winrm_port: Optional[int] = Field(default=5986, ge=1, le=65535, description="WinRM port")
    rdp_port: Optional[int] = Field(default=3389, ge=1, le=65535, description="RDP port")
    enable_encryption: bool = Field(default=True)
    auth_method: str = Field(default="basic", description="basic, kerberos, certificate")
    kerberos_realm: Optional[str] = None
    certificate_thumbprint: Optional[str] = None


class WindowsManagementCreate(WindowsManagementBase):
    """Create Windows management configuration."""

    resource_id: int
    credential_id: int


class WindowsManagementResponse(WindowsManagementBase):
    """Windows management configuration response."""

    id: int
    resource_id: int
    credential_id: int
    last_tested_at: Optional[datetime] = None
    last_tested_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class WindowsCommandExecutionRequest(BaseModel):
    """Execute Windows PowerShell/CMD command."""

    resource_id: int
    command: str = Field(..., description="PowerShell or CMD command to execute")
    timeout_seconds: int = Field(default=30, ge=1, le=600)


class WindowsCommandExecutionResult(BaseModel):
    """Result of Windows command execution."""

    success: bool
    command: str
    result: Optional[str] = None
    exit_code: Optional[int] = None
    error_message: Optional[str] = None
    execution_time_ms: Optional[int] = None


class WindowsServiceAction(BaseModel):
    """Windows service action request."""

    service_name: str = Field(..., description="Windows service name")
    action: str = Field(..., description="Action: start, stop, restart, status")


class WindowsServiceStatus(BaseModel):
    """Windows service status response."""

    service_name: str
    state: str  # Running, Stopped, Paused, etc.
    startup_type: Optional[str] = None  # Auto, Manual, Disabled, etc.
    display_name: Optional[str] = None
    description: Optional[str] = None


class WindowsFileOperation(BaseModel):
    """Windows file operation request."""

    operation: str = Field(..., description="read, write, delete, list, upload, download")
    file_path: str = Field(..., description="File or directory path")
    target_path: Optional[str] = Field(None, description="For copy/move operations")


class WindowsFileOperationResult(BaseModel):
    """Windows file operation result."""

    success: bool
    operation: str
    file_path: str
    message: Optional[str] = None
    error: Optional[str] = None
