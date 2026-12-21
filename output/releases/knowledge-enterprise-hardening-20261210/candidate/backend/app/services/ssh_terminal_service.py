"""SSH terminal and file management service."""
from __future__ import annotations

import io
import os
import stat
import time
from pathlib import Path
from typing import Any, Optional

import paramiko
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.operations import OpsCommandAuditUnified, OpsSessionUnified
from app.services.credential_encryption import CredentialEncryptionService
from app.services.ssh_connection import apply_tofu_host_key_policy, load_private_key


class SSHConnectionPool:
    """Simple SSH connection pool for terminal sessions."""

    def __init__(self):
        self.connections = {}

    def get_connection(self, host: str, port: int, username: str, password: str, key: Optional[str] = None) -> paramiko.SSHClient:
        """Get or create SSH connection."""
        key_id = f"{host}:{port}:{username}"

        if key_id in self.connections:
            conn = self.connections[key_id]
            # Test if connection is still alive
            try:
                conn.exec_command("echo")
                return conn
            except:
                del self.connections[key_id]

        # Create new connection
        client = paramiko.SSHClient()
        apply_tofu_host_key_policy(client)

        try:
            if key:
                # Key-based authentication
                pkey = load_private_key(key)
                client.connect(host, port=port, username=username, pkey=pkey, timeout=5)
            else:
                # Password authentication
                client.connect(host, port=port, username=username, password=password, timeout=5)

            self.connections[key_id] = client
            return client
        except Exception as e:
            raise AppException(f"SSH connection failed: {str(e)}", status_code=500)

    def close_connection(self, host: str, port: int, username: str):
        """Close a connection."""
        key_id = f"{host}:{port}:{username}"
        if key_id in self.connections:
            try:
                self.connections[key_id].close()
            except:
                pass
            del self.connections[key_id]


# Global pool
ssh_pool = SSHConnectionPool()


class SSHTerminalService:
    """SSH terminal and file management service."""

    def __init__(self, db: Session):
        self.db = db
        self.encryption = CredentialEncryptionService()

    # ========================================================================
    # SSH Command Execution
    # ========================================================================

    def execute_command(
        self,
        session_id: str,
        resource_id: int,
        credential_id: int,
        command: str,
        host: str,
        port: int,
        user_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Execute command on SSH server."""
        from app.models.operations import OpsHostCredential
        from app.models.cloud_resource import CloudResource

        # Get credential
        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        # Decrypt credentials
        password = None
        private_key = None

        if credential.secret_source.password_encrypted:
            password = self.encryption.decrypt(credential.secret_source.password_encrypted)
        elif credential.secret_source.private_key_encrypted:
            private_key = self.encryption.decrypt(credential.secret_source.private_key_encrypted)
        else:
            raise AppException("No valid credentials found", status_code=400)

        # Get SSH connection
        try:
            client = ssh_pool.get_connection(
                host=host,
                port=credential.resolve_ssh_port(port),
                username=credential.username,
                password=password,
                key=private_key,
            )
        except Exception as e:
            raise AppException(f"Connection failed: {str(e)}", status_code=500)

        # Execute command
        try:
            started_at = time.perf_counter()
            stdin, stdout, stderr = client.exec_command(command, timeout=30)
            result = stdout.read().decode('utf-8', errors='ignore')
            error = stderr.read().decode('utf-8', errors='ignore')
            exit_code = stdout.channel.recv_exit_status()
            execution_time_ms = int((time.perf_counter() - started_at) * 1000)

            # Analyze risk level
            risk_level = self._analyze_command_risk(command)
            session = (
                self.db.query(OpsSessionUnified)
                .filter(OpsSessionUnified.session_id == session_id)
                .first()
                if session_id
                else None
            )

            # Log command
            log = OpsCommandAuditUnified(
                session_id=session.id if session else None,
                user_id=user_id,
                resource_id=resource_id,
                command_type="shell",
                command=command,
                result=result or error,
                exit_code=exit_code,
                execution_time_ms=execution_time_ms,
                risk_level=risk_level,
            )
            self.db.add(log)
            self.db.commit()

            return {
                "success": True,
                "command": command,
                "result": result,
                "error": error,
                "exit_code": exit_code,
                "risk_level": risk_level,
            }
        except Exception as e:
            return {
                "success": False,
                "command": command,
                "error": str(e),
                "exit_code": -1,
            }

    def _analyze_command_risk(self, command: str) -> str:
        """Analyze command risk level."""
        dangerous_keywords = [
            "rm -rf", "dd if=", "mkfs", "fdisk", "format",
            "shutdown -h", "shutdown -r", "reboot", "poweroff",
            "> /etc/", "> /sys/", "> /proc/",
            "sudo rm", "sudo dd", "sudo mkfs",
        ]

        critical_keywords = [
            "rm -rf /", "dd if=/dev/zero", ":(){ :|: & };:",  # fork bomb
        ]

        command_lower = command.lower()

        for keyword in critical_keywords:
            if keyword in command_lower:
                return "critical"

        for keyword in dangerous_keywords:
            if keyword in command_lower:
                return "high"

        if any(k in command_lower for k in ["rm", "del", "mv", "chmod", "chown"]):
            return "high"

        if any(k in command_lower for k in ["grep", "find", "sed", "awk", "cat", "ls"]):
            return "normal"

        return "normal"

    # ========================================================================
    # SFTP File Operations
    # ========================================================================

    def list_directory(
        self,
        resource_id: int,
        credential_id: int,
        path: str,
        host: str,
        port: int,
    ) -> dict[str, Any]:
        """List directory contents via SFTP."""
        from app.models.operations import OpsHostCredential

        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        password = None
        private_key = None

        if credential.secret_source.password_encrypted:
            password = self.encryption.decrypt(credential.secret_source.password_encrypted)
        elif credential.secret_source.private_key_encrypted:
            private_key = self.encryption.decrypt(credential.secret_source.private_key_encrypted)

        try:
            client = paramiko.SSHClient()
            apply_tofu_host_key_policy(client)

            if private_key:
                pkey = load_private_key(private_key)
                client.connect(host, port=credential.resolve_ssh_port(port), username=credential.username, pkey=pkey)
            else:
                client.connect(host, port=credential.resolve_ssh_port(port), username=credential.username, password=password)

            sftp = client.open_sftp()
            entries = sftp.listdir_attr(path)

            files = []
            for entry in entries:
                files.append({
                    "name": entry.filename,
                    "size": entry.st_size,
                    "modified": entry.st_mtime,
                    "is_dir": stat.S_ISDIR(entry.st_mode),
                    "permissions": oct(entry.st_mode)[-3:],
                })

            sftp.close()
            client.close()

            return {
                "success": True,
                "path": path,
                "files": files,
            }
        except Exception as e:
            return {
                "success": False,
                "path": path,
                "error": str(e),
            }

    def upload_file(
        self,
        resource_id: int,
        credential_id: int,
        remote_path: str,
        file_content: bytes,
        host: str,
        port: int,
        user_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Upload file via SFTP."""
        from app.models.operations import OpsHostCredential

        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        password = None
        private_key = None

        if credential.secret_source.password_encrypted:
            password = self.encryption.decrypt(credential.secret_source.password_encrypted)
        elif credential.secret_source.private_key_encrypted:
            private_key = self.encryption.decrypt(credential.secret_source.private_key_encrypted)

        try:
            client = paramiko.SSHClient()
            apply_tofu_host_key_policy(client)

            if private_key:
                pkey = load_private_key(private_key)
                client.connect(host, port=credential.resolve_ssh_port(port), username=credential.username, pkey=pkey)
            else:
                client.connect(host, port=credential.resolve_ssh_port(port), username=credential.username, password=password)

            sftp = client.open_sftp()
            sftp.putfo(io.BytesIO(file_content), remote_path)
            sftp.close()
            client.close()

            return {
                "success": True,
                "message": f"File uploaded to {remote_path}",
                "remote_path": remote_path,
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
            }

    def download_file(
        self,
        resource_id: int,
        credential_id: int,
        remote_path: str,
        host: str,
        port: int,
        user_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Download file via SFTP."""
        from app.models.operations import OpsHostCredential

        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        password = None
        private_key = None

        if credential.secret_source.password_encrypted:
            password = self.encryption.decrypt(credential.secret_source.password_encrypted)
        elif credential.secret_source.private_key_encrypted:
            private_key = self.encryption.decrypt(credential.secret_source.private_key_encrypted)

        try:
            client = paramiko.SSHClient()
            apply_tofu_host_key_policy(client)

            if private_key:
                pkey = load_private_key(private_key)
                client.connect(host, port=credential.resolve_ssh_port(port), username=credential.username, pkey=pkey)
            else:
                client.connect(host, port=credential.resolve_ssh_port(port), username=credential.username, password=password)

            sftp = client.open_sftp()
            file_obj = io.BytesIO()
            sftp.getfo(remote_path, file_obj)
            file_obj.seek(0)
            sftp.close()
            client.close()

            return {
                "success": True,
                "message": f"File downloaded from {remote_path}",
                "remote_path": remote_path,
                "file_size": file_obj.getbuffer().nbytes,
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
            }

    def delete_file(
        self,
        resource_id: int,
        credential_id: int,
        remote_path: str,
        host: str,
        port: int,
        user_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Delete file via SFTP."""
        from app.models.operations import OpsHostCredential

        credential = self.db.get(OpsHostCredential, credential_id)
        if not credential:
            raise AppException("Credential not found", status_code=404)

        password = None
        private_key = None

        if credential.secret_source.password_encrypted:
            password = self.encryption.decrypt(credential.secret_source.password_encrypted)
        elif credential.secret_source.private_key_encrypted:
            private_key = self.encryption.decrypt(credential.secret_source.private_key_encrypted)

        try:
            client = paramiko.SSHClient()
            apply_tofu_host_key_policy(client)

            if private_key:
                pkey = load_private_key(private_key)
                client.connect(host, port=credential.resolve_ssh_port(port), username=credential.username, pkey=pkey)
            else:
                client.connect(host, port=credential.resolve_ssh_port(port), username=credential.username, password=password)

            sftp = client.open_sftp()
            sftp.remove(remote_path)
            sftp.close()
            client.close()

            return {
                "success": True,
                "message": f"File deleted: {remote_path}",
                "remote_path": remote_path,
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
            }
