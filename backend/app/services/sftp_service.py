"""SFTP file operations service for remote file management."""
from __future__ import annotations

import logging
import os
import shlex
import stat
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path
from typing import List, Optional, Tuple

import paramiko
from paramiko import SFTPClient, SSHClient

from app.core.config import settings

logger = logging.getLogger(__name__)


class SFTPFileInfo:
    """File/directory information."""

    def __init__(self, name: str, size: int, mode: int, is_dir: bool, mtime: int):
        self.name = name
        self.size = size
        self.mode = f"{oct(mode)[-3:]}"  # Extract rwx bits
        self.is_dir = is_dir
        self.mtime = mtime
        self.type = "directory" if is_dir else "file"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "type": self.type,
            "size": self.size,
            "mode": self.mode,
            "mtime": self.mtime,
        }


class SFTPService:
    """SFTP file operations service."""

    def __init__(self, ssh_client: SSHClient):
        """Initialize SFTP service.

        Args:
            ssh_client: Connected Paramiko SSHClient
        """
        self.ssh_client = ssh_client
        self.sftp: Optional[SFTPClient] = None
        try:
            transport = ssh_client.get_transport()
            self.sftp = paramiko.SFTPClient.from_transport(transport)
        except Exception as e:
            logger.error(f"Failed to open SFTP: {e}")
            raise

    def list_files(self, path: str = "/") -> Tuple[str, List[SFTPFileInfo]]:
        """List files in directory.

        Args:
            path: Remote directory path

        Returns:
            Tuple of (current_path, file_list)
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            # Normalize path
            path = self._normalize_path(path)
            stat_info = self.sftp.stat(path)
            if not stat.S_ISDIR(stat_info.st_mode):
                raise ValueError(f"Not a directory: {path}")

            files = []
            for item in self.sftp.listdir_attr(path):
                files.append(SFTPFileInfo(
                    name=item.filename,
                    size=item.st_size,
                    mode=item.st_mode,
                    is_dir=stat.S_ISDIR(item.st_mode),
                    mtime=int(item.st_atime) if item.st_atime else 0,
                ))

            return path, sorted(files, key=lambda x: (not x.is_dir, x.name))

        except Exception as e:
            logger.error(f"Error listing files: {e}")
            raise

    def upload_file(self, remote_path: str, data: bytes) -> int:
        """Upload file.

        Args:
            remote_path: Remote file path
            data: File content

        Returns:
            Bytes written
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            remote_path = self._normalize_path(remote_path)
            self.sftp.putfo(BytesIO(data), remote_path)
            return len(data)
        except Exception as e:
            logger.error(f"Upload failed: {e}")
            raise

    def upload_fileobj(self, remote_path: str, source, *, max_bytes: int | None = None) -> int:
        """Upload from a spooled file in small bounded reads."""
        if not self.sftp:
            raise RuntimeError("SFTP not connected")
        max_bytes = settings.sftp_max_transfer_bytes if max_bytes is None else max_bytes
        if max_bytes < 0:
            raise ValueError("max_bytes must not be negative")

        class _BoundedReader:
            def __init__(self):
                self.count = 0

            def read(self, requested):
                remaining = max_bytes - self.count
                chunk = source.read(min(requested, remaining + 1))
                self.count += len(chunk)
                if self.count > max_bytes:
                    raise ValueError("Upload exceeds the configured transfer limit")
                return chunk

        reader = _BoundedReader()
        self.sftp.putfo(reader, self._normalize_path(remote_path))
        return reader.count

    def download_file(self, remote_path: str, *, max_bytes: int | None = None) -> bytes:
        """Download file.

        Args:
            remote_path: Remote file path

        Returns:
            File content
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            remote_path = self._normalize_path(remote_path)
            # Safe-by-default for every caller, including get_file_content().
            # A caller may select a smaller bound but cannot make an
            # authenticated SFTP read unbounded by omitting this argument.
            max_bytes = settings.sftp_max_transfer_bytes if max_bytes is None else max_bytes
            if max_bytes < 0:
                raise ValueError("max_bytes must not be negative")
            # Check metadata before opening the transfer, then enforce the
            # limit again while reading.  Remote files may grow between stat()
            # and read(), so metadata alone is not a safe bound.
            if self.sftp.stat(remote_path).st_size > max_bytes:
                raise ValueError("Remote file exceeds the configured transfer limit")
            buffer = BytesIO()
            with self.sftp.open(remote_path, "rb") as remote_file:
                remaining = max_bytes
                while True:
                    chunk = remote_file.read(min(64 * 1024, remaining + 1))
                    if not chunk:
                        break
                    if len(chunk) > remaining:
                        raise ValueError("Remote file exceeds the configured transfer limit")
                    buffer.write(chunk)
                    remaining -= len(chunk)
            return buffer.getvalue()
        except Exception as e:
            logger.error(f"Download failed: {e}")
            raise

    def download_file_to_path(self, remote_path: str, local_path: str, *, max_bytes: int | None = None) -> int:
        """Copy a bounded remote file to an already allocated private local path.

        This keeps large downloads out of the API worker's heap. The caller
        owns and must remove ``local_path`` after the HTTP response completes.
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")
        remote_path = self._normalize_path(remote_path)
        max_bytes = settings.sftp_max_transfer_bytes if max_bytes is None else max_bytes
        if max_bytes < 0:
            raise ValueError("max_bytes must not be negative")
        if self.sftp.stat(remote_path).st_size > max_bytes:
            raise ValueError("Remote file exceeds the configured transfer limit")
        copied = 0
        with self.sftp.open(remote_path, "rb") as remote_file, open(local_path, "wb") as local_file:
            while True:
                chunk = remote_file.read(min(64 * 1024, max_bytes - copied + 1))
                if not chunk:
                    return copied
                copied += len(chunk)
                if copied > max_bytes:
                    raise ValueError("Remote file exceeds the configured transfer limit")
                local_file.write(chunk)

    def delete(self, path: str, recursive: bool = False) -> None:
        """Delete file or directory.

        Args:
            path: Remote path
            recursive: Recursively delete directory
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            path = self._normalize_path(path)
            stat_info = self.sftp.stat(path)

            if stat.S_ISDIR(stat_info.st_mode):
                if recursive:
                    self._rmtree(path)
                else:
                    self.sftp.rmdir(path)
            else:
                self.sftp.remove(path)
        except Exception as e:
            logger.error(f"Delete failed: {e}")
            raise

    def rename(self, old_path: str, new_path: str) -> None:
        """Rename/move file or directory.

        Args:
            old_path: Current path
            new_path: New path
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            old_path = self._normalize_path(old_path)
            new_path = self._normalize_path(new_path)
            self.sftp.rename(old_path, new_path)
        except Exception as e:
            logger.error(f"Rename failed: {e}")
            raise

    def mkdir(self, path: str, mode: int = 0o755) -> None:
        """Create directory.

        Args:
            path: Directory path
            mode: Directory permissions
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            path = self._normalize_path(path)
            self.sftp.mkdir(path, mode)
        except Exception as e:
            logger.error(f"mkdir failed: {e}")
            raise

    def chmod(self, path: str, mode: int, recursive: bool = False) -> None:
        """Change file permissions.

        Args:
            path: Remote path
            mode: Permission bits (octal)
            recursive: Apply recursively
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            path = self._normalize_path(path)
            stat_info = self.sftp.stat(path)

            if recursive and stat.S_ISDIR(stat_info.st_mode):
                self._chmod_recursive(path, mode)
            else:
                self.sftp.chmod(path, mode)
        except Exception as e:
            logger.error(f"chmod failed: {e}")
            raise

    def compress(self, path: str, fmt: str = "tar.gz") -> str:
        """Compress file or directory.

        Args:
            path: Source path
            fmt: Compression format ('tar', 'tar.gz')

        Returns:
            Archive path on remote server
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            if fmt not in {"tar", "tar.gz"}:
                raise ValueError("Unsupported archive format")
            path = self._normalize_path(path)
            base_name = os.path.basename(path.rstrip("/"))
            archive_name = f"{base_name}.{fmt}" if fmt else f"{base_name}.tar"
            archive_path = os.path.join(os.path.dirname(path), archive_name)

            tar_flag = "-czf" if fmt == "tar.gz" else "-cf"
            parent = os.path.dirname(path.rstrip("/")) or "/"
            command = (
                f"tar {tar_flag} {shlex.quote(archive_path)} "
                f"-C {shlex.quote(parent)} {shlex.quote(base_name)}"
            )
            _, stdout, stderr = self.ssh_client.exec_command(command, timeout=120)
            exit_code = stdout.channel.recv_exit_status()
            if exit_code != 0:
                raise RuntimeError(stderr.read().decode("utf-8", errors="replace"))

            return archive_path
        except Exception as e:
            logger.error(f"Compress failed: {e}")
            raise

    def extract(self, archive_path: str, output_dir: Optional[str] = None) -> int:
        """Extract archive.

        Args:
            archive_path: Archive file path
            output_dir: Extraction directory (default: same as archive)

        Returns:
            Number of files extracted
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            archive_path = self._normalize_path(archive_path)
            if not output_dir:
                output_dir = os.path.dirname(archive_path)
            output_dir = self._normalize_path(output_dir)

            self.sftp.mkdir(output_dir)
        except OSError:
            pass
        try:
            command = (
                f"tar -tf {shlex.quote(archive_path)} | wc -l && "
                f"tar -xf {shlex.quote(archive_path)} -C {shlex.quote(output_dir)}"
            )
            _, stdout, stderr = self.ssh_client.exec_command(command, timeout=120)
            output = stdout.read().decode("utf-8", errors="replace").strip().splitlines()
            exit_code = stdout.channel.recv_exit_status()
            if exit_code != 0:
                raise RuntimeError(stderr.read().decode("utf-8", errors="replace"))
            return int(output[0]) if output and output[0].isdigit() else 0
        except Exception as e:
            logger.error(f"Extract failed: {e}")
            raise

    def get_file_content(self, path: str, encoding: str = "utf-8") -> str:
        """Get text file content.

        Args:
            path: Remote file path
            encoding: File encoding

        Returns:
            File content as string
        """
        if not self.sftp:
            raise RuntimeError("SFTP not connected")

        try:
            data = self.download_file(path)
            return data.decode(encoding, errors="replace")
        except Exception as e:
            logger.error(f"Failed to get content: {e}")
            raise

    def _normalize_path(self, path: str) -> str:
        """Normalize path to an absolute path and reject directory traversal."""
        path = (path or "").strip()
        if not path:
            path = "/"
        if not path.startswith("/"):
            path = "/" + path
        # Reject traversal segments so a caller cannot escape the intended
        # directory via ``..`` regardless of the (absolute) prefix supplied.
        if any(segment == ".." for segment in path.split("/")):
            raise ValueError(f"Illegal path traversal: {path}")
        return path

    def _rmtree(self, path: str) -> None:
        """Recursively remove directory."""
        if not self.sftp:
            return

        try:
            for item in self.sftp.listdir_attr(path):
                item_path = os.path.join(path, item.filename)
                if stat.S_ISDIR(item.st_mode):
                    self._rmtree(item_path)
                else:
                    self.sftp.remove(item_path)
            self.sftp.rmdir(path)
        except Exception as e:
            logger.error(f"Error removing directory: {e}")
            raise

    def _chmod_recursive(self, path: str, mode: int) -> None:
        """Recursively change permissions."""
        if not self.sftp:
            return

        try:
            self.sftp.chmod(path, mode)
            stat_info = self.sftp.stat(path)
            if stat.S_ISDIR(stat_info.st_mode):
                for item in self.sftp.listdir_attr(path):
                    item_path = os.path.join(path, item.filename)
                    self._chmod_recursive(item_path, mode)
        except Exception as e:
            logger.error(f"Error changing permissions: {e}")
            raise

    def close(self) -> None:
        """Close the SFTP channel and the underlying SSH transport.

        The service owns a dedicated ``SSHClient`` (see ``get_sftp_service``);
        closing only the SFTP channel would leak the SSH connection, so the
        underlying client is closed here as well.
        """
        if self.sftp:
            try:
                self.sftp.close()
            except Exception as e:  # noqa: BLE001 - best-effort cleanup
                logger.debug(f"Error closing SFTP channel: {e}")
            finally:
                self.sftp = None
        if self.ssh_client:
            try:
                self.ssh_client.close()
            except Exception as e:  # noqa: BLE001 - best-effort cleanup
                logger.debug(f"Error closing SSH client: {e}")
