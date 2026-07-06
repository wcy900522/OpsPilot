"""ArgoCD 管理 API"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime
import uuid

from app.api.deps import get_db
from app.api.deps import get_current_user
from app.schemas.base import ApiResponse
from app.models.argocd_management import ArgoCDApp, ArgoCDSync

argocd_router = APIRouter(prefix="/argocd", tags=["ArgoCD管理"])

@argocd_router.get("/apps", summary="获取 ArgoCD 应用列表")
async def list_argocd_apps(db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    apps = db.query(ArgoCDApp).all()
    return ApiResponse(data={"apps": apps})

@argocd_router.get("/apps/{app_name}", summary="获取应用详情")
async def get_argocd_app(app_name: str, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    app = db.query(ArgoCDApp).filter(ArgoCDApp.app_name == app_name).first()
    if not app:
        return ApiResponse(code=404, message="应用不存在")
    return ApiResponse(data={"app": app})

@argocd_router.post("/apps/{app_name}/sync", summary="同步应用")
async def sync_argocd_app(app_name: str, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    app = db.query(ArgoCDApp).filter(ArgoCDApp.app_name == app_name).first()
    if not app:
        return ApiResponse(code=404, message="应用不存在")

    sync = ArgoCDSync(
        id=str(uuid.uuid4()),
        app_id=app.id,
        sync_type="manual",
        status="running",
        start_time=datetime.utcnow()
    )
    db.add(sync)
    db.commit()
    return ApiResponse(code=0, message="应用已同步", data={"sync_id": sync.id})

@argocd_router.post("/apps/{app_name}/rollback", summary="回滚应用")
async def rollback_argocd_app(app_name: str, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    app = db.query(ArgoCDApp).filter(ArgoCDApp.app_name == app_name).first()
    if not app:
        return ApiResponse(code=404, message="应用不存在")

    app.sync_status = "Synced"
    app.updated_at = datetime.utcnow()
    db.commit()
    return ApiResponse(code=0, message="应用已回滚")

@argocd_router.get("/apps/{app_name}/history", summary="获取应用同步历史")
async def get_app_sync_history(app_name: str, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    app = db.query(ArgoCDApp).filter(ArgoCDApp.app_name == app_name).first()
    if not app:
        return ApiResponse(code=404, message="应用不存在")

    history = db.query(ArgoCDSync).filter(ArgoCDSync.app_id == app.id).order_by(ArgoCDSync.created_at.desc()).all()
    return ApiResponse(data={"history": history})
