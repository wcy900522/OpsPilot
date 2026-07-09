"""Release management service."""
from typing import Optional, List
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from app.models.release_process import ReleaseStrategy, ReleaseProcess
from app.models.release_history import ReleaseHistory
from app.core.exceptions import AppException


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ReleaseService:
    """Service for release management."""

    # Release strategy operations
    @staticmethod
    def create_strategy(
        db: Session,
        name: str,
        strategy_type: str,
        config: Optional[dict] = None,
        description: Optional[str] = None,
        is_builtin: bool = False,
    ) -> ReleaseStrategy:
        """Create a release strategy."""
        existing = db.scalar(select(ReleaseStrategy).where(ReleaseStrategy.name == name))
        if existing:
            raise AppException(400, "策略名称已存在")

        strategy = ReleaseStrategy(
            name=name,
            strategy_type=strategy_type,
            config=config,
            description=description,
            is_builtin=is_builtin,
        )
        db.add(strategy)
        db.commit()
        db.refresh(strategy)
        return strategy

    @staticmethod
    def get_strategy(db: Session, strategy_id: int) -> Optional[ReleaseStrategy]:
        """Get strategy by ID."""
        return db.scalar(select(ReleaseStrategy).where(ReleaseStrategy.id == strategy_id))

    @staticmethod
    def list_strategies(db: Session) -> List[ReleaseStrategy]:
        """List all strategies."""
        return db.scalars(select(ReleaseStrategy)).all()

    # Release process operations
    @staticmethod
    def create_release(
        db: Session,
        application_id: int,
        environment_id: int,
        created_by: int,
        release_type: Optional[str] = None,
        strategy_id: Optional[int] = None,
        pipeline_id: Optional[int] = None,
        release_notes: Optional[str] = None,
        version: Optional[str] = None,
        branch: Optional[str] = None,
        build_number: Optional[str] = None,
        status: str = "pending",
        approval_status: str = "pending",
        rollback_status: str = "none",
        started_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None,
        duration_seconds: Optional[int] = None,
        config: Optional[dict] = None,
    ) -> ReleaseProcess:
        """Create a new release."""
        release = ReleaseProcess(
            application_id=application_id,
            environment_id=environment_id,
            release_type=release_type,
            strategy_id=strategy_id,
            pipeline_id=pipeline_id,
            created_by=created_by,
            release_notes=release_notes,
            version=version,
            branch=branch,
            build_number=build_number,
            status=status,
            approval_status=approval_status,
            rollback_status=rollback_status,
            started_at=started_at,
            completed_at=completed_at,
            duration_seconds=duration_seconds,
            config=config,
        )
        db.add(release)
        db.commit()
        db.refresh(release)

        # Record creation in history
        ReleaseService.add_history(
            db=db,
            release_id=release.id,
            action="create",
            actor_id=created_by,
            status=status,
            message="发布单已创建",
        )

        return release

    @staticmethod
    def get_release(db: Session, release_id: int) -> Optional[ReleaseProcess]:
        """Get release by ID."""
        return db.scalar(select(ReleaseProcess).where(ReleaseProcess.id == release_id))

    @staticmethod
    def list_releases(
        db: Session,
        application_id: Optional[int] = None,
        environment_id: Optional[int] = None,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[List[ReleaseProcess], int]:
        """List releases with filtering."""
        query = select(ReleaseProcess)

        if application_id:
            query = query.where(ReleaseProcess.application_id == application_id)
        if environment_id:
            query = query.where(ReleaseProcess.environment_id == environment_id)
        if status:
            query = query.where(ReleaseProcess.status == status)

        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        releases = db.scalars(query.order_by(ReleaseProcess.id.desc()).offset(skip).limit(limit)).all()
        return releases, total

    @staticmethod
    def approve_release(
        db: Session,
        release_id: int,
        approved_by: int,
    ) -> ReleaseProcess:
        """Approve a release."""
        release = ReleaseService.get_release(db, release_id)
        if not release:
            raise AppException("发布单不存在", status_code=404)

        if release.approval_status != "pending":
            raise AppException("该发布单已被处理", status_code=400)

        release.approval_status = "approved"
        release.approved_by = approved_by
        db.commit()

        # Record approval in history
        ReleaseService.add_history(
            db=db,
            release_id=release_id,
            action="approve",
            actor_id=approved_by,
            status="approved",
            message="发布已批准",
        )

        return release

    @staticmethod
    def reject_release(
        db: Session,
        release_id: int,
        rejected_by: Optional[int] = None,
        message: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> ReleaseProcess:
        """Reject a release."""
        release = ReleaseService.get_release(db, release_id)
        if not release:
            raise AppException("发布单不存在", status_code=404)

        if release.approval_status != "pending":
            raise AppException("该发布单已被处理", status_code=400)

        release.approval_status = "rejected"
        release.status = "cancelled"
        db.commit()

        # Record rejection in history
        ReleaseService.add_history(
            db=db,
            release_id=release_id,
            action="reject",
            actor_id=rejected_by,
            status="rejected",
            message=message or reason or "发布已拒绝",
        )

        return release

    @staticmethod
    def execute_release(
        db: Session,
        release_id: int,
        executed_by: int,
    ) -> ReleaseProcess:
        """Execute/start a release."""
        release = ReleaseService.get_release(db, release_id)
        if not release:
            raise AppException("发布单不存在", status_code=404)

        if release.approval_status != "approved":
            raise AppException("发布单未经批准", status_code=400)

        release.status = "executing"
        release.started_at = utcnow()
        db.commit()

        # Record execution start
        ReleaseService.add_history(
            db=db,
            release_id=release_id,
            action="execute",
            actor_id=executed_by,
            status="executing",
            message="发布已启动",
        )

        return release

    @staticmethod
    def complete_release(
        db: Session,
        release_id: int,
        status: str = "success",
        message: Optional[str] = None,
    ) -> ReleaseProcess:
        """Mark release as completed."""
        release = ReleaseService.get_release(db, release_id)
        if not release:
            raise AppException("发布单不存在", status_code=404)

        release.status = status
        release.completed_at = utcnow()

        if release.started_at:
            duration = (release.completed_at - release.started_at).total_seconds()
            release.duration_seconds = int(duration)

        db.commit()

        # Record completion
        ReleaseService.add_history(
            db=db,
            release_id=release_id,
            action="complete",
            actor_id=None,
            status=status,
            message=message or f"发布已{('成功' if status == 'success' else '失败')}",
        )

        return release

    @staticmethod
    def cancel_release(
        db: Session,
        release_id: int,
        cancelled_by: Optional[int] = None,
        message: Optional[str] = None,
    ) -> ReleaseProcess:
        """Cancel a release."""
        release = ReleaseService.get_release(db, release_id)
        if not release:
            raise AppException("发布单不存在", status_code=404)

        if release.status not in ["pending", "executing"]:
            raise AppException("该发布单不能取消", status_code=400)

        release.status = "cancelled"
        db.commit()

        # Record cancellation
        ReleaseService.add_history(
            db=db,
            release_id=release_id,
            action="cancel",
            actor_id=cancelled_by,
            status="cancelled",
            message=message or "发布已取消",
        )

        return release

    @staticmethod
    def start_release(db: Session, release_id: int, executed_by: Optional[int] = None) -> ReleaseProcess:
        """Compatibility wrapper for starting a release without an approval gate."""
        release = ReleaseService.get_release(db, release_id)
        if not release:
            raise AppException("发布单不存在", status_code=404)
        release.status = "executing"
        release.started_at = utcnow()
        db.commit()
        ReleaseService.add_history(
            db=db,
            release_id=release_id,
            action="execute",
            actor_id=executed_by,
            status="executing",
            message="发布已启动",
        )
        db.refresh(release)
        return release

    @staticmethod
    def rollback_release(
        db: Session,
        release_id: int,
        rolled_back_by: Optional[int] = None,
        message: Optional[str] = None,
    ) -> ReleaseProcess:
        """Mark a release as rolled back."""
        release = ReleaseService.get_release(db, release_id)
        if not release:
            raise AppException("发布单不存在", status_code=404)
        release.status = "rolled_back"
        release.rollback_status = "succeeded"
        release.completed_at = utcnow()
        db.commit()
        ReleaseService.add_history(
            db=db,
            release_id=release_id,
            action="rollback",
            actor_id=rolled_back_by,
            status="rolled_back",
            message=message or "发布已回滚",
        )
        db.refresh(release)
        return release

    # Release history operations
    @staticmethod
    def add_history(
        db: Session,
        release_id: int,
        action: str,
        actor_id: Optional[int] = None,
        status: Optional[str] = None,
        message: Optional[str] = None,
        details: Optional[dict] = None,
    ) -> ReleaseHistory:
        """Add entry to release history."""
        history = ReleaseHistory(
            release_process_id=release_id,
            action=action,
            actor_id=actor_id,
            status=status,
            message=message,
            details=details,
        )
        db.add(history)
        db.commit()
        db.refresh(history)
        return history

    @staticmethod
    def get_release_history(db: Session, release_id: int) -> List[ReleaseHistory]:
        """Get all history entries for a release."""
        return db.scalars(
            select(ReleaseHistory)
            .where(ReleaseHistory.release_process_id == release_id)
            .order_by(ReleaseHistory.created_at.asc())
        ).all()
