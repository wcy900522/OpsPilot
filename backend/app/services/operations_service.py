"""Operations center business logic services."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

import paramiko
from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, ConflictError
from app.models.cloud_resource import CloudResource
from app.models.operations import OpsHostCredential, OpsSession
from app.schemas.common import Page
from app.schemas.operations import (
    HostCredentialResponse,
    ResourceCredentialsListItem,
    ResourceSessionListItem,
    ServerResourceDetail,
    ServerResourceListItem,
)
from app.services.credential_encryption import CredentialEncryptionService
from app.services.ssh_connection import apply_tofu_host_key_policy, load_private_key
from app.services.server_resource_filter import (
    normalize_server_status_filter,
    running_status_condition,
    server_resource_condition,
)


class OperationsService:
    """Business logic for operations center."""

    def __init__(self, db: Session, encryption_service: CredentialEncryptionService):
        self.db = db
        self.encryption = encryption_service

    # ========================================================================
    # Host Credentials
    # ========================================================================

    def create_credential(
        self,
        resource_id: int,
        username: str,
        auth_type: str,
        password: Optional[str] = None,
        private_key: Optional[str] = None,
        protocol: Optional[str] = "ssh",
        domain: Optional[str] = None,
        port: Optional[int] = None,
        remark: Optional[str] = None,
        winrm_https: bool | None = None,
    ) -> HostCredentialResponse:
        """Create a new host credential."""
        # Validate auth_type
        if auth_type not in ("password", "private_key"):
            raise AppException("Invalid auth_type", status_code=400)
        protocol = (protocol or "ssh").lower()
        if protocol not in ("ssh", "winrm", "rdp"):
            raise AppException("Invalid protocol", status_code=400)
        if protocol != "ssh" and auth_type == "private_key":
            raise AppException("Private key authentication is only supported for SSH", status_code=400)
        if port is not None and not (1 <= int(port) <= 65535):
            raise AppException("Invalid port", status_code=400)

        # Validate that resource exists
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        # The database guarantees one credential identity per host/user.  Make
        # that rule actionable to callers instead of leaking an IntegrityError
        # as a generic 500 response.
        existing = self.db.scalar(
            select(OpsHostCredential).where(
                OpsHostCredential.resource_id == resource_id,
                OpsHostCredential.username == username,
            )
        )
        if existing:
            raise ConflictError(
                "该服务器已存在同名凭据，请在凭据管理中更新后再测试",
                details={"credential_id": existing.id},
            )

        # Encrypt sensitive data
        encrypted_password = None
        encrypted_private_key = None
        if auth_type == "password" and password:
            encrypted_password = self.encryption.encrypt(password)
        elif auth_type == "private_key" and private_key:
            encrypted_private_key = self.encryption.encrypt(private_key)

        # Create credential
        credential = OpsHostCredential(
            resource_id=resource_id,
            username=username,
            auth_type=auth_type,
            password_encrypted=encrypted_password,
            private_key_encrypted=encrypted_private_key,
            protocol=protocol,
            domain=domain,
            port=port,
            ssh_port=port if protocol == "ssh" else 22,
            rdp_port=port if protocol == "rdp" else 3389,
            status="active",
            remark=remark,
        )
        self.db.add(credential)
        try:
            self.db.commit()
        except IntegrityError as exc:
            # Retain the pre-check for a good UX and preserve a deterministic
            # conflict response if another request inserts concurrently.
            self.db.rollback()
            raise ConflictError("该服务器已存在同名凭据，请刷新后重试") from exc
        self.db.refresh(credential)
        self._sync_windows_management_config(credential, winrm_https)

        return HostCredentialResponse.from_orm(credential)

    def list_credentials(
        self,
        page: int = 1,
        page_size: int = 20,
        resource_id: Optional[int] = None,
        resource_ids: set[int] | None = None,
        keyword: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Page[HostCredentialResponse]:
        """List host credentials with filtering and a pre-pagination resource scope."""
        query = select(OpsHostCredential)

        if resource_id:
            query = query.where(OpsHostCredential.resource_id == resource_id)
        if resource_ids is not None:
            query = query.where(OpsHostCredential.resource_id.in_(resource_ids))
        if keyword:
            query = query.where(OpsHostCredential.username.ilike(f"%{keyword}%"))
        if status:
            query = query.where(OpsHostCredential.status == status)

        # Count total
        count_query = select(func.count()).select_from(OpsHostCredential)
        if resource_id:
            count_query = count_query.where(OpsHostCredential.resource_id == resource_id)
        if resource_ids is not None:
            count_query = count_query.where(OpsHostCredential.resource_id.in_(resource_ids))
        if keyword:
            count_query = count_query.where(OpsHostCredential.username.ilike(f"%{keyword}%"))
        if status:
            count_query = count_query.where(OpsHostCredential.status == status)
        total = self.db.execute(count_query).scalar()

        # Apply pagination
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size).order_by(desc(OpsHostCredential.created_at))

        credentials = self.db.execute(query).scalars().all()

        return Page.create(
            items=[HostCredentialResponse.from_orm(c) for c in credentials],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_credential(self, credential_id: int) -> HostCredentialResponse:
        """Get credential details."""
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)
        return HostCredentialResponse.from_orm(credential)

    def update_credential(
        self,
        credential_id: int,
        username: Optional[str] = None,
        auth_type: Optional[str] = None,
        protocol: Optional[str] = None,
        domain: Optional[str] = None,
        port: Optional[int] = None,
        ssh_port: Optional[int] = None,
        rdp_port: Optional[int] = None,
        winrm_https: bool | None = None,
        password: Optional[str] = None,
        private_key: Optional[str] = None,
        remark: Optional[str] = None,
    ) -> HostCredentialResponse:
        """Update credential."""
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        if credential.shared_ssh_id is not None:
            raise AppException("共享凭据请在共享 SSH 凭据中轮换", status_code=409)
        if username:
            credential.username = username
        if auth_type:
            if auth_type not in ("password", "private_key"):
                raise AppException("Invalid auth_type", status_code=400)
            credential.auth_type = auth_type
        if protocol:
            protocol = protocol.lower()
            if protocol not in ("ssh", "winrm", "rdp"):
                raise AppException("Invalid protocol", status_code=400)
            credential.protocol = protocol
        if domain is not None:
            credential.domain = domain
        if port is not None:
            if not (1 <= int(port) <= 65535):
                raise AppException("Invalid port", status_code=400)
            credential.port = int(port)
            if credential.protocol == "ssh":
                credential.ssh_port = int(port)
            elif credential.protocol == "rdp":
                credential.rdp_port = int(port)
        if ssh_port is not None:
            if not (1 <= int(ssh_port) <= 65535):
                raise AppException("Invalid ssh_port", status_code=400)
            credential.ssh_port = int(ssh_port)
            if credential.protocol == "ssh":
                credential.port = int(ssh_port)
        if rdp_port is not None:
            if not (1 <= int(rdp_port) <= 65535):
                raise AppException("Invalid rdp_port", status_code=400)
            credential.rdp_port = int(rdp_port)
            if credential.protocol == "rdp":
                credential.port = int(rdp_port)
        if password:
            credential.password_encrypted = self.encryption.encrypt(password)
        if private_key:
            credential.private_key_encrypted = self.encryption.encrypt(private_key)
        if remark is not None:
            credential.remark = remark

        credential.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(credential)
        self._sync_windows_management_config(credential, winrm_https)

        return HostCredentialResponse.from_orm(credential)

    def _sync_windows_management_config(self, credential: OpsHostCredential, winrm_https: bool | None = None) -> None:
        """Keep Windows management config aligned with WinRM/RDP credentials."""
        if credential.protocol not in {"winrm", "rdp"}:
            return
        from app.models.operations import OpsWindowsManagement

        management = self.db.query(OpsWindowsManagement).filter(
            OpsWindowsManagement.resource_id == credential.resource_id,
            OpsWindowsManagement.credential_id == credential.id,
        ).first()
        if management is None:
            management = OpsWindowsManagement(
                resource_id=credential.resource_id,
                credential_id=credential.id,
                management_type=credential.protocol,
            )
            self.db.add(management)
        management.management_type = credential.protocol
        if credential.protocol == "winrm":
            management.winrm_port = credential.port or 5986
            if winrm_https is not None:
                management.enable_encryption = winrm_https
            elif management.enable_encryption is None:
                management.enable_encryption = management.winrm_port != 5985
        if credential.protocol == "rdp":
            management.rdp_port = credential.rdp_port or credential.port or 3389
        self.db.commit()

    def delete_credential(self, credential_id: int) -> None:
        """Delete credential."""
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)
        self.db.delete(credential)
        self.db.commit()

    def test_connection(self, credential_id: int) -> dict:
        """Test SSH connection with credential."""
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        if credential.protocol in {"winrm", "rdp"}:
            from app.services.windows_management_service import WindowsManagementService
            return WindowsManagementService(self.db).test_connection(credential.resource_id, credential.id)

        resource = self.db.get(CloudResource, credential.resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        # Determine connection host
        host = resource.private_ip or resource.public_ip
        if not host:
            raise AppException("Resource has no IP address", status_code=400)

        try:
            # Decrypt credential
            if credential.auth_type == "password":
                password = self.encryption.decrypt(credential.secret_source.password_encrypted)
                auth_kwargs = {"password": password}
            else:
                private_key_str = self.encryption.decrypt(credential.secret_source.private_key_encrypted)
                pkey = load_private_key(private_key_str)
                auth_kwargs = {"pkey": pkey}

            # Test connection
            client = paramiko.SSHClient()
            # A credential test is an explicit, privileged enrollment action.
            # Persist the host key on first success so a later terminal session
            # can verify it, while a changed key still fails closed.
            apply_tofu_host_key_policy(client, auto_add=True)
            port = credential.resolve_ssh_port()
            client.connect(
                host,
                port=port,
                username=credential.username,
                timeout=5,
                **auth_kwargs,
            )
            client.close()

            # Update last_used_at
            credential.last_used_at = datetime.utcnow()
            self.db.commit()

            return {"success": True, "message": "Connection successful"}
        except paramiko.AuthenticationException as e:
            return {"success": False, "message": "Authentication failed", "error": str(e)}
        except paramiko.SSHException as e:
            return {"success": False, "message": "SSH connection failed", "error": str(e)}
        except Exception as e:
            return {"success": False, "message": "Connection test failed", "error": str(e)}

    # ========================================================================
    # Server Resources
    # ========================================================================

    def list_resources(
        self,
        page: int = 1,
        page_size: int = 20,
        resource_ids: set[int] | None = None,
        keyword: Optional[str] = None,
        cloud_type: Optional[str] = None,
        resource_type: Optional[str] = None,
        os_type: Optional[str] = None,
        region: Optional[str] = None,
        status: Optional[str] = None,
        sort_by: str = "sync_time",
        order: str = "desc",
    ) -> Page[ServerResourceListItem]:
        """List server resources from CMDB."""
        def apply_filters(query):
            query = query.where(server_resource_condition())
            # Object-level authorization must be applied before counting and
            # pagination; filtering response items would still reveal totals
            # and allow out-of-scope records to crowd out authorized ones.
            if resource_ids is not None:
                query = query.where(CloudResource.id.in_(resource_ids))
            if keyword:
                like = f"%{keyword.strip()}%"
                query = query.where(
                    or_(
                        CloudResource.instance_name.ilike(like),
                        CloudResource.instance_id.ilike(like),
                        CloudResource.public_ip.ilike(like),
                        CloudResource.private_ip.ilike(like),
                    )
                )
            if cloud_type:
                query = query.where(CloudResource.cloud_type == cloud_type.strip())
            if resource_type:
                query = query.where(CloudResource.resource_type == resource_type.strip().upper())
            if os_type:
                normalized_os = os_type.strip().lower()
                os_condition = func.lower(CloudResource.os_type) == normalized_os
                if normalized_os == "linux":
                    # The existing host UI and statistics treat an empty OS as
                    # Linux. Keep that behavior when filtering before paging.
                    os_condition = or_(os_condition, CloudResource.os_type.is_(None), CloudResource.os_type == "")
                query = query.where(os_condition)
            if region:
                query = query.where(CloudResource.region == region)
            if status:
                status_values = normalize_server_status_filter(status)
                if status_values:
                    query = query.where(CloudResource.status.in_(status_values))
            return query

        query = apply_filters(select(CloudResource))

        sort_columns = {
            "id": CloudResource.id,
            "instance_name": CloudResource.instance_name,
            "instance_id": CloudResource.instance_id,
            "resource_type": CloudResource.resource_type,
            "cloud_type": CloudResource.cloud_type,
            "region": CloudResource.region,
            "status": CloudResource.status,
            "sync_time": CloudResource.sync_time,
            "created_time": CloudResource.created_time,
        }
        sort_column = sort_columns.get(sort_by, CloudResource.sync_time)
        query = query.order_by(
            sort_column.asc() if order.lower() == "asc" else sort_column.desc(),
            CloudResource.id.desc(),
        )

        # Count total using the same filters as the page query.
        count_query = apply_filters(select(func.count()).select_from(CloudResource))
        total = self.db.execute(count_query).scalar() or 0

        # Apply pagination
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size)

        resources = self.db.execute(query).scalars().all()

        return Page.create(
            items=[ServerResourceListItem.from_orm(r) for r in resources],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_resource_detail(self, resource_id: int) -> ServerResourceDetail:
        """Get complete resource details."""
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)
        return ServerResourceDetail.from_orm(resource)

    def get_resource_credentials(self, resource_id: int) -> list[ResourceCredentialsListItem]:
        """Get credentials for a resource."""
        credentials = self.db.execute(
            select(OpsHostCredential).where(OpsHostCredential.resource_id == resource_id)
        ).scalars().all()
        return [ResourceCredentialsListItem.from_orm(c) for c in credentials]

    def get_resource_sessions(self, resource_id: int, status: str = "online") -> list[ResourceSessionListItem]:
        """Get active sessions for a resource."""
        query = select(OpsSession).where(
            and_(
                OpsSession.resource_id == resource_id,
                OpsSession.status == status,
            )
        )
        sessions = self.db.execute(query).scalars().all()
        return [ResourceSessionListItem.from_orm(s) for s in sessions]

    def get_server_statistics(self, resource_ids: set[int] | None = None) -> dict:
        """Get server statistics using CMDB resources as the source of truth."""
        resource_scope = [] if resource_ids is None else [CloudResource.id.in_(resource_ids)]
        base = self.db.query(CloudResource).filter(server_resource_condition(), *resource_scope)
        total = base.count()
        linux = self.db.query(CloudResource).filter(
            server_resource_condition(),
            *resource_scope,
            or_(
                CloudResource.os_type.is_(None),
                CloudResource.os_type == "",
                func.lower(CloudResource.os_type) == "linux",
            ),
        ).count()
        windows = self.db.query(CloudResource).filter(
            server_resource_condition(),
            *resource_scope,
            func.lower(CloudResource.os_type) == "windows",
        ).count()
        online = self.db.query(CloudResource).filter(
            server_resource_condition(),
            *resource_scope,
            running_status_condition(),
        ).count()
        active_sessions_query = self.db.query(OpsSession).filter(OpsSession.status == "online")
        if resource_ids is not None:
            active_sessions_query = active_sessions_query.filter(OpsSession.resource_id.in_(resource_ids))
        active_sessions = active_sessions_query.count()

        return {
            "total_servers": total,
            "linux_servers": linux,
            "windows_servers": windows,
            "online_servers": online,
            "offline_servers": max(total - online, 0),
            "active_sessions": active_sessions,
            "ssh_sessions": active_sessions,
            "rdp_sessions": 0,
            "critical_commands": 0,
        }
