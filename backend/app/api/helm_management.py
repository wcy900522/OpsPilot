"""Helm 管理 API"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime
import uuid

from app.api.deps import get_db
from app.api.deps import get_current_user
from app.schemas.base import ApiResponse
from app.models.helm_management import HelmRepository, HelmChart, HelmRelease, HelmHistory

helm_router = APIRouter(prefix="/helm", tags=["Helm管理"])

@helm_router.get("/repositories", summary="获取 Helm 仓库列表")
async def list_repositories(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    repos = db.query(HelmRepository).all()
    return ApiResponse(data={"repositories": repos})

@helm_router.post("/repositories", summary="添加 Helm 仓库")
async def add_repository(repo_data: dict, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    repo = HelmRepository(id=str(uuid.uuid4()), **repo_data)
    db.add(repo)
    db.commit()
    return ApiResponse(code=0, message="仓库已添加", data={"id": repo.id})

@helm_router.get("/charts", summary="获取 Chart 列表")
async def list_charts(skip: int = 0, limit: int = 20, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    charts = db.query(HelmChart).offset(skip).limit(limit).all()
    total = db.query(HelmChart).count()
    return ApiResponse(data={"charts": charts, "total": total})

@helm_router.post("/releases/install", summary="安装 Release")
async def install_release(release_data: dict, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    release = HelmRelease(id=str(uuid.uuid4()), **release_data)
    db.add(release)
    db.commit()
    return ApiResponse(code=0, message="Release 已安装", data={"id": release.id})

@helm_router.put("/releases/{release_name}", summary="升级 Release")
async def upgrade_release(release_name: str, upgrade_data: dict, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    release = db.query(HelmRelease).filter(HelmRelease.release_name == release_name).first()
    if not release:
        return ApiResponse(code=404, message="Release 不存在")

    for key, value in upgrade_data.items():
        setattr(release, key, value)
    release.updated_at = datetime.utcnow()
    db.commit()
    return ApiResponse(code=0, message="Release 已升级")

@helm_router.delete("/releases/{release_name}", summary="卸载 Release")
async def uninstall_release(release_name: str, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    release = db.query(HelmRelease).filter(HelmRelease.release_name == release_name).first()
    if not release:
        return ApiResponse(code=404, message="Release 不存在")

    db.delete(release)
    db.commit()
    return ApiResponse(code=0, message="Release 已卸载")

@helm_router.get("/releases/{release_name}/history", summary="获取 Release 历史")
async def get_release_history(release_name: str, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    release = db.query(HelmRelease).filter(HelmRelease.release_name == release_name).first()
    if not release:
        return ApiResponse(code=404, message="Release 不存在")

    history = db.query(HelmHistory).filter(HelmHistory.release_id == release.id).order_by(HelmHistory.created_at.desc()).all()
    return ApiResponse(data={"history": history})

@helm_router.post("/releases/{release_name}/rollback", summary="回滚 Release")
async def rollback_release(release_name: str, revision: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    release = db.query(HelmRelease).filter(HelmRelease.release_name == release_name).first()
    if not release:
        return ApiResponse(code=404, message="Release 不存在")

    release.status = "deployed"
    release.updated_at = datetime.utcnow()
    db.commit()
    return ApiResponse(code=0, message="Release 已回滚")
