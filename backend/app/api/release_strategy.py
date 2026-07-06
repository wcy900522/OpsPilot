"""发布策略 API"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime

from app.api.deps import get_db
from app.api.deps import get_current_user
from app.schemas.base import ApiResponse
from app.models.release_strategy import ReleaseStrategy, StrategyExecution

strategy_router = APIRouter(prefix="/release-strategy", tags=["发布策略"])

@strategy_router.get("/list", summary="获取策略列表")
async def list_strategies(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """获取所有发布策略"""
    strategies = db.query(ReleaseStrategy).offset(skip).limit(limit).all()
    total = db.query(ReleaseStrategy).count()

    return ApiResponse(data={
        "items": strategies,
        "total": total
    })

@strategy_router.post("/create", summary="创建策略")
async def create_strategy(
    strategy_data: dict,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """创建发布策略"""
    import uuid

    strategy = ReleaseStrategy(
        id=str(uuid.uuid4()),
        **strategy_data
    )
    db.add(strategy)
    db.commit()

    return ApiResponse(
        code=0,
        message="策略已创建",
        data={"id": strategy.id}
    )

@strategy_router.post("/{strategy_id}/execute", summary="执行策略发布")
async def execute_strategy(
    strategy_id: str,
    release_id: str,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """执行策略发布"""
    import uuid

    execution = StrategyExecution(
        id=str(uuid.uuid4()),
        strategy_id=strategy_id,
        release_id=release_id,
        status="pending",
        created_at=datetime.utcnow()
    )
    db.add(execution)
    db.commit()

    return ApiResponse(
        code=0,
        message="发布已启动",
        data={"execution_id": execution.id}
    )

@strategy_router.get("/{strategy_id}/progress", summary="获取发布进度")
async def get_execution_progress(
    strategy_id: str,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """获取策略执行进度"""
    execution = db.query(StrategyExecution).filter(
        StrategyExecution.strategy_id == strategy_id
    ).order_by(StrategyExecution.created_at.desc()).first()

    if not execution:
        return ApiResponse(code=404, message="执行记录不存在")

    return ApiResponse(data={
        "status": execution.status,
        "progress": execution.progress,
        "current_stage": execution.current_stage,
        "total_stages": execution.total_stages
    })
