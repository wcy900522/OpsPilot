"""Reusable SSH identities, explicitly bound to inventory resources."""
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
from app.core.exceptions import AppException
from app.database.session import get_db
from app.models.cloud_resource import CloudResource
from app.models.operations import OpsHostCredential, OpsSharedSshCredential
from app.models.user import User
from app.schemas.common import ok
from app.services.credential_encryption import CredentialEncryptionService
from app.services.rbac_service import RBACService
from app.services.server_resource_filter import server_resource_condition

router = APIRouter(prefix="/ops/shared-ssh", tags=["共享 SSH 凭据"])
manage = require_permission("ops", "credential_manage")


class SecretInput(BaseModel):
    secret: SecretStr = Field(min_length=1, max_length=65536)


class ProfileInput(SecretInput):
    name: str = Field(min_length=1, max_length=128)
    username: str = Field(min_length=1, max_length=128)
    auth_type: Literal["password", "private_key"]

    @field_validator("name", "username")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("名称和用户名不能为空")
        return value.strip()


class BindInput(BaseModel):
    resource_ids: list[int] = Field(min_length=1, max_length=100)
    port: int = Field(default=22, ge=1, le=65535)


def metadata(profile):
    return {"id":profile.id, "name":profile.name, "username":profile.username, "auth_type":profile.auth_type}


def visible_profiles(user):
    query = select(OpsSharedSshCredential)
    if user.role != "admin":
        query = query.where(OpsSharedSshCredential.owner_id == user.id)
    return query


def locked_profile(db, user, profile_id):
    profile = db.scalar(visible_profiles(user).where(OpsSharedSshCredential.id == profile_id).with_for_update())
    if profile is None:
        raise AppException("共享凭据不存在或不可管理", status_code=404)
    return profile


def set_secret(profile, secret):
    value = secret.get_secret_value()
    if profile.auth_type == "private_key":
        from app.services.ssh_connection import load_private_key
        try:
            load_private_key(value)
        except Exception:
            raise AppException("无法解析 SSH 私钥", status_code=422) from None
    encrypted = CredentialEncryptionService().encrypt(value)
    if profile.auth_type == "password":
        profile.password_encrypted = encrypted
    else:
        profile.private_key_encrypted = encrypted


@router.get("")
def profiles(db: Session = Depends(get_db), user: User = Depends(manage)):
    return ok([metadata(p) for p in db.scalars(visible_profiles(user).order_by(OpsSharedSshCredential.id))])


@router.post("")
def create_profile(body: ProfileInput, request: Request, db: Session = Depends(get_db), user: User = Depends(manage)):
    profile = OpsSharedSshCredential(owner_id=user.id, name=body.name, username=body.username, auth_type=body.auth_type)
    set_secret(profile, body.secret)
    db.add(profile)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppException("共享凭据名称已存在", status_code=409) from None
    record_audit_change(request, entity="shared_ssh", entity_id=profile.id, before=None, after=metadata(profile))
    return ok(metadata(profile))


@router.put("/{profile_id}/secret")
def rotate(profile_id: int, body: SecretInput, request: Request, db: Session = Depends(get_db), user: User = Depends(manage)):
    profile = locked_profile(db, user, profile_id)
    set_secret(profile, body.secret)
    db.commit()
    record_audit_change(request, entity="shared_ssh", entity_id=profile_id, before=None, after={"rotated": True})
    return ok(metadata(profile))


@router.post("/{profile_id}/bindings")
def bind(profile_id: int, body: BindInput, request: Request, db: Session = Depends(get_db), user: User = Depends(manage)):
    profile = locked_profile(db, user, profile_id)
    ids = sorted(set(body.resource_ids))
    for resource_id in ids:
        RBACService.require_resource_access(db, user, resource_id, "admin")
    targets = db.scalars(select(CloudResource.id).where(server_resource_condition(), CloudResource.id.in_(ids))).all()
    if len(targets) != len(ids):
        raise AppException("所选资源中包含不可用主机", status_code=400)
    existing = {c.resource_id:c for c in db.scalars(select(OpsHostCredential).where(
        OpsHostCredential.resource_id.in_(ids), OpsHostCredential.username == profile.username))}
    if any(c.shared_ssh_id != profile_id for c in existing.values()):
        raise AppException("部分主机已配置同名账号，未更改绑定", status_code=409)
    for resource_id in ids:
        credential = existing.get(resource_id)
        if credential is None:
            credential = OpsHostCredential(resource_id=resource_id, shared_ssh_id=profile_id,
                                           username=profile.username, protocol="ssh", auth_type=profile.auth_type)
            db.add(credential)
        credential.port = credential.ssh_port = body.port
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppException("绑定发生冲突，请刷新后重试", status_code=409) from None
    record_audit_change(request, entity="shared_ssh_binding", entity_id=profile_id, before=None,
                        after={"resource_ids":ids, "port":body.port})
    return ok({"resource_ids":ids})


@router.delete("/{profile_id}")
def delete_profile(profile_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(manage)):
    profile = locked_profile(db, user, profile_id)
    if db.scalar(select(OpsHostCredential.id).where(OpsHostCredential.shared_ssh_id == profile.id).limit(1)):
        raise AppException("请先从已绑定主机的凭据管理中移除该绑定", status_code=409)
    db.delete(profile)
    db.commit()
    record_audit_change(request, entity="shared_ssh", entity_id=profile_id, before={"id":profile_id}, after=None)
    return ok({"deleted":True})
