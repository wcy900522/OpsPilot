"""File management API endpoints."""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.database.session import get_db
from app.models.user import User
from app.models.operations import OpsFileAuditLog
from app.schemas.common import ApiResponse, ok
from app.services.ssh_connection import SSHConnectionManager
from app.services.sftp_service import SFTPService
from app.core.exceptions import AppException
from datetime import datetime

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ops", tags=["运维中心 Operations"])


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
        password = encryption_service.decrypt(credential.password_encrypted)
        ssh_manager = SSHConnectionManager(
            host=host,
            port=credential.ssh_port or credential.port or 22,
            username=credential.username,
            password=password,
        )
    else:
        private_key = encryption_service.decrypt(credential.private_key_encrypted)
        ssh_manager = SSHConnectionManager(
            host=host,
            port=credential.ssh_port or credential.port or 22,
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
    except Exception as e:
        logger.error(f"Error listing files: {e}")
        raise AppException(f"Failed to list files: {str(e)}", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


@router.post(
    "/files/upload",
    response_model=ApiResponse[dict],
    summary="上传文件",
)
async def upload_file(
    resource_id: int = Query(...),
    credential_id: int = Query(...),
    path: str = Query("/", description="目标目录"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ops", "file_manage")),
):
    """Upload file."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        file_content = await file.read()
        remote_path = f"{path.rstrip('/')}/{file.filename}"

        size = sftp_service.upload_file(remote_path, file_content)

        log_file_operation(
            db, user.id, resource_id, "upload", remote_path
        )

        return ok({
            "name": file.filename,
            "size": size,
            "path": remote_path,
        })
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise AppException(f"Upload failed: {str(e)}", status_code=500)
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
):
    """Download file."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        content = sftp_service.download_file(path)

        log_file_operation(
            db, user.id, resource_id, "download", path
        )

        return {
            "content": content.decode("utf-8", errors="replace"),
            "size": len(content),
        }
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Download failed: {e}")
        raise AppException(f"Download failed: {str(e)}", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()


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
):
    """Delete file or directory."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        sftp_service.delete(path, recursive=recursive)

        log_file_operation(
            db, user.id, resource_id, "delete", path
        )

        return ok({"message": "File deleted"})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Delete failed: {e}")
        raise AppException(f"Delete failed: {str(e)}", status_code=500)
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
):
    """Move or rename file."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        sftp_service.rename(source, target)

        log_file_operation(
            db, user.id, resource_id, "move", f"{source} -> {target}"
        )

        return ok({"message": "File moved"})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Move failed: {e}")
        raise AppException(f"Move failed: {str(e)}", status_code=500)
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
):
    """Create directory."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        sftp_service.mkdir(path, mode)

        log_file_operation(
            db, user.id, resource_id, "mkdir", path
        )

        return ok({"message": "Directory created"})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"mkdir failed: {e}")
        raise AppException(f"mkdir failed: {str(e)}", status_code=500)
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
):
    """Compress file or directory."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        archive_path = sftp_service.compress(path, fmt)

        log_file_operation(
            db, user.id, resource_id, "compress", f"{path} -> {archive_path}"
        )

        return ok({"path": archive_path})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Compress failed: {e}")
        raise AppException(f"Compress failed: {str(e)}", status_code=500)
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
):
    """Extract archive."""
    sftp_service = None
    try:
        sftp_service = get_sftp_service(resource_id, credential_id, db, user)
        count = sftp_service.extract(path, output)

        log_file_operation(
            db, user.id, resource_id, "extract", path
        )

        return ok({"extracted_count": count})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"Extract failed: {e}")
        raise AppException(f"Extract failed: {str(e)}", status_code=500)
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

        return ok({"message": "Permissions updated", "mode": normalized_mode})
    except AppException:
        raise
    except Exception as e:
        logger.error(f"chmod failed: {e}")
        raise AppException(f"chmod failed: {str(e)}", status_code=500)
    finally:
        if sftp_service is not None:
            sftp_service.close()
