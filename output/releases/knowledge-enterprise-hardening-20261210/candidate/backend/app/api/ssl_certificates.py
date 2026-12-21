"""Domain SSL certificate management within the monitoring center."""
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
from app.core.exceptions import AppException
from app.database.session import get_db
from app.models.ssl_certificate import SslCertificate
from app.models.user import User
from app.schemas.common import ApiResponse, Page, ok
from app.schemas.ssl_certificate import CertificateInput, CertificateOut, CertificateStatus
from app.services import ssl_certificate_service as service

router = APIRouter(prefix="/monitoring/certificates", tags=["域名 SSL 证书"])


def locked_certificate(db: Session, certificate_id: int) -> SslCertificate:
    try:
        row = db.scalar(select(SslCertificate).where(SslCertificate.id == certificate_id).with_for_update(nowait=True))
    except OperationalError as exc:
        db.rollback()
        raise AppException("证书正在检测或更新，请稍后重试", status_code=409) from exc
    if row is None:
        raise AppException("证书监控不存在", status_code=404)
    return row


def snapshot(row):
    return {key: getattr(row, key) for key in (
        "domain", "port", "enabled", "warning_days", "critical_days", "check_interval_hours", "probe_status",
    )}


def save_input(db, row, payload, actor_id):
    try:
        service.apply_input(db, row, payload, actor_id)
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        db.rollback()
        raise AppException("该域名和端口已存在证书监控", status_code=409) from exc


@router.get("", response_model=ApiResponse[Page[CertificateOut]])
def list_certificates(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = Query(None, max_length=253), status: CertificateStatus | None = None,
    db: Session = Depends(get_db), _: User = Depends(require_permission("monitor", "view")),
):
    now = service.utcnow()
    conditions = []
    if keyword:
        pattern = f"%{keyword}%"
        conditions.append(or_(SslCertificate.domain.ilike(pattern), SslCertificate.name.ilike(pattern), SslCertificate.owner.ilike(pattern)))
    if status:
        conditions.append(service.status_expression(now, dialect=db.get_bind().dialect.name) == status)
    total = db.scalar(select(func.count()).select_from(SslCertificate).where(*conditions)) or 0
    rows = db.scalars(select(SslCertificate).where(*conditions).order_by(
        SslCertificate.not_after.asc().nullsfirst(), SslCertificate.id,
    ).offset((page - 1) * page_size).limit(page_size)).all()
    return ok(Page.create([service.certificate_out(row, now) for row in rows], total, page, page_size))


@router.get("/{certificate_id}", response_model=ApiResponse[CertificateOut])
def get_certificate(
    certificate_id: int, db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    row = db.get(SslCertificate, certificate_id)
    if row is None:
        raise AppException("证书监控不存在", status_code=404)
    return ok(service.certificate_out(row))


@router.post("", response_model=ApiResponse[CertificateOut])
def create_certificate(
    payload: CertificateInput, request: Request, db: Session = Depends(get_db),
    user: User = Depends(require_permission("monitor", "edit")),
):
    row = SslCertificate(created_by=user.id)
    save_input(db, row, payload, user.id)
    record_audit_change(request, entity="ssl_certificate", entity_id=row.id, before=None, after=snapshot(row))
    # Creation schedules an immediate inspection; the dedicated scheduler owns
    # external notification delivery. Manual inspection is also available.
    return ok(service.certificate_out(row))


@router.put("/{certificate_id}", response_model=ApiResponse[CertificateOut])
def update_certificate(
    certificate_id: int, payload: CertificateInput, request: Request,
    db: Session = Depends(get_db), user: User = Depends(require_permission("monitor", "edit")),
):
    row = locked_certificate(db, certificate_id)
    before = snapshot(row)
    save_input(db, row, payload, user.id)
    record_audit_change(request, entity="ssl_certificate", entity_id=row.id, before=before, after=snapshot(row))
    return ok(service.certificate_out(row))


@router.post("/{certificate_id}/check", response_model=ApiResponse[CertificateOut])
def check_certificate(
    certificate_id: int, request: Request, db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "edit")),
):
    row = locked_certificate(db, certificate_id)
    before = snapshot(row)
    service.check_certificate(db, row)
    record_audit_change(request, entity="ssl_certificate", entity_id=row.id, before=before, after=snapshot(row))
    return ok(service.certificate_out(row))


@router.delete("/{certificate_id}", response_model=ApiResponse[dict])
def delete_certificate(
    certificate_id: int, request: Request, db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "edit")),
):
    row = locked_certificate(db, certificate_id)
    before = snapshot(row)
    row.enabled = False
    service.sync_alert(db, row, service.utcnow())
    db.delete(row)
    db.commit()
    record_audit_change(request, entity="ssl_certificate", entity_id=certificate_id, before=before, after=None)
    return ok({"deleted": True})
