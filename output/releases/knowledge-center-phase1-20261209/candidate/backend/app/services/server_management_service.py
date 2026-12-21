"""Server management service - unified Linux SSH and Windows RDP."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import and_, case, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.cloud_resource import CloudResource
from app.models.operations import OpsHostCredential, OpsSessionUnified, OpsCommandAuditUnified
from app.schemas.server_management import (
    ServerListResponse,
    SessionResponse,
    SessionListResponse,
    CommandAuditResponse,
    CommandAuditListResponse,
    ServerStatistics,
)
from app.services.credential_encryption import CredentialEncryptionService
from app.services.server_resource_filter import (
    normalize_server_status_filter,
    running_status_condition,
    server_resource_condition,
)


class ServerManagementService:
    """Unified server management service for Linux SSH and Windows RDP."""

    def __init__(self, db: Session):
        self.db = db
        self.encryption = CredentialEncryptionService()

    # ========================================================================
    # Server List Management
    # ========================================================================

    def list_servers(
        self,
        page: int = 1,
        page_size: int = 20,
        keyword: Optional[str] = None,
        os_type: Optional[str] = None,
        cloud_type: Optional[str] = None,
        region: Optional[str] = None,
        status: Optional[str] = None,
        environment: Optional[str] = None,
        sort_by: str = "sync_time",
        order: str = "desc",
        resource_ids: set[int] | None = None,
    ) -> ServerListResponse:
        """List servers with unified interface."""
        query = select(CloudResource).where(server_resource_condition())
        if resource_ids is not None:
            if not resource_ids:
                return ServerListResponse(items=[], total=0, page=page, page_size=page_size)
            query = query.where(CloudResource.id.in_(resource_ids))

        # Apply filters
        if keyword:
            query = query.where(
                CloudResource.instance_name.ilike(f"%{keyword}%")
                | CloudResource.public_ip.ilike(f"%{keyword}%")
                | CloudResource.private_ip.ilike(f"%{keyword}%")
            )
        if os_type:
            query = query.where(CloudResource.os_type == os_type)
        if cloud_type:
            query = query.where(CloudResource.cloud_type == cloud_type)
        if region:
            query = query.where(CloudResource.region == region)
        if status:
            status_values = normalize_server_status_filter(status)
            if status_values:
                query = query.where(CloudResource.status.in_(status_values))

        # Count total
        total = self.db.execute(
            select(func.count()).select_from(query.subquery())
        ).scalar_one()

        # Sort
        sort_column = getattr(CloudResource, sort_by, CloudResource.sync_time)
        query = query.order_by(sort_column.desc() if order == "desc" else sort_column.asc())

        # Paginate
        query = query.limit(page_size).offset((page - 1) * page_size)

        servers = self.db.execute(query).scalars().all()

        return ServerListResponse(
            items=[{
                "id": s.id,
                "instance_id": s.instance_id,
                "instance_name": s.instance_name,
                "cloud_type": s.cloud_type,
                "os_type": s.os_type or "linux",
                "region": s.region,
                "zone": s.zone,
                "public_ip": s.public_ip,
                "private_ip": s.private_ip,
                "status": s.status,
                "environment": s.tags.get("environment") if s.tags else None,
                "sync_time": s.sync_time,
            } for s in servers],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_server_detail(self, server_id: int) -> dict[str, Any]:
        """Get detailed server information."""
        server = self.db.get(CloudResource, server_id)
        if not server:
            raise AppException("Server not found", status_code=404)

        credentials = self.db.query(OpsHostCredential).filter(
            OpsHostCredential.resource_id == server_id
        ).all()

        return {
            "id": server.id,
            "instance_id": server.instance_id,
            "instance_name": server.instance_name,
            "cloud_type": server.cloud_type,
            "os_type": server.os_type or "linux",
            "region": server.region,
            "zone": server.zone,
            "public_ip": server.public_ip,
            "private_ip": server.private_ip,
            "status": server.status,
            "tags": server.tags or {},
            "credentials_count": len(credentials),
            "sync_time": server.sync_time,
        }

    # ========================================================================
    # Unified Session Management
    # ========================================================================

    def create_session(
        self,
        resource_id: int,
        credential_id: int,
        session_type: str,
        user_id: Optional[int] = None,
        terminal_rows: Optional[int] = None,
        terminal_cols: Optional[int] = None,
    ) -> SessionResponse:
        """Create a new session (SSH or RDP)."""
        # Validate resource and credential
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential or credential.resource_id != resource_id:
            raise AppException("Credential not found", status_code=404)

        # Create session
        session_id = f"{session_type}_{uuid.uuid4().hex[:16]}"
        session = OpsSessionUnified(
            session_id=session_id,
            user_id=user_id,
            resource_id=resource_id,
            credential_id=credential_id,
            session_type=session_type,
            protocol=credential.protocol,
            status="online",
            started_at=datetime.utcnow(),
            terminal_rows=terminal_rows,
            terminal_cols=terminal_cols,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)

        return SessionResponse.from_orm(session)

    def list_sessions(
        self,
        session_type: Optional[str] = None,
        status: str = "online",
        limit: int = 20,
        resource_ids: set[int] | None = None,
    ) -> SessionListResponse:
        """List active sessions."""
        query = select(OpsSessionUnified).where(
            OpsSessionUnified.status == status
        )

        if resource_ids is not None:
            if not resource_ids:
                return SessionListResponse(items=[], total=0, active_count=0)
            query = query.where(OpsSessionUnified.resource_id.in_(resource_ids))

        if session_type:
            query = query.where(OpsSessionUnified.session_type == session_type)

        query = query.order_by(desc(OpsSessionUnified.started_at)).limit(limit)

        sessions = self.db.execute(query).scalars().all()
        active_query = select(func.count(OpsSessionUnified.id)).where(
            OpsSessionUnified.status == "online"
        )
        if resource_ids is not None:
            active_query = active_query.where(OpsSessionUnified.resource_id.in_(resource_ids))
        active_count = self.db.scalar(active_query) or 0

        return SessionListResponse(
            items=[SessionResponse.from_orm(s) for s in sessions],
            total=len(sessions),
            active_count=active_count,
        )

    def get_session(self, session_id: str) -> SessionResponse:
        """Get session details."""
        session = self.db.query(OpsSessionUnified).filter(
            OpsSessionUnified.session_id == session_id
        ).first()

        if not session:
            raise AppException("会话不存在或已清理", status_code=404)

        return SessionResponse.from_orm(session)

    def disconnect_session(self, session_id: str) -> bool:
        """Disconnect a session."""
        session = self.db.query(OpsSessionUnified).filter(
            OpsSessionUnified.session_id == session_id
        ).first()

        if not session:
            return False

        session.status = "offline"
        session.ended_at = datetime.utcnow()
        self.db.commit()
        return True

    # ========================================================================
    # Command Audit Management
    # ========================================================================

    def list_command_audits(
        self,
        resource_id: Optional[int] = None,
        session_id: Optional[int] = None,
        risk_level: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
        resource_ids: set[int] | None = None,
    ) -> CommandAuditListResponse:
        """List command audit logs."""
        query = select(OpsCommandAuditUnified)

        if resource_ids is not None:
            if not resource_ids:
                return CommandAuditListResponse(items=[], total=0, page=1, page_size=limit, risk_summary={})
            query = query.where(OpsCommandAuditUnified.resource_id.in_(resource_ids))

        if resource_id:
            query = query.where(OpsCommandAuditUnified.resource_id == resource_id)
        if session_id:
            query = query.where(OpsCommandAuditUnified.session_id == session_id)
        if risk_level:
            query = query.where(OpsCommandAuditUnified.risk_level == risk_level)

        # Aggregate all risk levels in one query instead of issuing a COUNT for
        # every level. Keep the historical summary scope (resource only).
        summary_query = select(
            OpsCommandAuditUnified.risk_level,
            func.count(OpsCommandAuditUnified.id),
        )
        if resource_ids is not None:
            summary_query = summary_query.where(OpsCommandAuditUnified.resource_id.in_(resource_ids))
        if resource_id:
            summary_query = summary_query.where(OpsCommandAuditUnified.resource_id == resource_id)
        risk_summary = {
            risk_level: count
            for risk_level, count in self.db.execute(
                summary_query.group_by(OpsCommandAuditUnified.risk_level)
            ).all()
            if count > 0
        }

        query = query.order_by(desc(OpsCommandAuditUnified.created_at)).limit(limit).offset(offset)
        audits = self.db.execute(query).scalars().all()

        return CommandAuditListResponse(
            items=[CommandAuditResponse.from_orm(a) for a in audits],
            total=len(audits),
            page=1,
            page_size=limit,
            risk_summary=risk_summary,
        )

    def get_command_audit(self, command_id: int) -> dict[str, Any]:
        """Get command audit details."""
        command = self.db.query(OpsCommandAuditUnified).filter(
            OpsCommandAuditUnified.id == command_id
        ).first()

        if not command:
            raise AppException("Command audit not found", status_code=404)

        return {
            "id": command.id,
            "session_id": command.session_id,
            "user_id": command.user_id,
            "resource_id": command.resource_id,
            "command_type": command.command_type,
            "command": command.command,
            "result": command.result,
            "exit_code": command.exit_code,
            "client_ip": command.client_ip,
            "execution_time_ms": command.execution_time_ms,
            "risk_level": command.risk_level,
            "risk_reason": command.risk_reason,
            "created_at": command.created_at,
        }

    # ========================================================================
    # Credential Management (Enhanced)
    # ========================================================================

    def create_credential(
        self,
        resource_id: int,
        username: str,
        auth_type: str,
        password: Optional[str] = None,
        private_key: Optional[str] = None,
        protocol: str = "ssh",
        ssh_port: int = 22,
        rdp_port: int = 3389,
        domain: Optional[str] = None,
        remark: str = "",
        winrm_port: int | None = None,
        winrm_https: bool | None = None,
    ) -> dict[str, Any]:
        """Create a credential with support for custom SSH/RDP ports."""
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        encrypted_password = None
        encrypted_private_key = None

        if auth_type == "password" and password:
            encrypted_password = self.encryption.encrypt(password)
        elif auth_type == "private_key" and private_key:
            encrypted_private_key = self.encryption.encrypt(private_key)

        credential = OpsHostCredential(
            resource_id=resource_id,
            username=username,
            auth_type=auth_type,
            password_encrypted=encrypted_password,
            private_key_encrypted=encrypted_private_key,
            protocol=protocol,
            ssh_port=ssh_port,
            rdp_port=rdp_port,
            port=winrm_port if protocol == "winrm" else None,
            domain=domain,
            status="active",
            remark=remark,
        )
        self.db.add(credential)
        self.db.commit()
        self.db.refresh(credential)
        if credential.protocol in {"rdp", "winrm"}:
            from app.services.operations_service import OperationsService
            OperationsService(self.db, self.encryption)._sync_windows_management_config(credential, winrm_https)

        return {
            "id": credential.id,
            "resource_id": credential.resource_id,
            "username": credential.username,
            "auth_type": credential.auth_type,
            "protocol": credential.protocol,
            "ssh_port": credential.ssh_port,
            "rdp_port": credential.rdp_port,
            "domain": credential.domain,
            "status": credential.status,
            "created_at": credential.created_at,
            "updated_at": credential.updated_at,
        }

    def get_credential(self, credential_id: int) -> dict[str, Any]:
        """Get credential details (no sensitive data)."""
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        return {
            "id": credential.id,
            "resource_id": credential.resource_id,
            "username": credential.username,
            "auth_type": credential.auth_type,
            "protocol": credential.protocol,
            "ssh_port": credential.ssh_port,
            "rdp_port": credential.rdp_port,
            "domain": credential.domain,
            "status": credential.status,
            "last_used_at": credential.last_used_at,
            "created_at": credential.created_at,
            "updated_at": credential.updated_at,
        }

    def update_credential(
        self,
        credential_id: int,
        username: str,
        auth_type: str,
        password: Optional[str] = None,
        private_key: Optional[str] = None,
        protocol: str = "ssh",
        ssh_port: int = 22,
        rdp_port: int = 3389,
        domain: Optional[str] = None,
        remark: str = "",
        winrm_port: int | None = None,
        winrm_https: bool | None = None,
    ) -> dict[str, Any]:
        """Update a credential with support for custom ports."""
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        if credential.shared_ssh_id is not None:
            raise AppException("共享凭据请在共享 SSH 凭据中轮换", status_code=409)
        credential.username = username
        credential.auth_type = auth_type
        if protocol is not None:
            credential.protocol = protocol
        if ssh_port is not None:
            credential.ssh_port = ssh_port
            if credential.protocol == "ssh":
                credential.port = ssh_port
        if rdp_port is not None:
            credential.rdp_port = rdp_port
            if credential.protocol == "rdp":
                credential.port = rdp_port
        credential.domain = domain
        if winrm_port is not None and credential.protocol == "winrm":
            credential.port = winrm_port
        credential.remark = remark

        if auth_type == "password" and password:
            credential.password_encrypted = self.encryption.encrypt(password)
        elif auth_type == "private_key" and private_key:
            credential.private_key_encrypted = self.encryption.encrypt(private_key)

        self.db.commit()
        self.db.refresh(credential)

        if credential.protocol in {"rdp", "winrm"}:
            from app.services.operations_service import OperationsService
            OperationsService(self.db, self.encryption)._sync_windows_management_config(credential, winrm_https)
        return self.get_credential(credential_id)

    def delete_credential(self, credential_id: int) -> None:
        """Delete a credential."""
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        self.db.delete(credential)
        self.db.commit()

    # ========================================================================
    # Statistics
    # ========================================================================

    def get_statistics(
        self,
        *,
        resource_ids: set[int] | None = None,
        session_resource_ids: set[int] | None = None,
        audit_resource_ids: set[int] | None = None,
    ) -> ServerStatistics:
        """Get scoped server statistics with bounded aggregate queries."""
        if resource_ids is None:
            resource_conditions = [server_resource_condition()]
        elif resource_ids:
            resource_conditions = [server_resource_condition(), CloudResource.id.in_(resource_ids)]
        else:
            resource_conditions = None

        if resource_conditions is None:
            total = linux = windows = online = 0
        else:
            resource_totals = self.db.execute(select(
                func.count(CloudResource.id),
                func.coalesce(func.sum(case((or_(
                    CloudResource.os_type.is_(None),
                    CloudResource.os_type == "",
                    func.lower(CloudResource.os_type) == "linux",
                ), 1), else_=0)), 0),
                func.coalesce(func.sum(case((func.lower(CloudResource.os_type) == "windows", 1), else_=0)), 0),
                func.coalesce(func.sum(case((running_status_condition(), 1), else_=0)), 0),
            ).where(*resource_conditions)).one()
            total, linux, windows, online = (int(value or 0) for value in resource_totals)

        if session_resource_ids is None:
            session_conditions = [OpsSessionUnified.status == "online"]
        elif session_resource_ids:
            session_conditions = [
                OpsSessionUnified.status == "online",
                OpsSessionUnified.resource_id.in_(session_resource_ids),
            ]
        else:
            session_conditions = None

        if session_conditions is None:
            active_sessions = ssh_sessions = rdp_sessions = 0
        else:
            session_totals = self.db.execute(select(
                func.count(OpsSessionUnified.id),
                func.coalesce(func.sum(case((OpsSessionUnified.session_type == "ssh", 1), else_=0)), 0),
                func.coalesce(func.sum(case((OpsSessionUnified.session_type == "rdp", 1), else_=0)), 0),
            ).where(*session_conditions)).one()
            active_sessions, ssh_sessions, rdp_sessions = (int(value or 0) for value in session_totals)

        if audit_resource_ids is None:
            audit_conditions = [OpsCommandAuditUnified.risk_level == "critical"]
        elif audit_resource_ids:
            audit_conditions = [
                OpsCommandAuditUnified.risk_level == "critical",
                OpsCommandAuditUnified.resource_id.in_(audit_resource_ids),
            ]
        else:
            audit_conditions = None
        critical_commands = (
            int(self.db.scalar(select(func.count(OpsCommandAuditUnified.id)).where(*audit_conditions)) or 0)
            if audit_conditions is not None else 0
        )

        return ServerStatistics(
            total_servers=total,
            linux_servers=linux,
            windows_servers=windows,
            online_servers=online,
            offline_servers=total - online,
            active_sessions=active_sessions,
            ssh_sessions=ssh_sessions,
            rdp_sessions=rdp_sessions,
            critical_commands=critical_commands,
        )
