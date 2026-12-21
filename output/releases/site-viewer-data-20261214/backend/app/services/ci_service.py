"""CI/CD platform and pipeline service."""
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional, List

from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.ci_platform import CIPlatform, Pipeline
from app.models.environment import Environment
from app.models.pipeline_build import PipelineBuild
from app.models.release_history import ReleaseHistory
from app.models.release_process import ReleaseProcess
from app.models.user import User
from app.providers.ci.base import Build
from app.schemas.cicd import (
    ReleaseItem,
    ReleaseApprovalFlowItem,
    ReleaseStatisticsData,
    ReleaseStatsSummary,
    ReleaseStatusDistribution,
    ReleaseTopItem,
    ReleaseTrendPoint,
)
from app.schemas.common import Page
from app.core.crypto import encrypt
from app.core.exceptions import AppException
from app.services.observation_window import preceding_day
from app.services.notification_sender import guard_external_url
from app.services.release_service import ReleaseService


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CIService:
    """Service for CI/CD platform and pipeline management."""

    TERMINAL_BUILD_STATUSES = {"success", "failed", "failure", "cancelled", "aborted"}
    RUNNING_BUILD_STATUSES = {"running", "building", "queued", "pending"}

    # CI Platform operations
    @staticmethod
    def create_platform(
        db: Session,
        name: str,
        platform_type: str,
        base_url: str,
        api_token: str,
        webhook_secret: Optional[str] = None,
        remark: Optional[str] = None,
    ) -> CIPlatform:
        """Create a new CI platform."""
        guard_external_url(base_url)
        existing = db.scalar(select(CIPlatform).where(CIPlatform.name == name))
        if existing:
            raise AppException("平台名称已存在", status_code=409)

        platform = CIPlatform(
            name=name,
            platform_type=platform_type.lower(),
            base_url=base_url,
            api_token=encrypt(api_token),
            webhook_secret=encrypt(webhook_secret),
            status="unknown",
            remark=remark,
        )
        db.add(platform)
        db.commit()
        db.refresh(platform)
        return platform

    @staticmethod
    def get_platform(db: Session, platform_id: int) -> Optional[CIPlatform]:
        """Get CI platform by ID."""
        return db.scalar(select(CIPlatform).where(CIPlatform.id == platform_id))

    @staticmethod
    def list_platforms(db: Session) -> List[CIPlatform]:
        """List all CI platforms."""
        return db.scalars(select(CIPlatform)).all()

    @staticmethod
    def platform_pipeline_counts(db: Session, platform_ids: list[int]) -> dict[int, int]:
        if not platform_ids:
            return {}
        rows = db.execute(
            select(Pipeline.ci_platform_id, func.count(Pipeline.id))
            .where(Pipeline.ci_platform_id.in_(platform_ids))
            .group_by(Pipeline.ci_platform_id)
        ).all()
        return {int(platform_id): int(count) for platform_id, count in rows}

    @staticmethod
    def update_platform(
        db: Session,
        platform_id: int,
        **kwargs,
    ) -> CIPlatform:
        """Update CI platform."""
        platform = CIService.get_platform(db, platform_id)
        if not platform:
            raise AppException("平台不存在", status_code=404)

        allowed_fields = {"name", "platform_type", "base_url", "api_token", "webhook_secret", "status", "remark"}
        for key, value in kwargs.items():
            if key in allowed_fields and value is not None:
                if key == "base_url":
                    guard_external_url(value)
                if key == "name":
                    existing = db.scalar(
                        select(CIPlatform).where(CIPlatform.name == value, CIPlatform.id != platform_id)
                    )
                    if existing:
                        raise AppException("平台名称已存在", status_code=409)
                if key == "platform_type":
                    value = value.lower()
                if key in {"api_token", "webhook_secret"}:
                    value = encrypt(value)
                setattr(platform, key, value)

        db.commit()
        db.refresh(platform)
        return platform

    @staticmethod
    def delete_platform(db: Session, platform_id: int) -> None:
        """Delete CI platform."""
        platform = CIService.get_platform(db, platform_id)
        if not platform:
            raise AppException("平台不存在", status_code=404)
        db.delete(platform)
        db.commit()

    # Pipeline operations
    @staticmethod
    def _ensure_application_scope(
        db: Session,
        *,
        application_id: Optional[int],
        environment_id: Optional[int],
    ) -> None:
        if application_id and not db.get(Application, application_id):
            raise AppException("应用不存在", status_code=404)
        if environment_id:
            env = db.get(Environment, environment_id)
            if not env:
                raise AppException("环境不存在", status_code=404)
            if application_id and env.application_id != application_id:
                raise AppException("环境不属于该应用", status_code=400)

    @staticmethod
    def _assert_unique_pipeline(
        db: Session,
        *,
        ci_platform_id: int,
        project_key: str,
        pipeline_key: str,
        exclude_id: Optional[int] = None,
    ) -> None:
        stmt = select(Pipeline).where(
            Pipeline.ci_platform_id == ci_platform_id,
            Pipeline.project_key == project_key,
            Pipeline.pipeline_key == pipeline_key,
        )
        if exclude_id:
            stmt = stmt.where(Pipeline.id != exclude_id)
        if db.scalar(stmt):
            raise AppException("同一平台下项目与流水线Key已存在", status_code=409)

    @staticmethod
    def create_pipeline(
        db: Session,
        ci_platform_id: Optional[int] = None,
        name: Optional[str] = None,
        pipeline_key: Optional[str] = None,
        project_key: Optional[str] = None,
        application_id: Optional[int] = None,
        environment_id: Optional[int] = None,
        default_branch: str = "main",
        platform_id: Optional[int] = None,
        **_: object,
    ) -> Pipeline:
        """Create a new pipeline."""
        ci_platform_id = ci_platform_id or platform_id
        if not ci_platform_id:
            raise AppException("CI平台不能为空", status_code=422)
        if not name or not pipeline_key:
            raise AppException("流水线名称和Key不能为空", status_code=422)
        platform = CIService.get_platform(db, ci_platform_id)
        if not platform:
            raise AppException("平台不存在", status_code=404)
        actual_project_key = (project_key or pipeline_key).strip()
        actual_pipeline_key = pipeline_key.strip()
        CIService._ensure_application_scope(
            db,
            application_id=application_id,
            environment_id=environment_id,
        )
        CIService._assert_unique_pipeline(
            db,
            ci_platform_id=ci_platform_id,
            project_key=actual_project_key,
            pipeline_key=actual_pipeline_key,
        )

        pipeline = Pipeline(
            ci_platform_id=ci_platform_id,
            application_id=application_id,
            environment_id=environment_id,
            name=name.strip(),
            project_key=actual_project_key,
            pipeline_key=actual_pipeline_key,
            default_branch=default_branch,
            status="active",
        )
        db.add(pipeline)
        db.commit()
        db.refresh(pipeline)
        return pipeline

    @staticmethod
    def get_pipeline(db: Session, pipeline_id: int) -> Optional[Pipeline]:
        """Get pipeline by ID."""
        return db.scalar(select(Pipeline).where(Pipeline.id == pipeline_id))

    @staticmethod
    def get_pipeline_by_keys(
        db: Session,
        *,
        ci_platform_id: int,
        project_key: Optional[str],
        pipeline_key: Optional[str],
    ) -> Optional[Pipeline]:
        stmt = select(Pipeline).where(Pipeline.ci_platform_id == ci_platform_id)
        if project_key:
            stmt = stmt.where(Pipeline.project_key == project_key)
        if pipeline_key:
            stmt = stmt.where(Pipeline.pipeline_key == pipeline_key)
        return db.scalar(stmt.order_by(Pipeline.id.desc()))

    @staticmethod
    def list_pipelines(
        db: Session,
        application_id: Optional[int] = None,
        environment_id: Optional[int] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[List[Pipeline], int]:
        """List pipelines with optional filtering."""
        query = select(Pipeline)
        if application_id:
            query = query.where(Pipeline.application_id == application_id)
        if environment_id:
            query = query.where(Pipeline.environment_id == environment_id)
        if status:
            query = query.where(Pipeline.status == status)
        if keyword:
            like = f"%{keyword.strip()}%"
            query = query.where(or_(Pipeline.name.ilike(like), Pipeline.project_key.ilike(like), Pipeline.pipeline_key.ilike(like)))

        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()

        pipelines = db.scalars(query.order_by(Pipeline.id.desc()).offset(skip).limit(limit)).all()
        return pipelines, total

    @staticmethod
    def list_pipelines_page(
        db: Session,
        *,
        page: int = 1,
        page_size: int = 20,
        application_id: Optional[int] = None,
        application_ids: set[int] | None = None,
        environment_id: Optional[int] = None,
        ci_platform_id: Optional[int] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> Page:
        query = select(Pipeline)
        if application_ids is not None:
            query = query.where(Pipeline.application_id.in_(application_ids))
        if application_id:
            query = query.where(Pipeline.application_id == application_id)
        if environment_id:
            query = query.where(Pipeline.environment_id == environment_id)
        if ci_platform_id:
            query = query.where(Pipeline.ci_platform_id == ci_platform_id)
        if status:
            query = query.where(Pipeline.status == status)
        if keyword:
            like = f"%{keyword.strip()}%"
            query = query.where(
                or_(
                    Pipeline.name.ilike(like),
                    Pipeline.project_key.ilike(like),
                    Pipeline.pipeline_key.ilike(like),
                )
            )
        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        items = db.scalars(
            query.order_by(Pipeline.updated_at.desc(), Pipeline.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return Page.create(items, total=total, page=page, page_size=page_size)

    @staticmethod
    def update_pipeline(
        db: Session,
        pipeline_id: int,
        **kwargs,
    ) -> Pipeline:
        """Update pipeline."""
        pipeline = CIService.get_pipeline(db, pipeline_id)
        if not pipeline:
            raise AppException("流水线不存在", status_code=404)

        allowed_fields = {
            "ci_platform_id",
            "application_id",
            "environment_id",
            "name",
            "project_key",
            "pipeline_key",
            "default_branch",
            "status",
            "last_build_number",
            "last_build_status",
            "last_build_time",
        }
        data = {key: value for key, value in kwargs.items() if key in allowed_fields and value is not None}
        if not data:
            return pipeline
        target_platform_id = data.get("ci_platform_id", pipeline.ci_platform_id)
        if "ci_platform_id" in data and not CIService.get_platform(db, target_platform_id):
            raise AppException("平台不存在", status_code=404)
        target_application_id = data.get("application_id", pipeline.application_id)
        target_environment_id = data.get("environment_id", pipeline.environment_id)
        CIService._ensure_application_scope(
            db,
            application_id=target_application_id,
            environment_id=target_environment_id,
        )
        target_project_key = (data.get("project_key") or pipeline.project_key or data.get("pipeline_key") or pipeline.pipeline_key).strip()
        target_pipeline_key = (data.get("pipeline_key") or pipeline.pipeline_key).strip()
        CIService._assert_unique_pipeline(
            db,
            ci_platform_id=target_platform_id,
            project_key=target_project_key,
            pipeline_key=target_pipeline_key,
            exclude_id=pipeline.id,
        )

        for key, value in data.items():
            if key in {"name", "project_key", "pipeline_key", "default_branch", "last_build_number"} and isinstance(value, str):
                value = value.strip()
            setattr(pipeline, key, value)
        if not pipeline.project_key:
            pipeline.project_key = pipeline.pipeline_key

        db.commit()
        db.refresh(pipeline)
        return pipeline

    @staticmethod
    def delete_pipeline(db: Session, pipeline_id: int) -> None:
        """Delete pipeline."""
        pipeline = CIService.get_pipeline(db, pipeline_id)
        if not pipeline:
            raise AppException("流水线不存在", status_code=404)
        db.delete(pipeline)
        db.commit()

    # Build operations
    @staticmethod
    def record_build(
        db: Session,
        pipeline_id: int,
        build_number: str,
        status: str,
        branch: Optional[str] = None,
        commit_sha: Optional[str] = None,
        commit_message: Optional[str] = None,
        triggered_by: Optional[str] = None,
        log_url: Optional[str] = None,
        started_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None,
        duration_seconds: Optional[int] = None,
    ) -> PipelineBuild:
        """Record or update a build.

        CI platforms may send the same build more than once via webhook or
        polling. The database has a unique constraint on
        ``pipeline_id/build_number``, so this method is intentionally
        idempotent and updates the existing row when present.
        """
        pipeline = CIService.get_pipeline(db, pipeline_id)
        if not pipeline:
            raise AppException("流水线不存在", status_code=404)
        build = db.scalar(
            select(PipelineBuild).where(
                PipelineBuild.pipeline_id == pipeline_id,
                PipelineBuild.build_number == build_number,
            )
        )
        data = {
            "status": status,
            "branch": branch,
            "commit_sha": commit_sha,
            "commit_message": commit_message,
            "triggered_by": triggered_by,
            "started_at": started_at,
            "completed_at": completed_at,
            "duration_seconds": duration_seconds,
            "log_url": log_url,
        }
        if build:
            for key, value in data.items():
                if value is not None:
                    setattr(build, key, value)
        else:
            build = PipelineBuild(
                pipeline_id=pipeline_id,
                build_number=build_number,
                **data,
            )
            db.add(build)
        db.commit()
        db.refresh(build)

        # Update pipeline's last build info
        pipeline.last_build_number = build_number
        pipeline.last_build_status = status
        pipeline.last_build_time = completed_at or started_at or utcnow()
        db.commit()

        return build

    @staticmethod
    def get_build(db: Session, build_id: int) -> Optional[PipelineBuild]:
        """Get build by ID."""
        return db.scalar(select(PipelineBuild).where(PipelineBuild.id == build_id))

    @staticmethod
    def list_builds(
        db: Session,
        pipeline_id: int,
        skip: int = 0,
        limit: int = 50,
        status: Optional[str] = None,
    ) -> tuple[List[PipelineBuild], int]:
        """List builds for a pipeline."""
        query = select(PipelineBuild).where(PipelineBuild.pipeline_id == pipeline_id)
        if status:
            query = query.where(PipelineBuild.status == status)
        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        builds = db.scalars(query.order_by(PipelineBuild.id.desc()).offset(skip).limit(limit)).all()
        return builds, total

    @staticmethod
    def update_build(
        db: Session,
        build_id: int,
        status: str,
        completed_at: Optional[datetime] = None,
        duration_seconds: Optional[int] = None,
    ) -> PipelineBuild:
        """Update build status."""
        build = CIService.get_build(db, build_id)
        if not build:
            raise AppException("构建不存在", status_code=404)

        build.status = status
        if completed_at:
            build.completed_at = completed_at
        if duration_seconds:
            build.duration_seconds = duration_seconds

        db.commit()
        db.refresh(build)
        return build

    @staticmethod
    def get_build_by_number(db: Session, *, pipeline_id: int, build_number: str) -> Optional[PipelineBuild]:
        return db.scalar(
            select(PipelineBuild).where(
                PipelineBuild.pipeline_id == pipeline_id,
                PipelineBuild.build_number == build_number,
            )
        )

    @staticmethod
    def _parse_datetime(value: Any) -> Optional[datetime]:
        if value is None or isinstance(value, datetime):
            return value
        if isinstance(value, str):
            normalized = value.replace("Z", "+00:00")
            try:
                return datetime.fromisoformat(normalized)
            except ValueError:
                return None
        return None

    @staticmethod
    def record_provider_build(db: Session, *, pipeline_id: int, provider_build: Build) -> PipelineBuild:
        return CIService.record_build(
            db=db,
            pipeline_id=pipeline_id,
            build_number=provider_build.number,
            status=provider_build.status,
            branch=provider_build.branch,
            commit_sha=provider_build.commit_sha,
            commit_message=provider_build.commit_message,
            triggered_by=provider_build.triggered_by,
            log_url=provider_build.url,
            started_at=CIService._parse_datetime(provider_build.started_at),
            completed_at=CIService._parse_datetime(provider_build.completed_at),
            duration_seconds=provider_build.duration_seconds,
        )

    @staticmethod
    def release_status_from_build(status: Optional[str]) -> str:
        value = (status or "unknown").lower()
        if value == "success":
            return "success"
        if value in {"failed", "failure", "aborted"}:
            return "failed"
        if value == "cancelled":
            return "cancelled"
        if value in CIService.RUNNING_BUILD_STATUSES:
            return "executing"
        return "pending"

    @staticmethod
    def _system_user_id(db: Session, preferred_id: Optional[int] = None) -> Optional[int]:
        if preferred_id and db.get(User, preferred_id):
            return preferred_id
        return db.scalar(select(User.id).order_by(User.id.asc()))

    @staticmethod
    def sync_release_for_build(
        db: Session,
        *,
        build: PipelineBuild,
        operator_id: Optional[int] = None,
    ) -> Optional[ReleaseProcess]:
        """Create or update the application release mapped to a CI build."""
        pipeline = CIService.get_pipeline(db, build.pipeline_id)
        if not pipeline or not pipeline.application_id or not pipeline.environment_id:
            return None
        created_by = CIService._system_user_id(db, operator_id)
        if not created_by:
            return None

        release = db.scalar(
            select(ReleaseProcess).where(
                ReleaseProcess.pipeline_id == pipeline.id,
                ReleaseProcess.build_number == build.build_number,
            )
        )
        release_status = CIService.release_status_from_build(build.status)
        started_at = build.started_at
        completed_at = build.completed_at
        if not completed_at and build.status in CIService.TERMINAL_BUILD_STATUSES:
            completed_at = utcnow()

        version = build.commit_sha[:12] if build.commit_sha else f"{build.branch or pipeline.default_branch}-{build.build_number}"
        if release:
            release.status = release_status
            release.branch = build.branch or release.branch
            release.version = release.version or version
            release.started_at = started_at or release.started_at
            release.completed_at = completed_at or release.completed_at
            release.duration_seconds = build.duration_seconds or release.duration_seconds
            db.commit()
            ReleaseService.add_history(
                db=db,
                release_id=release.id,
                action="pipeline.sync",
                actor_id=operator_id,
                status=release_status,
                message=f"同步流水线构建 #{build.build_number} 状态为 {build.status}",
                details={"build_id": build.id, "pipeline_id": pipeline.id},
            )
            db.refresh(release)
            return release

        release = ReleaseService.create_release(
            db=db,
            application_id=pipeline.application_id,
            environment_id=pipeline.environment_id,
            created_by=created_by,
            release_type="pipeline",
            pipeline_id=pipeline.id,
            release_notes=f"流水线 {pipeline.name} 构建 #{build.build_number}",
            version=version,
            branch=build.branch or pipeline.default_branch,
            build_number=build.build_number,
            status=release_status,
            approval_status="approved",
            started_at=started_at,
            completed_at=completed_at,
            duration_seconds=build.duration_seconds,
            config={
                "source": "ci_pipeline",
                "pipeline_id": pipeline.id,
                "build_id": build.id,
                "commit_sha": build.commit_sha,
                "log_url": build.log_url,
            },
        )
        ReleaseService.add_history(
            db=db,
            release_id=release.id,
            action="pipeline.sync",
            actor_id=operator_id,
            status=release_status,
            message=f"由流水线构建 #{build.build_number} 自动生成发布记录",
            details={"build_id": build.id, "pipeline_id": pipeline.id},
        )
        return release

    @staticmethod
    def build_release_ids(db: Session, builds: list[PipelineBuild]) -> dict[int, int]:
        if not builds:
            return {}
        pairs = [(build.pipeline_id, build.build_number) for build in builds]
        stmt = select(ReleaseProcess.pipeline_id, ReleaseProcess.build_number, ReleaseProcess.id)
        clauses = [
            (ReleaseProcess.pipeline_id == pipeline_id) & (ReleaseProcess.build_number == build_number)
            for pipeline_id, build_number in pairs
        ]
        if not clauses:
            return {}
        rows = db.execute(stmt.where(or_(*clauses))).all()
        by_pair = {(pipeline_id, build_number): release_id for pipeline_id, build_number, release_id in rows}
        return {build.id: by_pair[(build.pipeline_id, build.build_number)] for build in builds if (build.pipeline_id, build.build_number) in by_pair}

    @staticmethod
    def _to_release_item(
        release: ReleaseProcess,
        *,
        application_name: Optional[str] = None,
        environment_name: Optional[str] = None,
        pipeline_name: Optional[str] = None,
        creator_name: Optional[str] = None,
        approval_flow: Optional[ReleaseApprovalFlowItem] = None,
    ) -> ReleaseItem:
        return ReleaseItem(
            id=release.id,
            application_id=release.application_id,
            application_name=application_name,
            environment_id=release.environment_id,
            environment_name=environment_name,
            pipeline_id=release.pipeline_id,
            pipeline_name=pipeline_name,
            release_type=release.release_type,
            status=release.status,
            approval_status=release.approval_status,
            rollback_status=getattr(release, "rollback_status", "none"),
            created_by=release.created_by,
            creator_name=creator_name,
            approved_by=release.approved_by,
            version=release.version,
            branch=release.branch,
            build_number=release.build_number,
            release_notes=release.release_notes,
            config=release.config,
            approval_flow=approval_flow,
            started_at=release.started_at,
            completed_at=release.completed_at,
            duration_seconds=release.duration_seconds,
            created_at=release.created_at,
            updated_at=release.updated_at,
        )

    @staticmethod
    def release_query():
        return (
            select(ReleaseProcess, Application.name, Environment.name, Pipeline.name, User.username)
            .join(Application, Application.id == ReleaseProcess.application_id)
            .join(Environment, Environment.id == ReleaseProcess.environment_id)
            .outerjoin(Pipeline, Pipeline.id == ReleaseProcess.pipeline_id)
            .outerjoin(User, User.id == ReleaseProcess.created_by)
        )

    @staticmethod
    def list_release_items(
        db: Session,
        *,
        page: int = 1,
        page_size: int = 20,
        application_id: Optional[int] = None,
        application_ids: set[int] | None = None,
        environment_id: Optional[int] = None,
        pipeline_id: Optional[int] = None,
        status: Optional[str] = None,
        view: str = "all",
        approval_status: Optional[str] = None,
        keyword: Optional[str] = None,
        observed_at: datetime | None = None,
        rollback_triggered: bool = False,
    ) -> Page[ReleaseItem]:
        stmt = CIService.release_query()
        if observed_at is not None:
            stmt = stmt.where(ReleaseProcess.created_at.between(*preceding_day(observed_at)))
        if rollback_triggered:
            stmt = stmt.where(ReleaseProcess.rollback_status.notin_(["none", "pending"]))
        if application_ids is not None:
            stmt = stmt.where(ReleaseProcess.application_id.in_(application_ids))
        if application_id:
            stmt = stmt.where(ReleaseProcess.application_id == application_id)
        if environment_id:
            stmt = stmt.where(ReleaseProcess.environment_id == environment_id)
        if pipeline_id:
            stmt = stmt.where(ReleaseProcess.pipeline_id == pipeline_id)
        groups = {"pending": ("pending",), "running": ("executing",),
                  "finished": ("success", "failed", "cancelled", "rolled_back")}
        if view in groups:
            stmt = stmt.where(ReleaseProcess.status.in_(groups[view]))
        if status:
            stmt = stmt.where(ReleaseProcess.status == status)
        if approval_status:
            stmt = stmt.where(ReleaseProcess.approval_status == approval_status)
        if keyword:
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(
                or_(
                    ReleaseProcess.version.ilike(like),
                    ReleaseProcess.branch.ilike(like),
                    ReleaseProcess.build_number.ilike(like),
                    ReleaseProcess.release_notes.ilike(like),
                    Application.name.ilike(like),
                    Pipeline.name.ilike(like),
                )
            )
        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        rows = db.execute(
            stmt.order_by(ReleaseProcess.created_at.desc(), ReleaseProcess.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [
            CIService._to_release_item(
                release,
                application_name=app_name,
                environment_name=env_name,
                pipeline_name=pipeline_name,
                creator_name=creator_name,
            )
            for release, app_name, env_name, pipeline_name, creator_name in rows
        ]
        return Page.create(items, total=total, page=page, page_size=page_size)

    @staticmethod
    def release_statistics(
        db: Session,
        *,
        days: int = 7,
        recent_limit: int = 10,
        application_ids: set[int] | None = None,
    ) -> ReleaseStatisticsData:
        today = date.today()
        start_date = today - timedelta(days=max(days - 1, 0))
        releases_stmt = select(ReleaseProcess)
        if application_ids is not None:
            releases_stmt = releases_stmt.where(ReleaseProcess.application_id.in_(application_ids))
        all_releases = db.scalars(releases_stmt).all()
        period_releases = [
            release
            for release in all_releases
            if release.created_at and release.created_at.date() >= start_date
        ]
        success_count = sum(1 for release in period_releases if release.status == "success")
        failed_count = sum(1 for release in period_releases if release.status == "failed")
        running_count = sum(1 for release in period_releases if release.status == "executing")
        rollback_count = sum(1 for release in period_releases if release.release_type == "rollback" or release.rollback_status != "none")
        durations = [release.duration_seconds for release in period_releases if release.duration_seconds is not None]
        week_start = today - timedelta(days=today.weekday())
        summary = ReleaseStatsSummary(
            total_releases=len(period_releases),
            today_count=sum(1 for release in period_releases if release.created_at and release.created_at.date() == today),
            week_count=sum(1 for release in period_releases if release.created_at and release.created_at.date() >= week_start),
            success_count=success_count,
            failed_count=failed_count,
            running_count=running_count,
            rollback_count=rollback_count,
            success_rate=round(success_count / len(period_releases) * 100, 2) if period_releases else 0,
            avg_duration_seconds=round(sum(durations) / len(durations), 2) if durations else 0,
        )
        trend: list[ReleaseTrendPoint] = []
        for index in range(days):
            day = start_date + timedelta(days=index)
            day_releases = [release for release in period_releases if release.created_at and release.created_at.date() == day]
            trend.append(
                ReleaseTrendPoint(
                    date=day.isoformat(),
                    total=len(day_releases),
                    success=sum(1 for release in day_releases if release.status == "success"),
                    failed=sum(1 for release in day_releases if release.status == "failed"),
                )
            )
        status_distribution = [
            ReleaseStatusDistribution(status=status, count=count)
            for status, count in db.execute(
                select(ReleaseProcess.status, func.count(ReleaseProcess.id))
                .where(*(
                    [ReleaseProcess.application_id.in_(application_ids)]
                    if application_ids is not None else []
                ))
                .group_by(ReleaseProcess.status)
            ).all()
        ]
        top_apps = [
            ReleaseTopItem(id=app_id, name=name, count=count)
            for app_id, name, count in db.execute(
                select(Application.id, Application.name, func.count(ReleaseProcess.id))
                .join(ReleaseProcess, ReleaseProcess.application_id == Application.id)
                .where(*(
                    [ReleaseProcess.application_id.in_(application_ids)]
                    if application_ids is not None else []
                ))
                .group_by(Application.id, Application.name)
                .order_by(func.count(ReleaseProcess.id).desc())
                .limit(10)
            ).all()
        ]
        top_pipelines = [
            ReleaseTopItem(id=pipeline_id, name=name or f"流水线 {pipeline_id}", count=count)
            for pipeline_id, name, count in db.execute(
                select(Pipeline.id, Pipeline.name, func.count(ReleaseProcess.id))
                .join(ReleaseProcess, ReleaseProcess.pipeline_id == Pipeline.id)
                .where(*(
                    [ReleaseProcess.application_id.in_(application_ids)]
                    if application_ids is not None else []
                ))
                .group_by(Pipeline.id, Pipeline.name)
                .order_by(func.count(ReleaseProcess.id).desc())
                .limit(10)
            ).all()
        ]
        recent = CIService.list_release_items(
            db, page=1, page_size=recent_limit, application_ids=application_ids,
        ).items
        return ReleaseStatisticsData(
            summary=summary,
            trend=trend,
            status_distribution=status_distribution,
            top_applications=top_apps,
            top_pipelines=top_pipelines,
            recent_releases=recent,
        )
