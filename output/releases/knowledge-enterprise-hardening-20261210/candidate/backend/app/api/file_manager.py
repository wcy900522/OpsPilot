"""File management API endpoints."""
from __future__ import annotations

import logging
import os
import tempfile
from pathlib import PurePosixPath
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.user import User
from app.models.operations import OpsFileAuditLog
from app.schemas.common import ApiResponse, ok
from app.services.ssh_connection import SSHConnectionManager
from app.services.sftp_service import SFTPService
from app.core.exceptions import AppException
from app.core.audit_change import record_audit_change
from app.core.config import settings
from datetime import datetime

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


class _PrivateDownloadResponse(FileResponse):
    """Remove the temporary copy even when a client disconnects mid-send."""

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            try:
                os.unlink(self.path)
            except FileNotFoundError:
                pass
            except OSError:
                logger.exception("Failed to remove private SFTP download file")


def _record_file_action(request: Request, *, resource_id: int, action: str, **details: object) -> None:
    """Record an external file action without retaining path or file content."""
    record_audit_change(
        request,
        entity="ops_file_action",
        entity_id=resource_id,
        before=None,
        after={"action": action, "resource_id": resource_id, **details},
    )


def get_sftp_service(resource_id: int, credential_id: int, db: Session, user: User) -> SFTPService:
    """Get SFTP service for a resource."""
    from app.models.cloud_resource import CloudResource
    from app.models.operations import OpsHostCredential
    from app.services.credential_encryption import CredentialEncryptionService
    from app.services.rbac_service import RBACService

    # Object-level authorization: coarse ops:file_manage is not enough — the
    # user must hold a per-resource "file" grant (or be admin) for THIS server,
    # otherwise any operator could read/write files on any host.
    RBACService.require_resource_access(db, user, resource_id, "file")

    # Get resource and credential
    resource = db.query(CloudResource).filter_by(id=resource_id).first()
    if not resource:
        raise AppException("Resource not found", status_code=404)

    credential = db.query(OpsHostCredential).filter_by(
        id=credential_id, resource_id=resource_id
    ).first()
    if not credential:
        raise AppException("Credential not found", status_code=404)

    # Get connection info
    host = resource.private_ip or resource.public_ip
    if not host:
        raise AppException("Resource has no IP address", status_code=400)

    # Create SSH manager and SFTP service
    encryption_service = CredentialEncryptionService()
    if credential.auth_type == "password":
        password = encryption_service.decrypt(credential.secret_source.password_encrypted)
        ssh_manager = SSHConnectionManager(
            host=host,
            port=credential.resolve_ssh_port(),
            username=credential.username,
            password=password,
        )
    else:
        private_key = encryption_service.decrypt(credential.secret_source.private_key_encrypted)
        ssh_manager = SSHConnectionManager(
            host=host,
            port=credential.resolve_ssh_port(),
            username=credential.username,
            private_key=private_key,
        )

    if not ssh_manager.connect():
        raise AppException("Failed to connect to server", status_code=503)

    return SFTPService(ssh_manager.client)


def log_file_operation(
    db: Session,
    user_id: int,
    resource_id: int,
    operation: str,
    path: str,
    result: str = "success",
    client_ip: Optional[str] = None,
) -> None:
    """Log file operation for audit."""
    try:
        audit_log = OpsFileAuditLog(
            user_id=user_id,
            resource_id=resource_id,
            operation=operation,
            path=path,
            result=result,
            client_ip=client_ip,
        )
        db.add(audit_log)
        db.commit()
    except Exception as e:
        logger.error(f"Failed to log file operation: {e}")


@router.get(
    "/files/list",
    response_model=ApiResponse[dict],
    summary="文件列表",
)
def list_files(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query("/", description="目录路径"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
):
    """List files in directory."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        current_path, files = sftp_service.list_files(path)

        log_file_operation(
            db, user.id, resource_id, "list", path, client_ip=None
        )

        return ok({
            "path": current_path,
            "entries": [f.to_dict() for f in files],
        })
    except AppException:
        raise
    except Exception as exc:
        logger.exception("SFTP list failed (%s)", type(exc).__name__)
        raise AppException("文件列表读取失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


@router.post(
    "/files/upload",
    response_model=ApiResponse[dict],
    summary="上传文件",
)
def upload_file(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query("/", description="目标目录"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
    request: Request = None,
):
    """Upload file."""
    sftp_service = None
    try:
        # FastAPI runs this synchronous endpoint in its worker pool, including
        # the SQLAlchemy and SFTP calls below. UploadFile is already backed by
        # a bounded in-memory/disk spool; inspect its size without copying it
        # into one large Python bytes object.
        file.file.seek(0, os.SEEK_END)
        file_size = file.file.tell()
        file.file.seek(0)
        if file_size > settings.sftp_max_transfer_bytes:
            raise AppException("文件超过允许的传输大小", status_code=413)
        # Reject an oversized body before decrypting credentials or opening a
        # remote connection.  This keeps a trivial oversized upload from being
        # used to consume a scarce SSH connection slot.
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        remote_path = f"{path.rstrip('/')}/{file.filename}"

        size = sftp_service.upload_fileobj(
            remote_path, file.file, max_bytes=settings.sftp_max_transfer_bytes,
        )

        log_file_operation(
            db, user.id, resource_id, "upload", remote_path
        )
        _record_file_action(request, resource_id=resource_id, action="upload", size=size)

        return ok({
            "name": file.filename,
            "size": size,
            "path": remote_path,
        })
    except AppException:
        raise
    except ValueError:
        logger.warning("SFTP upload rejected by transfer limit")
        raise AppException("文件超过允许的传输大小", status_code=413)
    except Exception as exc:
        logger.exception("SFTP upload failed (%s)", type(exc).__name__)
        raise AppException("文件上传失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


@router.get(
    "/files/download",
    summary="下载文件",
)
def download_file(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query(..., description="文件路径"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
    request: Request = None,
):
    """Download file."""
    sftp_service = None
    temp_path = None
    response_ready = False
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        temp_fd, temp_path = tempfile.mkstemp(prefix="opspilot-sftp-download-")
        os.close(temp_fd)
        size = sftp_service.download_file_to_path(path, temp_path, max_bytes=settings.sftp_max_transfer_bytes)

        log_file_operation(
            db, user.id, resource_id, "download", path
        )
        _record_file_action(request, resource_id=resource_id, action="download", size=size)

        filename = PurePosixPath(path).name or "download"
        response = _PrivateDownloadResponse(
            path=temp_path,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}",
                "Cache-Control": "no-store",
            },
        )
        response_ready = True
        return response
    except AppException:
        raise
    except ValueError as exc:
        # ValueError is used for the explicit transfer ceiling as well as
        # invalid remote paths.  Never reflect path or transport details.
        logger.warning("SFTP download rejected (%s)", type(exc).__name__)
        raise AppException("文件下载请求不被允许", status_code=413)
    except Exception as exc:
        logger.exception("SFTP download failed (%s)", type(exc).__name__)
        raise AppException("文件下载失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()
        if not response_ready and temp_path is not None:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass


@router.post(
    "/files/remove",
    response_model=ApiResponse[dict],
    summary="删除文件",
)
def delete_file(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query(...),
    recursive: bool = Query(False, description="递归删除"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
    request: Request = None,
):
    """Delete file or directory."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        sftp_service.delete(path, recursive=recursive)

        log_file_operation(
            db, user.id, resource_id, "delete", path
        )
        _record_file_action(request, resource_id=resource_id, action="delete", recursive=recursive)

        return ok({"message": "File deleted"})
    except AppException:
        raise
    except Exception as exc:
        logger.exception("SFTP delete failed (%s)", type(exc).__name__)
        raise AppException("文件删除失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


@router.post(
    "/files/move",
    response_model=ApiResponse[dict],
    summary="移动/重命名文件",
)
def move_file(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    source: str = Query(...),
    target: str = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
    request: Request = None,
):
    """Move or rename file."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        sftp_service.rename(source, target)

        log_file_operation(
            db, user.id, resource_id, "move", f"{source} -> {target}"
        )
        _record_file_action(request, resource_id=resource_id, action="move")

        return ok({"message": "File moved"})
    except AppException:
        raise
    except Exception as exc:
        logger.exception("SFTP move failed (%s)", type(exc).__name__)
        raise AppException("文件移动失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


@router.post(
    "/files/mkdir",
    response_model=ApiResponse[dict],
    summary="创建目录",
)
def mkdir(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query(...),
    mode: int = Query(493, description="权限 (755 = 493)"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
    request: Request = None,
):
    """Create directory."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        sftp_service.mkdir(path, mode)

        log_file_operation(
            db, user.id, resource_id, "mkdir", path
        )
        _record_file_action(request, resource_id=resource_id, action="mkdir", mode=mode)

        return ok({"message": "Directory created"})
    except AppException:
        raise
    except Exception as exc:
        logger.exception("SFTP mkdir failed (%s)", type(exc).__name__)
        raise AppException("创建目录失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


@router.post(
    "/files/compress",
    response_model=ApiResponse[dict],
    summary="压缩文件",
)
def compress_files(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query(...),
    fmt: str = Query("tar.gz", description="压缩格式"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
    request: Request = None,
):
    """Compress file or directory."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        archive_path = sftp_service.compress(path, fmt)

        log_file_operation(
            db, user.id, resource_id, "compress", f"{path} -> {archive_path}"
        )
        _record_file_action(request, resource_id=resource_id, action="compress", format=fmt)

        return ok({"path": archive_path})
    except AppException:
        raise
    except Exception as exc:
        logger.exception("SFTP compress failed (%s)", type(exc).__name__)
        raise AppException("文件压缩失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


@router.post(
    "/files/extract",
    response_model=ApiResponse[dict],
    summary="解压文件",
)
def extract_files(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query(...),
    output: Optional[str] = Query(None, description="解压目录"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
    request: Request = None,
):
    """Extract archive."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        count = sftp_service.extract(path, output)

        log_file_operation(
            db, user.id, resource_id, "extract", path
        )
        _record_file_action(request, resource_id=resource_id, action="extract", extracted_count=count)

        return ok({"extracted_count": count})
    except AppException:
        raise
    except Exception as exc:
        logger.exception("SFTP extract failed (%s)", type(exc).__name__)
        raise AppException("文件解压失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


@router.post(
    "/files/chmod",
    response_model=ApiResponse[dict],
    summary="修改文件权限",
)
def chmod_file(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query(...),
    mode: str = Query(..., pattern="^[0-7]{3,4}$", description="八进制权限，如 644 或 0755"),
    recursive: bool = Query(False, description="递归修改目录权限"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
    request: Request = None,
):
    """Change remote file or directory permissions."""
    sftp_service = None
    try:
        normalized_mode = mode[-3:]
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        sftp_service.chmod(path, int(normalized_mode, 8), recursive=recursive)

        log_file_operation(
            db, user.id, resource_id, "chmod", f"{path} -> {normalized_mode}"
        )
        _record_file_action(
            request, resource_id=resource_id, action="chmod",
            mode=normalized_mode, recursive=recursive,
        )

        return ok({"message": "Permissions updated", "mode": normalized_mode})
    except AppException:
        raise
    except Exception as exc:
        logger.exception("SFTP chmod failed (%s)", type(exc).__name__)
        raise AppException("文件权限修改失败", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()
