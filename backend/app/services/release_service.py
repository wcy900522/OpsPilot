"""Release management service."""
from typing import Optional, List
from sqlalchemy import select, func, update
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from app.models.release_process import ReleaseStrategy, ReleaseProcess
from app.models.release_history import ReleaseHistory
from app.models.strategy_management import StrategyRule
from app.models.user import User
from app.core.exceptions import AppException


def utcnow() -> datetime:
    """Return an aware UTC instant for ``DateTime(timezone=True)`` columns."""
    return datetime.now(timezone.utc)


def duration_seconds_between(started_at: datetime, completed_at: datetime) -> int:
    """Calculate a non-negative elapsed duration across supported SQL dialects.

    PostgreSQL preserves timezone information for ``DateTime(timezone=True)``
    while SQLite returns naive datetimes.  Existing records may therefore carry
    either representation; treating naive values as UTC keeps duration
    calculations deterministic during the cross-dialect test path.
    """
    def as_utc(value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    return max(0, int((as_utc(completed_at) - as_utc(started_at)).total_seconds()))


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
        policy = ReleaseService.configured_approval_steps(db, strategy_id)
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
            approval_policy_snapshot=policy,
            approval_step_index=0,
            approval_decisions=[],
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
    def configured_approval_steps(db: Session, strategy_id: int | None) -> list[dict]:
        """Normalize only trusted strategy policy, never release-local config."""
        if strategy_id is None:
            return []
        strategy = ReleaseService.get_strategy(db, strategy_id)
        if strategy is None:
            raise AppException("发布策略不存在", status_code=404)
        strategy_config = strategy.config if strategy and isinstance(strategy.config, dict) else {}
        steps = strategy_config.get("approval_steps")
        if steps is None and isinstance(strategy_config.get("approval"), dict):
            steps = strategy_config["approval"].get("steps")
        if steps is None:
            rules = db.scalars(
                select(StrategyRule).where(
                    StrategyRule.strategy_id == strategy.id,
                    StrategyRule.rule_type == "approval_gate",
                    StrategyRule.is_enabled.is_(True),
                ).order_by(StrategyRule.priority, StrategyRule.id)
            ).all()
            if rules:
                steps = [{"name": rule.rule_name, **(rule.action or {})} for rule in rules]
        if steps is None:
            return []
        if not isinstance(steps, list) or len(steps) > 16 or any(not isinstance(step, dict) for step in steps):
            raise AppException("发布策略审批步骤配置不合法", status_code=422)
        normalized = []
        for index, step in enumerate(steps, start=1):
            role = step.get("role") or step.get("approver_role")
            person = step.get("approver") or step.get("approved_by")
            if role is not None and (not isinstance(role, str) or not role.strip()):
                raise AppException("发布策略审批角色不合法", status_code=422)
            if person is not None and not isinstance(person, (str, int)):
                raise AppException("发布策略审批人不合法", status_code=422)
            normalized.append({
                "name": str(step.get("name") or step.get("title") or f"Step {index}")[:128],
                "role": role.strip() if role else None,
                "approver": str(person) if person is not None else None,
            })
        return normalized

    @staticmethod
    def approval_steps(db: Session, release: ReleaseProcess) -> list[dict]:
        """Use the policy frozen when the release was created."""
        if release.approval_policy_snapshot is not None:
            return release.approval_policy_snapshot
        # Display compatibility only: legacy strategy releases are rejected
        # by approve/execute because their creation-time policy is unknowable.
        return ReleaseService.configured_approval_steps(db, release.strategy_id)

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

        if release.status != "pending":
            raise AppException("发布单状态不允许审批", status_code=409)
        if release.approval_policy_snapshot is None and release.strategy_id is not None:
            raise AppException("旧发布单缺少创建时的审批策略快照，请重新创建", status_code=409)
        steps = ReleaseService.approval_steps(db, release)
        current_index = release.approval_step_index or 0
        decisions = release.approval_decisions or []
        if current_index != len(decisions) or current_index > len(steps):
            raise AppException("审批进度不一致，禁止继续", status_code=409)
        approver = db.get(User, approved_by)
        if not approver or not approver.is_active:
            raise AppException("审批人已失效", status_code=403)
        if steps:
            if current_index >= len(steps):
                raise AppException("全部审批步骤已完成", status_code=409)
            if any(decision.get("approver_id") == approved_by for decision in decisions):
                raise AppException("同一审批人不能完成多个审批步骤", status_code=403)
            step = steps[current_index]
            required_role = step.get("role")
            required_person = step.get("approver")
            if required_role and approver.role != required_role:
                raise AppException("审批人角色不符合审批规则", status_code=403)
            if required_person and str(required_person) not in {str(approver.id), approver.username}:
                raise AppException("审批人不符合审批规则", status_code=403)
            decisions = [*decisions, {
                "step": current_index + 1,
                "approver_id": approved_by,
                "decided_at": utcnow().isoformat(),
            }]
        next_index = current_index + 1 if steps else 0
        finished = next_index == len(steps)
        claimed = db.execute(
            update(ReleaseProcess)
            .where(
                ReleaseProcess.id == release_id,
                ReleaseProcess.status == "pending",
                ReleaseProcess.approval_status == "pending",
                ReleaseProcess.approval_step_index == current_index,
            )
            .values(
                approval_step_index=next_index,
                approval_decisions=decisions,
                approval_status="approved" if finished else "pending",
                approved_by=approved_by if finished else None,
            )
        )
        if claimed.rowcount != 1:
            db.rollback()
            raise AppException("审批步骤已被其他请求处理", status_code=409)
        db.add(ReleaseHistory(
            release_process_id=release_id,
            action="approve" if finished else "approve_step",
            actor_id=approved_by,
            status="approved" if finished else "pending",
            message="发布已批准" if finished else f"审批步骤 {next_index}/{len(steps)} 已批准",
            details={"step": next_index, "step_count": len(steps)},
        ))
        db.commit()
        db.refresh(release)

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
        if release.status != "pending":
            raise AppException("发布单状态不允许拒绝", status_code=409)
        if release.approval_policy_snapshot is None and release.strategy_id is not None:
            raise AppException("旧发布单缺少创建时的审批策略快照，请重新创建", status_code=409)
        steps = ReleaseService.approval_steps(db, release)
        current_index = release.approval_step_index or 0
        if steps and current_index < len(steps):
            approver = db.get(User, rejected_by) if rejected_by else None
            if not approver or not approver.is_active:
                raise AppException("审批人已失效", status_code=403)
            step = steps[current_index]
            if step.get("role") and approver.role != step["role"]:
                raise AppException("审批人角色不符合审批规则", status_code=403)
            if step.get("approver") and step["approver"] not in {str(approver.id), approver.username}:
                raise AppException("审批人不符合审批规则", status_code=403)
        claimed = db.execute(
            update(ReleaseProcess)
            .where(
                ReleaseProcess.id == release_id,
                ReleaseProcess.status == "pending",
                ReleaseProcess.approval_status == "pending",
                ReleaseProcess.approval_step_index == current_index,
            )
            .values(approval_status="rejected", status="cancelled")
        )
        if claimed.rowcount != 1:
            db.rollback()
            raise AppException("审批步骤已被其他请求处理", status_code=409)
        db.add(ReleaseHistory(
            release_process_id=release_id,
            action="reject",
            actor_id=rejected_by,
            status="rejected",
            message=message or reason or "发布已拒绝",
            details={"step": current_index + 1 if steps else 0},
        ))
        db.commit()
        db.refresh(release)

        return release

    @staticmethod
    def execute_release(
        db: Session,
        release_id: int,
        executed_by: Optional[int],
    ) -> ReleaseProcess:
        """Execute/start a release."""
        release = ReleaseService.get_release(db, release_id)
        if not release:
            raise AppException("发布单不存在", status_code=404)

        if not release.pipeline_id:
            raise AppException("发布单未关联可执行流水线", status_code=409)
        if release.approval_policy_snapshot is None and release.strategy_id is not None:
            raise AppException("旧发布单缺少审批策略快照，禁止执行", status_code=409)
        steps = ReleaseService.approval_steps(db, release)
        if (release.approval_step_index or 0) != len(steps) or len(release.approval_decisions or []) != len(steps):
            raise AppException("审批步骤尚未全部完成", status_code=409)
        claimed = db.execute(
            update(ReleaseProcess)
            .where(
                ReleaseProcess.id == release_id,
                ReleaseProcess.status == "pending",
                ReleaseProcess.approval_status == "approved",
            )
            .values(status="executing", started_at=utcnow())
        )
        if claimed.rowcount != 1:
            db.rollback()
            raise AppException("发布单已执行或尚未批准", status_code=409)
        db.commit()
        db.refresh(release)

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
            release.duration_seconds = duration_seconds_between(
                release.started_at, release.completed_at
            )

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
        """Compatibility entrypoint subject to the same approval and claim gate."""
        return ReleaseService.execute_release(db, release_id, executed_by)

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
