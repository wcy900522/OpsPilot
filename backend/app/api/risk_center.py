"""风险中心 API"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import uuid

from app.api.deps import get_db
from app.models.risk_center import RiskAsset, RiskLevel
from app.api.deps import get_current_user
from app.schemas.base import ApiResponse

risk_router = APIRouter(prefix="/risk-center", tags=["风险中心"])

@risk_router.get("/assets", summary="获取风险资产列表")
async def get_risk_assets(
    skip: int = 0,
    limit: int = 20,
    risk_level: str = None,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """获取风险资产列表"""
    query = db.query(RiskAsset)

    if risk_level:
        query = query.filter(RiskAsset.risk_level == risk_level)

    assets = query.offset(skip).limit(limit).all()
    total = db.query(RiskAsset).count()

    return ApiResponse(data={
        "items": assets,
        "total": total,
        "skip": skip,
        "limit": limit
    })

@risk_router.post("/assess", summary="执行风险评估")
async def assess_risks(
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """执行风险评估"""
    # 实现风险评估逻辑
    return ApiResponse(
        code=0,
        message="风险评估已执行",
        data={"status": "success"}
    )

@risk_router.get("/statistics", summary="获取风险统计")
async def get_risk_statistics(
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """获取风险统计"""
    high_risk = db.query(RiskAsset).filter(RiskAsset.risk_level == RiskLevel.HIGH).count()
    medium_risk = db.query(RiskAsset).filter(RiskAsset.risk_level == RiskLevel.MEDIUM).count()
    low_risk = db.query(RiskAsset).filter(RiskAsset.risk_level == RiskLevel.LOW).count()
    total = high_risk + medium_risk + low_risk

    return ApiResponse(data={
        "total": total,
        "high": high_risk,
        "medium": medium_risk,
        "low": low_risk
    })

@risk_router.get("/history", summary="获取风险历史")
async def get_risk_history(
    asset_id: str = None,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """获取风险历史"""
    from app.models.risk_center import RiskHistory

    query = db.query(RiskHistory)
    if asset_id:
        query = query.filter(RiskHistory.asset_id == asset_id)

    history = query.order_by(RiskHistory.created_at.desc()).offset(skip).limit(limit).all()
    total = query.count()

    return ApiResponse(data={
        "items": history,
        "total": total
    })
