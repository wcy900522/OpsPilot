"""Windows system management service."""
from __future__ import annotations

import os
import re
import socket
import time
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import and_, desc, select, text
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.cloud_resource import CloudResource
from app.models.operations import (
    OpsHostCredential,
    OpsWindowsManagement,
    OpsWindowsCommandLog,
    OpsWindowsFileAuditLog,
    OpsWindowsServiceLog,
)
from app.schemas.operations import WindowsManagementResponse
from app.services.credential_encryption import CredentialEncryptionService


class WindowsManagementService:
    """Windows system management service."""

    def __init__(self, db: Session):
        self.db = db
        self.encryption = CredentialEncryptionService()

    def _resource_host(self, resource: CloudResource) -> str:
        host = resource.private_ip or resource.public_ip
        if not host:
            raise AppException("Resource has no IP address", status_code=400)
        return host

    def _credential_plain(self, credential: OpsHostCredential) -> tuple[str, str]:
        if credential.auth_type != "password" or not credential.password_encrypted:
            raise AppException("Windows management requires a password credential", status_code=400)
        return credential.username, self.encryption.decrypt(credential.password_encrypted)

    def _management_for_resource(self, resource_id: int, credential_id: int | None = None) -> OpsWindowsManagement:
        query = self.db.query(OpsWindowsManagement).filter(
            OpsWindowsManagement.resource_id == resource_id
        )
        if credential_id is not None:
            query = query.filter(OpsWindowsManagement.credential_id == credential_id)
        management = query.order_by((OpsWindowsManagement.management_type == "winrm").desc(), OpsWindowsManagement.id).first()
        if not management:
            raise AppException("Windows management configuration not found", status_code=404)
        return management

    def _tcp_check(self, host: str, port: int, timeout: int = 5) -> None:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return
        except OSError as exc:
            raise AppException(f"Connection failed to {host}:{port}: {exc}", status_code=502) from exc

    def _winrm_session(self, resource_id: int, management=None):
        try:
            import winrm
        except ImportError as exc:
            raise AppException(
                "pywinrm is not installed; install backend requirements before using WinRM",
                status_code=500,
            ) from exc

        management = management or self._management_for_resource(resource_id)
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)
        credential = self.db.get(OpsHostCredential, management.credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        username, password = self._credential_plain(credential)
        host = self._resource_host(resource)
        default_port = 5986 if management.enable_encryption else 5985
        port = management.winrm_port or credential.port or default_port
        scheme = "https" if management.enable_encryption else "http"
        endpoint = f"{scheme}://{host}:{port}/wsman"
        transport = "ntlm" if management.auth_method in {"ntlm", "basic"} else management.auth_method
        # Secure default: validate the server certificate on HTTPS. Relax only
        # when an operator explicitly opts out (WINRM_ALLOW_INSECURE) and no
        # certificate thumbprint is pinned. A pinned thumbprint always validates.
        server_cert_validation = "validate"
        if scheme == "https" and not management.certificate_thumbprint:
            allow_insecure = os.environ.get("WINRM_ALLOW_INSECURE", "").strip().lower() in {
                "1", "true", "yes", "on",
            }
            if allow_insecure:
                server_cert_validation = "ignore"
        return winrm.Session(
            endpoint,
            auth=(username, password),
            transport=transport,
            server_cert_validation=server_cert_validation,
        )

    # ========================================================================
    # Windows Management Configuration
    # ========================================================================

    def create_windows_management(
        self,
        resource_id: int,
        credential_id: int,
        management_type: str = "winrm",
        winrm_port: Optional[int] = None,
        rdp_port: Optional[int] = None,
        enable_encryption: bool = True,
        auth_method: str = "basic",
        kerberos_realm: Optional[str] = None,
        certificate_thumbprint: Optional[str] = None,
    ) -> WindowsManagementResponse:
        """Create Windows management configuration."""
        # Validate resource exists
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        # Validate credential exists and belongs to this resource
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential or credential.resource_id != resource_id:
            raise AppException("Credential not found or does not belong to this resource", status_code=404)

        # Check if management already exists
        existing = self.db.query(OpsWindowsManagement).filter(
            and_(
                OpsWindowsManagement.resource_id == resource_id,
                OpsWindowsManagement.credential_id == credential_id,
            )
        ).first()
        if existing:
            raise AppException("Windows management configuration already exists", status_code=400)

        # Create management config
        management = OpsWindowsManagement(
            resource_id=resource_id,
            credential_id=credential_id,
            management_type=management_type,
            winrm_port=winrm_port or 5986,
            rdp_port=rdp_port or 3389,
            enable_encryption=enable_encryption,
            auth_method=auth_method,
            kerberos_realm=kerberos_realm,
            certificate_thumbprint=certificate_thumbprint,
        )
        self.db.add(management)
        self.db.commit()
        self.db.refresh(management)

        return WindowsManagementResponse.from_orm(management)

    def get_windows_management(self, resource_id: int) -> WindowsManagementResponse:
        """Get Windows management configuration for a resource."""
        management = self.db.query(OpsWindowsManagement).filter(
            OpsWindowsManagement.resource_id == resource_id
        ).first()
        if not management:
            raise AppException("Windows management configuration not found", status_code=404)

        return WindowsManagementResponse.from_orm(management)

    def test_connection(self, resource_id: int, credential_id: int | None = None) -> dict[str, Any]:
        """Test Windows connection (WinRM/RDP)."""
        management = self._management_for_resource(resource_id, credential_id)
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)
        credential = self.db.get(OpsHostCredential, management.credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        host = self._resource_host(resource)
        if management.management_type == "rdp":
            port = management.rdp_port or credential.rdp_port or credential.port or 3389
            self._tcp_check(host, port)
            result = {
                "success": True,
                "message": f"RDP port reachable: {host}:{port}",
                "protocol": "rdp",
                "ip": host,
                "port": port,
            }
        else:
            default_port = 5986 if management.enable_encryption else 5985
            port = management.winrm_port or credential.port or default_port
            self._tcp_check(host, port)
            session = self._winrm_session(resource_id, management)
            response = session.run_cmd("cmd.exe", ["/c", "hostname"])
            if response.status_code != 0:
                raise AppException(
                    response.std_err.decode("utf-8", errors="replace") or "WinRM command failed",
                    status_code=502,
                )
            result = {
                "success": True,
                "message": "WinRM connection successful",
                "protocol": "winrm",
                "ip": host,
                "port": port,
                "hostname": response.std_out.decode("utf-8", errors="replace").strip(),
            }

        # Update last_tested_at
        management.last_tested_at = datetime.utcnow()
        management.last_tested_status = "success"
        self.db.commit()

        return result

    # ========================================================================
    # Command Execution
    # ========================================================================

    def execute_command(
        self,
        resource_id: int,
        command: str,
        timeout_seconds: int = 30,
        user_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Execute Windows PowerShell/CMD command."""
        # Validate resource exists
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        started = time.perf_counter()
        session = self._winrm_session(resource_id)
        response = session.run_ps(command)
        stdout = response.std_out.decode("utf-8", errors="replace")
        stderr = response.std_err.decode("utf-8", errors="replace")
        result = {
            "success": response.status_code == 0,
            "command": command,
            "result": stdout,
            "error_message": stderr or None,
            "exit_code": response.status_code,
            "execution_time_ms": int((time.perf_counter() - started) * 1000),
        }

        # Log command execution
        risk_level = self._analyze_command_risk(command)
        log = OpsWindowsCommandLog(
            resource_id=resource_id,
            user_id=user_id,
            command=command,
            result=result.get("result") or result.get("error_message"),
            exit_code=result.get("exit_code"),
            execution_time_ms=result.get("execution_time_ms"),
            risk_level=risk_level,
        )
        self.db.add(log)
        self.db.commit()

        return result

    def get_command_audit_logs(
        self,
        resource_id: int,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Get command execution audit logs."""
        logs = self.db.execute(
            text(
                """
                SELECT id, command, result, exit_code, risk_level,
                       execution_time_ms, created_at
                FROM ops_windows_command_logs
                WHERE resource_id = :resource_id
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"resource_id": resource_id, "limit": limit, "offset": offset},
        ).mappings().all()
        return [
            {
                "id": log["id"],
                "command": log["command"],
                "result": log["result"],
                "exit_code": log["exit_code"],
                "risk_level": log["risk_level"],
                "execution_time_ms": log["execution_time_ms"],
                "created_at": log["created_at"].isoformat() if log["created_at"] else None,
            }
            for log in logs
        ]

    # ========================================================================
    # Service Management
    # ========================================================================

    def execute_service_action(
        self,
        resource_id: int,
        service_name: str,
        action: str,
        user_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Execute Windows service action (start, stop, restart, status)."""
        # Validate resource exists
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        # Validate action
        if action not in ("start", "stop", "restart", "status"):
            raise AppException("Invalid service action", status_code=400)

        if action == "status":
            command = f"Get-Service -Name {service_name!r} | Select-Object -First 1 Name,DisplayName,Status,StartType | ConvertTo-Json -Compress"
        else:
            verb = {"start": "Start-Service", "stop": "Stop-Service", "restart": "Restart-Service"}[action]
            command = f"{verb} -Name {service_name!r}; Get-Service -Name {service_name!r} | Select-Object -First 1 Name,DisplayName,Status,StartType | ConvertTo-Json -Compress"
        execution = self.execute_command(resource_id, command, user_id=user_id)
        if not execution.get("success"):
            raise AppException(execution.get("error_message") or "Service action failed", status_code=502)
        import json
        data = json.loads(execution.get("result") or "{}")
        result = {
            "service_name": data.get("Name") or service_name,
            "state": data.get("Status") or "Unknown",
            "startup_type": data.get("StartType"),
            "display_name": data.get("DisplayName"),
        }

        # Log service action
        log = OpsWindowsServiceLog(
            resource_id=resource_id,
            user_id=user_id,
            service_name=service_name,
            action=action,
            new_state=result.get("state"),
            result="success",
        )
        self.db.add(log)
        self.db.commit()

        return result

    def get_services(
        self,
        resource_id: int,
        filter_name: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Get Windows services list."""
        # Validate resource exists
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        safe_filter = filter_name.replace("'", "''") if filter_name else None
        filter_clause = f" | Where-Object {{$_.Name -like '*{safe_filter}*' -or $_.DisplayName -like '*{safe_filter}*'}}" if safe_filter else ""
        command = (
            "Get-Service"
            f"{filter_clause}"
            " | Select-Object -First 200 Name,DisplayName,Status,StartType"
            " | ConvertTo-Json -Compress"
        )
        execution = self.execute_command(resource_id, command)
        if not execution.get("success"):
            raise AppException(execution.get("error_message") or "Failed to list services", status_code=502)
        import json
        payload = json.loads(execution.get("result") or "[]")
        if isinstance(payload, dict):
            payload = [payload]
        services = [
            {
                "service_name": item.get("Name"),
                "state": item.get("Status"),
                "startup_type": item.get("StartType"),
                "display_name": item.get("DisplayName"),
            }
            for item in payload
        ]

        return services

    def get_service_audit_logs(
        self,
        resource_id: int,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Get service action audit logs."""
        logs = self.db.execute(
            text(
                """
                SELECT id, service_name, action, previous_state, new_state,
                       result, created_at
                FROM ops_windows_service_logs
                WHERE resource_id = :resource_id
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"resource_id": resource_id, "limit": limit, "offset": offset},
        ).mappings().all()
        return [
            {
                "id": log["id"],
                "service_name": log["service_name"],
                "action": log["action"],
                "previous_state": log["previous_state"],
                "new_state": log["new_state"],
                "result": log["result"],
                "created_at": log["created_at"].isoformat() if log["created_at"] else None,
            }
            for log in logs
        ]

    # ========================================================================
    # File Operations
    # ========================================================================

    def execute_file_operation(
        self,
        resource_id: int,
        operation: str,
        file_path: str,
        target_path: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Execute Windows file operation."""
        # Validate resource exists
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)

        # Validate operation
        if operation not in ("read", "write", "delete", "list", "upload", "download"):
            raise AppException("Invalid file operation", status_code=400)

        commands = {
            "list": f"Get-ChildItem -LiteralPath {file_path!r} | Select-Object Name,Length,LastWriteTime | ConvertTo-Json -Compress",
            "read": f"Get-Content -LiteralPath {file_path!r} -Raw",
            "delete": f"Remove-Item -LiteralPath {file_path!r} -Force",
        }
        if operation not in commands:
            raise AppException("Windows file upload/download requires the dedicated file transfer service", status_code=501)
        execution = self.execute_command(resource_id, commands[operation], user_id=user_id)
        if not execution.get("success"):
            raise AppException(execution.get("error_message") or "File operation failed", status_code=502)
        result = {
            "success": True,
            "operation": operation,
            "file_path": file_path,
            "message": execution.get("result") or "ok",
        }

        # Log file operation
        log = OpsWindowsFileAuditLog(
            resource_id=resource_id,
            user_id=user_id,
            operation=operation,
            file_path=file_path,
            target_path=target_path,
            result="success",
        )
        self.db.add(log)
        self.db.commit()

        return result

    def get_rdp_connection(self, resource_id: int) -> dict[str, Any]:
        """Return RDP connection metadata and .rdp file content."""
        resource = self.db.get(CloudResource, resource_id)
        if not resource:
            raise AppException("Resource not found", status_code=404)
        if (resource.os_type or "").lower() != "windows":
            raise AppException("所选主机不是 Windows", status_code=400)
        pair = (self.db.query(OpsWindowsManagement, OpsHostCredential)
                .join(OpsHostCredential, OpsHostCredential.id == OpsWindowsManagement.credential_id)
                .filter(OpsWindowsManagement.resource_id == resource_id,
                        OpsHostCredential.resource_id == resource_id, OpsHostCredential.status == "active")
                .order_by((OpsWindowsManagement.management_type == "rdp").desc(), OpsWindowsManagement.id)
                .first())
        if not pair:
            raise AppException("此主机尚未配置可用的 Windows 凭据", status_code=404)
        management, credential = pair
        host = self._resource_host(resource)
        port = management.rdp_port or credential.rdp_port or credential.port or 3389
        username = credential.username
        if credential.domain:
            username = f"{credential.domain}\\{username}"
        if any(char in str(value) for value in (host, username) for char in "\r\n\x00"):
            raise AppException("连接地址或用户名包含无效字符", status_code=400)
        rdp_content = "\n".join(
            [
                f"full address:s:{host}:{port}",
                f"username:s:{username}",
                "prompt for credentials:i:1",
                "authentication level:i:2",
                "enablecredsspsupport:i:1",
                "screen mode id:i:2",
                "use multimon:i:0",
                "",
            ]
        )
        return {
            "host": host,
            "port": port,
            "username": username,
            "filename": f"{resource.instance_name or resource.instance_id}.rdp",
            "rdp": rdp_content,
        }

    def get_file_audit_logs(
        self,
        resource_id: int,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Get file operation audit logs."""
        logs = self.db.execute(
            text(
                """
                SELECT id, operation, file_path, target_path, file_size,
                       result, created_at
                FROM ops_windows_file_audit_logs
                WHERE resource_id = :resource_id
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"resource_id": resource_id, "limit": limit, "offset": offset},
        ).mappings().all()
        return [
            {
                "id": log["id"],
                "operation": log["operation"],
                "file_path": log["file_path"],
                "target_path": log["target_path"],
                "file_size": log["file_size"],
                "result": log["result"],
                "created_at": log["created_at"].isoformat() if log["created_at"] else None,
            }
            for log in logs
        ]

    # ========================================================================
    # Helper Methods
    # ========================================================================

    @staticmethod
    def _analyze_command_risk(command: str) -> str:
        """Analyze command risk level."""
        dangerous_keywords = [
            "rm ", "del ", "format", "fdisk", "dd", "mkfs",
            "shutdown", "reboot", "powershell -EncodedCommand",
            "reg delete", "net user", "taskkill /f"
        ]

        command_lower = command.lower()
        for keyword in dangerous_keywords:
            if keyword in command_lower:
                return "critical"

        if any(k in command_lower for k in ["copy", "move", "rename"]):
            return "high"

        return "normal"
