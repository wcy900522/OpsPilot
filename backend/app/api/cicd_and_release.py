"""CI/CD and release management API endpoints."""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Optional

from pydantic import ValidationError
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_roles
from app.core.crypto import decrypt
from app.core.exceptions import AppException
from app.models.application import Application
from app.models.ci_platform import CIPlatform, Pipeline
from app.models.environment import Environment
from app.models.pipeline_build import PipelineBuild
from app.models.release_process import ReleaseProcess
from app.models.strategy_management import StrategyRule
from app.models.user import User
from app.providers.ci.factory import ProviderFactory
from app.schemas.cicd import (
    BuildLogData,
    CIPlatformCreate,
    CIPlatformItem,
    CIPlatformUpdate,
    CIProjectItem,
    CIWebhookEvent,
    PipelineBuildItem,
    PipelineCreate,
    PipelineItem,
    PipelineTrigger,
    PipelineTriggerResult,
    PipelineUpdate,
    ReleaseCreate,
    ReleaseApprovalFlowItem,
    ReleaseApprovalStepItem,
    ReleaseDetailItem,
    ReleaseHistoryItem,
    ReleaseItem,
    RollbackCandidateItem,
    ReleaseReject,
    ReleaseStatisticsData,
    ReleaseUpdate,
    RollbackCreate,
    RollbackItem,
    RemotePipelineItem,
)
from app.schemas.common import ApiResponse, Page, ok
from app.services.ci_service import CIService
from app.services.release_service import ReleaseService

ci_router = APIRouter(prefix="/ci-platforms", tags=["CI/CD管理"])
pipeline_router = APIRouter(prefix="/pipelines", tags=["流水线管理"])
release_router = APIRouter(prefix="/releases", tags=["发布管理"])


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _page_from_params(page: int, page_size: int, skip: Optional[int], limit: Optional[int]) -> tuple[int, int]:
    if limit is not None:
        page_size = limit
    if skip is not None:
        page = (skip // page_size) + 1
    return page, page_size


def _platform_item(db: Session, platform: CIPlatform) -> CIPlatformItem:
    counts = CIService.platform_pipeline_counts(db, [platform.id])
    return CIPlatformItem(
        id=platform.id,
        name=platform.name,
        platform_type=platform.platform_type,
        base_url=platform.base_url,
        status=platform.status,
        remark=platform.remark,
        pipeline_count=counts.get(platform.id, 0),
        created_at=platform.created_at,
        updated_at=platform.updated_at,
    )


def _pipeline_item(db: Session, pipeline: Pipeline) -> PipelineItem:
    app = db.get(Application, pipeline.application_id) if pipeline.application_id else None
    env = db.get(Environment, pipeline.environment_id) if pipeline.environment_id else None
    platform = db.get(CIPlatform, pipeline.ci_platform_id)
    return PipelineItem(
        id=pipeline.id,
        application_id=pipeline.application_id,
        application_name=app.name if app else None,
        environment_id=pipeline.environment_id,
        environment_name=env.name if env else None,
        ci_platform_id=pipeline.ci_platform_id,
        platform_name=platform.name if platform else None,
        platform_type=platform.platform_type if platform else None,
        name=pipeline.name,
        project_key=pipeline.project_key,
        pipeline_key=pipeline.pipeline_key,
        default_branch=pipeline.default_branch,
        status=pipeline.status,
        last_build_number=pipeline.last_build_number,
        last_build_status=pipeline.last_build_status,
        last_build_time=pipeline.last_build_time,
        created_at=pipeline.created_at,
        updated_at=pipeline.updated_at,
    )


def _build_item(build: PipelineBuild, release_id: Optional[int] = None) -> PipelineBuildItem:
    return PipelineBuildItem(
        id=build.id,
        pipeline_id=build.pipeline_id,
        build_number=build.build_number,
        status=build.status,
        branch=build.branch,
        commit_sha=build.commit_sha,
        commit_message=build.commit_message,
        triggered_by=build.triggered_by,
        started_at=build.started_at,
        completed_at=build.completed_at,
        duration_seconds=build.duration_seconds,
        log_url=build.log_url,
        release_id=release_id,
    )


def _release_detail(db: Session, release: ReleaseProcess) -> ReleaseDetailItem:
    item = _release_item_by_id(db, release.id)
    history = [
        ReleaseHistoryItem(
            id=entry.id,
            action=entry.action,
            actor_id=entry.actor_id,
            status=entry.status,
            message=entry.message,
            details=entry.details,
            created_at=entry.created_at,
        )
        for entry in ReleaseService.get_release_history(db, release.id)
    ]
    return ReleaseDetailItem(**item.model_dump(), history=history)


def _release_approval_flow(db: Session, release: ReleaseProcess) -> ReleaseApprovalFlowItem:
    strategy = ReleaseService.get_strategy(db, release.strategy_id) if release.strategy_id else None
    config = dict(strategy.config or {}) if strategy and isinstance(strategy.config, dict) else {}
    release_config = release.config or {}
    merged = {**config, **release_config}
    raw_steps = []
    if isinstance(merged.get("approval_steps"), list):
        raw_steps = merged.get("approval_steps") or []
    elif isinstance(merged.get("approval"), dict) and isinstance(merged["approval"].get("steps"), list):
        raw_steps = merged["approval"]["steps"]
    elif strategy:
        rules = db.execute(
            select(StrategyRule)
            .where(
                StrategyRule.strategy_id == strategy.id,
                StrategyRule.rule_type == "approval_gate",
                StrategyRule.is_enabled.is_(True),
            )
            .order_by(StrategyRule.priority.asc(), StrategyRule.id.asc())
        ).scalars().all()
        raw_steps = [{"name": rule.rule_name, **(rule.action or {})} for rule in rules]

    steps: list[ReleaseApprovalStepItem] = []
    for index, step in enumerate(raw_steps, start=1):
        if not isinstance(step, dict):
            continue
        steps.append(
            ReleaseApprovalStepItem(
                index=index,
                name=str(step.get("name") or step.get("title") or f"Step {index}"),
                role=step.get("role") or step.get("approver_role"),
                approver=step.get("approver") or step.get("approved_by"),
                status=str(step.get("status") or ("approved" if release.approval_status == "approved" and index == len(raw_steps) else "pending")),
                comment=step.get("comment"),
                decided_at=None,
            )
        )
    current_step = min(len(steps), 1 if release.approval_status == "pending" else len(steps))
    next_step_name = steps[current_step].name if steps and current_step < len(steps) else None
    return ReleaseApprovalFlowItem(
        enabled=bool(steps),
        strategy_id=release.strategy_id,
        strategy_name=strategy.name if strategy else None,
        step_count=len(steps),
        current_step=current_step,
        next_step_name=next_step_name,
        steps=steps,
    )


def _release_item_by_id(db: Session, release_id: int) -> ReleaseItem:
    release = db.get(ReleaseProcess, release_id)
    if not release:
        raise AppException("发布单不存在", status_code=404)
    app = db.get(Application, release.application_id)
    env = db.get(Environment, release.environment_id)
    pipeline = db.get(Pipeline, release.pipeline_id) if release.pipeline_id else None
    creator = db.get(User, release.created_by)
    return CIService._to_release_item(
        release,
        application_name=app.name if app else None,
        environment_name=env.name if env else None,
        pipeline_name=pipeline.name if pipeline else None,
        creator_name=creator.username if creator else None,
        approval_flow=_release_approval_flow(db, release),
    )


def _release_label(release: ReleaseProcess) -> str:
    return release.version or release.build_number or f"#{release.id}"


def _provider_for_platform(platform: CIPlatform):
    return ProviderFactory.create_provider(
        platform.platform_type,
        name=platform.name,
        base_url=platform.base_url,
        api_token=decrypt(platform.api_token),
        webhook_secret=decrypt(platform.webhook_secret),
    )


def _provider_for_pipeline(db: Session, pipeline: Pipeline):
    platform = CIService.get_platform(db, pipeline.ci_platform_id)
    if not platform:
        raise AppException("CI平台不存在", status_code=404)
    return _provider_for_platform(platform)


async def _provider_call(db: Session, platform_id: int, call):
    try:
        result = await call()
    except AppException:
        CIService.update_platform(db, platform_id, status="inactive")
        raise
    CIService.update_platform(db, platform_id, status="active")
    return result


def _verify_webhook_signature(platform: CIPlatform, request: Request, raw_body: bytes) -> None:
    secret = decrypt(platform.webhook_secret)
    if not secret:
        raise AppException("Webhook密钥未配置", status_code=403, code="webhook_secret_required")

    token_headers = (
        "x-webhook-secret",
        "x-gitlab-token",
        "x-hook-secret",
    )
    for header in token_headers:
        value = request.headers.get(header)
        if value and hmac.compare_digest(value, secret):
            return

    signature = request.headers.get("x-hub-signature-256")
    if signature:
        expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if hmac.compare_digest(signature, expected):
            return

    raise AppException("Webhook签名无效", status_code=403, code="webhook_signature_invalid")


def _mark_release_failed(db: Session, release: ReleaseProcess, actor_id: int, message: str) -> None:
    release.status = "failed"
    release.completed_at = utcnow()
    if release.started_at:
        release.duration_seconds = max(0, int((release.completed_at - release.started_at).total_seconds()))
    db.commit()
    ReleaseService.add_history(
        db=db,
        release_id=release.id,
        action="execute.failed",
        actor_id=actor_id,
        status="failed",
        message=message,
    )


@ci_router.get("/", response_model=ApiResponse[list[CIPlatformItem]], summary="CI平台列表")
def list_platforms(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    platforms = CIService.list_platforms(db)
    counts = CIService.platform_pipeline_counts(db, [platform.id for platform in platforms])
    return ok(
        [
            CIPlatformItem(
                id=platform.id,
                name=platform.name,
                platform_type=platform.platform_type,
                base_url=platform.base_url,
                status=platform.status,
                remark=platform.remark,
                pipeline_count=counts.get(platform.id, 0),
                created_at=platform.created_at,
                updated_at=platform.updated_at,
            )
            for platform in platforms
        ]
    )


@ci_router.post("/", response_model=ApiResponse[CIPlatformItem], summary="添加CI平台")
def create_platform(
    body: CIPlatformCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    platform = CIService.create_platform(
        db=db,
        name=body.name,
        platform_type=body.platform_type,
        base_url=str(body.base_url),
        api_token=body.api_token,
        webhook_secret=body.webhook_secret,
        remark=body.remark,
    )
    return ok(_platform_item(db, platform), message="创建成功")


@ci_router.put("/{platform_id}", response_model=ApiResponse[CIPlatformItem], summary="编辑CI平台")
def update_platform(
    platform_id: int,
    body: CIPlatformUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    data = body.model_dump(exclude_unset=True)
    if "base_url" in data and data["base_url"] is not None:
        data["base_url"] = str(data["base_url"])
    platform = CIService.update_platform(db, platform_id, **data)
    return ok(_platform_item(db, platform), message="更新成功")


@ci_router.delete("/{platform_id}", response_model=ApiResponse[None], summary="删除CI平台")
def delete_platform(
    platform_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    CIService.delete_platform(db, platform_id)
    return ok(None, message="删除成功")


@ci_router.post("/{platform_id}/test-connection", response_model=ApiResponse[CIPlatformItem], summary="测试CI平台连接")
async def test_platform_connection(
    platform_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    platform = CIService.get_platform(db, platform_id)
    if not platform:
        raise AppException("平台不存在", status_code=404)
    provider = _provider_for_platform(platform)
    is_ok = await _provider_call(db, platform_id, provider.test_connection)
    platform = CIService.update_platform(db, platform_id, status="active" if is_ok else "inactive")
    if not is_ok:
        raise AppException("CI平台连接失败", status_code=502)
    return ok(_platform_item(db, platform), message="连接成功")


@ci_router.get("/{platform_id}/projects", response_model=ApiResponse[list[CIProjectItem]], summary="远端项目列表")
async def list_remote_projects(
    platform_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    platform = CIService.get_platform(db, platform_id)
    if not platform:
        raise AppException("平台不存在", status_code=404)
    provider = _provider_for_platform(platform)
    projects = await _provider_call(db, platform_id, provider.get_projects)
    return ok([CIProjectItem(**project.__dict__) for project in projects])


@ci_router.get("/{platform_id}/remote-pipelines", response_model=ApiResponse[list[RemotePipelineItem]], summary="远端流水线列表")
async def list_remote_pipelines(
    platform_id: int,
    project_key: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    platform = CIService.get_platform(db, platform_id)
    if not platform:
        raise AppException("平台不存在", status_code=404)
    provider = _provider_for_platform(platform)
    pipelines = await _provider_call(db, platform_id, lambda: provider.get_pipelines(project_key))
    return ok([RemotePipelineItem(**pipeline.__dict__) for pipeline in pipelines])


@ci_router.post("/{platform_id}/webhook", response_model=ApiResponse[PipelineBuildItem], summary="CI平台通用Webhook")
async def receive_webhook(
    platform_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    platform = CIService.get_platform(db, platform_id)
    if not platform:
        raise AppException("平台不存在", status_code=404)
    raw_body = await request.body()
    _verify_webhook_signature(platform, request, raw_body)
    try:
        body = CIWebhookEvent.model_validate_json(raw_body)
    except (ValidationError, json.JSONDecodeError) as exc:
        raise AppException("Webhook负载格式错误", status_code=422, details=str(exc)) from exc
    pipeline = CIService.get_pipeline_by_keys(
        db,
        ci_platform_id=platform_id,
        project_key=body.project_key,
        pipeline_key=body.pipeline_key,
    )
    if not pipeline:
        raise AppException("未找到匹配流水线", status_code=404)
    build = CIService.record_build(
        db=db,
        pipeline_id=pipeline.id,
        build_number=body.build_number,
        status=body.status,
        branch=body.branch,
        commit_sha=body.commit_sha,
        commit_message=body.commit_message,
        triggered_by=body.triggered_by,
        started_at=body.started_at,
        completed_at=body.completed_at,
        duration_seconds=body.duration_seconds,
        log_url=body.log_url,
    )
    release = CIService.sync_release_for_build(db, build=build)
    return ok(_build_item(build, release.id if release else None), message="Webhook已处理")


@pipeline_router.get("/", response_model=ApiResponse[Page[PipelineItem]], summary="流水线列表")
def list_pipelines(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    application_id: Optional[int] = Query(None, ge=1),
    environment_id: Optional[int] = Query(None, ge=1),
    ci_platform_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    skip: Optional[int] = Query(None, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=200),
):
    page, page_size = _page_from_params(page, page_size, skip, limit)
    data = CIService.list_pipelines_page(
        db,
        page=page,
        page_size=page_size,
        application_id=application_id,
        environment_id=environment_id,
        ci_platform_id=ci_platform_id,
        status=status,
        keyword=keyword,
    )
    return ok(Page.create([_pipeline_item(db, item) for item in data.items], data.total, page, page_size))


@pipeline_router.get("/{pipeline_id}", response_model=ApiResponse[PipelineItem], summary="流水线详情")
def get_pipeline(
    pipeline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pipeline = CIService.get_pipeline(db, pipeline_id)
    if not pipeline:
        raise AppException("流水线不存在", status_code=404)
    return ok(_pipeline_item(db, pipeline))


@pipeline_router.post("/", response_model=ApiResponse[PipelineItem], summary="创建流水线")
def create_pipeline(
    body: PipelineCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    pipeline = CIService.create_pipeline(
        db=db,
        ci_platform_id=body.ci_platform_id,
        name=body.name,
        project_key=body.project_key,
        pipeline_key=body.pipeline_key,
        application_id=body.application_id,
        environment_id=body.environment_id,
        default_branch=body.default_branch,
    )
    return ok(_pipeline_item(db, pipeline), message="创建成功")


@pipeline_router.put("/{pipeline_id}", response_model=ApiResponse[PipelineItem], summary="编辑流水线")
def update_pipeline(
    pipeline_id: int,
    body: PipelineUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    pipeline = CIService.update_pipeline(db, pipeline_id, **body.model_dump(exclude_unset=True))
    return ok(_pipeline_item(db, pipeline), message="更新成功")


@pipeline_router.delete("/{pipeline_id}", response_model=ApiResponse[None], summary="删除流水线")
def delete_pipeline(
    pipeline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    CIService.delete_pipeline(db, pipeline_id)
    return ok(None, message="删除成功")


@pipeline_router.post("/{pipeline_id}/trigger", response_model=ApiResponse[PipelineTriggerResult], summary="触发流水线")
async def trigger_pipeline(
    pipeline_id: int,
    body: PipelineTrigger,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    pipeline = CIService.get_pipeline(db, pipeline_id)
    if not pipeline:
        raise AppException("流水线不存在", status_code=404)
    provider = _provider_for_pipeline(db, pipeline)
    branch = body.branch or pipeline.default_branch
    build_number = await _provider_call(
        db,
        pipeline.ci_platform_id,
        lambda: provider.trigger_pipeline(
            project_key=pipeline.project_key or pipeline.pipeline_key,
            pipeline_key=pipeline.pipeline_key,
            branch=branch,
            parameters=body.parameters,
        ),
    )
    build = CIService.record_build(
        db=db,
        pipeline_id=pipeline_id,
        build_number=build_number,
        status="running",
        branch=branch,
        triggered_by=current_user.username,
        started_at=utcnow(),
    )
    release = CIService.sync_release_for_build(db, build=build, operator_id=current_user.id)
    return ok(
        PipelineTriggerResult(
            pipeline=_pipeline_item(db, pipeline),
            build=_build_item(build, release.id if release else None),
            release_id=release.id if release else None,
        ),
        message="触发成功",
    )


@pipeline_router.get("/{pipeline_id}/builds", response_model=ApiResponse[Page[PipelineBuildItem]], summary="流水线构建记录")
def list_builds(
    pipeline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    status: Optional[str] = Query(None),
):
    if not CIService.get_pipeline(db, pipeline_id):
        raise AppException("流水线不存在", status_code=404)
    builds, total = CIService.list_builds(
        db,
        pipeline_id=pipeline_id,
        skip=(page - 1) * page_size,
        limit=page_size,
        status=status,
    )
    release_ids = CIService.build_release_ids(db, builds)
    return ok(Page.create([_build_item(build, release_ids.get(build.id)) for build in builds], total, page, page_size))


@pipeline_router.post("/{pipeline_id}/builds/{build_id}/sync", response_model=ApiResponse[PipelineBuildItem], summary="同步构建状态")
async def sync_build(
    pipeline_id: int,
    build_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    pipeline = CIService.get_pipeline(db, pipeline_id)
    if not pipeline:
        raise AppException("流水线不存在", status_code=404)
    build = CIService.get_build(db, build_id)
    if not build or build.pipeline_id != pipeline_id:
        raise AppException("构建不存在", status_code=404)
    provider = _provider_for_pipeline(db, pipeline)
    provider_build = await _provider_call(
        db,
        pipeline.ci_platform_id,
        lambda: provider.get_build_status(
            project_key=pipeline.project_key or pipeline.pipeline_key,
            pipeline_key=pipeline.pipeline_key,
            build_number=build.build_number,
        ),
    )
    updated = CIService.record_provider_build(db, pipeline_id=pipeline.id, provider_build=provider_build)
    release = CIService.sync_release_for_build(db, build=updated, operator_id=current_user.id)
    return ok(_build_item(updated, release.id if release else None), message="同步成功")


@pipeline_router.post("/{pipeline_id}/sync-latest", response_model=ApiResponse[PipelineBuildItem], summary="同步最近一次构建")
async def sync_latest_build(
    pipeline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    pipeline = CIService.get_pipeline(db, pipeline_id)
    if not pipeline:
        raise AppException("流水线不存在", status_code=404)
    if not pipeline.last_build_number:
        raise AppException("流水线暂无构建号", status_code=404)
    build = CIService.get_build_by_number(db, pipeline_id=pipeline.id, build_number=pipeline.last_build_number)
    if not build:
        build = CIService.record_build(
            db,
            pipeline_id=pipeline.id,
            build_number=pipeline.last_build_number,
            status=pipeline.last_build_status or "unknown",
        )
    provider = _provider_for_pipeline(db, pipeline)
    provider_build = await _provider_call(
        db,
        pipeline.ci_platform_id,
        lambda: provider.get_build_status(
            project_key=pipeline.project_key or pipeline.pipeline_key,
            pipeline_key=pipeline.pipeline_key,
            build_number=build.build_number,
        ),
    )
    updated = CIService.record_provider_build(db, pipeline_id=pipeline.id, provider_build=provider_build)
    release = CIService.sync_release_for_build(db, build=updated, operator_id=current_user.id)
    return ok(_build_item(updated, release.id if release else None), message="同步成功")


@pipeline_router.get("/{pipeline_id}/builds/{build_id}/logs", response_model=ApiResponse[BuildLogData], summary="构建日志")
async def get_build_logs(
    pipeline_id: int,
    build_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pipeline = CIService.get_pipeline(db, pipeline_id)
    if not pipeline:
        raise AppException("流水线不存在", status_code=404)
    build = CIService.get_build(db, build_id)
    if not build or build.pipeline_id != pipeline_id:
        raise AppException("构建不存在", status_code=404)
    provider = _provider_for_pipeline(db, pipeline)
    log = await _provider_call(
        db,
        pipeline.ci_platform_id,
        lambda: provider.get_logs(
            project_key=pipeline.project_key or pipeline.pipeline_key,
            pipeline_key=pipeline.pipeline_key,
            build_number=build.build_number,
        ),
    )
    return ok(BuildLogData(pipeline_id=pipeline_id, build_id=build_id, build_number=build.build_number, log=log))


@pipeline_router.post("/{pipeline_id}/builds/{build_id}/cancel", response_model=ApiResponse[PipelineBuildItem], summary="取消构建")
async def cancel_build(
    pipeline_id: int,
    build_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    pipeline = CIService.get_pipeline(db, pipeline_id)
    if not pipeline:
        raise AppException("流水线不存在", status_code=404)
    build = CIService.get_build(db, build_id)
    if not build or build.pipeline_id != pipeline_id:
        raise AppException("构建不存在", status_code=404)
    provider = _provider_for_pipeline(db, pipeline)
    cancelled = await _provider_call(
        db,
        pipeline.ci_platform_id,
        lambda: provider.cancel_build(
            project_key=pipeline.project_key or pipeline.pipeline_key,
            pipeline_key=pipeline.pipeline_key,
            build_number=build.build_number,
        ),
    )
    if not cancelled:
        raise AppException("取消构建失败", status_code=502)
    updated = CIService.record_build(
        db=db,
        pipeline_id=pipeline_id,
        build_number=build.build_number,
        status="cancelled",
        completed_at=utcnow(),
    )
    release = CIService.sync_release_for_build(db, build=updated, operator_id=current_user.id)
    return ok(_build_item(updated, release.id if release else None), message="取消成功")


@release_router.get("/statistics", response_model=ApiResponse[ReleaseStatisticsData], summary="发布统计")
def release_statistics(
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ok(CIService.release_statistics(db, days=days))


@release_router.get("/approvals", response_model=ApiResponse[Page[ReleaseItem]], summary="审批列表")
def list_release_approvals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    return ok(
        CIService.list_release_items(
            db,
            page=page,
            page_size=page_size,
            approval_status=status,
            keyword=keyword,
        )
    )


@release_router.get("/rollback-candidates", response_model=ApiResponse[Page[RollbackCandidateItem]], summary="可回滚版本")
def list_rollback_candidates(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    application_id: Optional[int] = Query(None, ge=1),
    environment_id: Optional[int] = Query(None, ge=1),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    base_filters = [
        ReleaseProcess.status == "success",
        or_(ReleaseProcess.release_type.is_(None), ReleaseProcess.release_type != "rollback"),
    ]
    if application_id:
        base_filters.append(ReleaseProcess.application_id == application_id)
    if environment_id:
        base_filters.append(ReleaseProcess.environment_id == environment_id)

    current_rows = db.execute(
        select(
            ReleaseProcess.application_id,
            ReleaseProcess.environment_id,
            func.max(ReleaseProcess.id),
        )
        .where(*base_filters)
        .group_by(ReleaseProcess.application_id, ReleaseProcess.environment_id)
    ).all()
    current_ids = {(app_id, env_id): release_id for app_id, env_id, release_id in current_rows}
    current_releases = {
        release.id: release
        for release in db.scalars(select(ReleaseProcess).where(ReleaseProcess.id.in_(current_ids.values()))).all()
    } if current_ids else {}

    stmt = CIService.release_query().where(*base_filters)
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(
            or_(
                ReleaseProcess.version.ilike(like),
                ReleaseProcess.build_number.ilike(like),
                ReleaseProcess.branch.ilike(like),
                ReleaseProcess.release_notes.ilike(like),
                Application.name.ilike(like),
                Environment.name.ilike(like),
                Pipeline.name.ilike(like),
            )
        )

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(ReleaseProcess.created_at.desc(), ReleaseProcess.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items: list[RollbackCandidateItem] = []
    for release, app_name, env_name, pipeline_name, creator_name in rows:
        current_release_id = current_ids.get((release.application_id, release.environment_id))
        current_release = current_releases.get(current_release_id) if current_release_id else None
        items.append(
            RollbackCandidateItem(
                id=release.id,
                application_id=release.application_id,
                application_name=app_name,
                environment_id=release.environment_id,
                environment_name=env_name,
                pipeline_id=release.pipeline_id,
                pipeline_name=pipeline_name,
                version=release.version,
                build_number=release.build_number,
                branch=release.branch,
                status=release.status,
                rollback_status=release.rollback_status,
                creator_name=creator_name,
                release_notes=release.release_notes,
                completed_at=release.completed_at,
                created_at=release.created_at,
                is_current=release.id == current_release_id,
                current_release_id=current_release_id,
                current_version=_release_label(current_release) if current_release else None,
            )
        )
    return ok(Page.create(items, total=total, page=page, page_size=page_size))


@release_router.get("/rollbacks", response_model=ApiResponse[Page[RollbackItem]], summary="回滚历史")
def list_rollbacks(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    application_id: Optional[int] = Query(None, ge=1),
    environment_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    stmt = CIService.release_query().where(ReleaseProcess.release_type == "rollback")
    if application_id:
        stmt = stmt.where(ReleaseProcess.application_id == application_id)
    if environment_id:
        stmt = stmt.where(ReleaseProcess.environment_id == environment_id)
    if status:
        stmt = stmt.where(ReleaseProcess.status == status)
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(
            or_(
                ReleaseProcess.version.ilike(like),
                ReleaseProcess.build_number.ilike(like),
                ReleaseProcess.release_notes.ilike(like),
                Application.name.ilike(like),
                Environment.name.ilike(like),
                Pipeline.name.ilike(like),
            )
        )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(ReleaseProcess.created_at.desc(), ReleaseProcess.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items: list[RollbackItem] = []
    for release, app_name, env_name, pipeline_name, creator_name in rows:
        config = release.config or {}
        items.append(
            RollbackItem(
                id=release.id,
                release_id=release.id,
                source_release_id=config.get("source_release_id") or config.get("rollback_from_release_id"),
                target_release_id=config.get("target_release_id"),
                application_id=release.application_id,
                application_name=app_name,
                environment_id=release.environment_id,
                environment_name=env_name,
                pipeline_id=release.pipeline_id,
                pipeline_name=pipeline_name,
                from_version=config.get("from_version"),
                to_version=config.get("to_version") or release.version,
                status=release.status,
                approval_status=release.approval_status,
                reason=release.release_notes,
                created_by=release.created_by,
                creator_name=creator_name,
                created_at=release.created_at,
            )
        )
    return ok(Page.create(items, total=total, page=page, page_size=page_size))


@release_router.post("/rollback", response_model=ApiResponse[ReleaseItem], summary="创建回滚")
def create_rollback(
    body: RollbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    target: Optional[ReleaseProcess] = None
    if body.target_release_id:
        target = ReleaseService.get_release(db, body.target_release_id)
        if not target:
            raise AppException("目标版本不存在", status_code=404)
        if target.status != "success" or target.release_type == "rollback":
            raise AppException("目标版本不是可回滚的成功发布", status_code=400)
        if target.application_id != body.application_id:
            raise AppException("目标版本不属于该应用", status_code=400)
        if body.environment_id and target.environment_id != body.environment_id:
            raise AppException("目标版本不属于该环境", status_code=400)
    elif body.to_version:
        target_stmt = select(ReleaseProcess).where(
            ReleaseProcess.application_id == body.application_id,
            ReleaseProcess.status == "success",
            or_(ReleaseProcess.release_type.is_(None), ReleaseProcess.release_type != "rollback"),
            or_(ReleaseProcess.version == body.to_version, ReleaseProcess.build_number == body.to_version),
        )
        if body.environment_id:
            target_stmt = target_stmt.where(ReleaseProcess.environment_id == body.environment_id)
        target = db.scalar(target_stmt.order_by(ReleaseProcess.created_at.desc(), ReleaseProcess.id.desc()))
        if not target:
            raise AppException("目标版本不存在或不可回滚", status_code=404)
    else:
        raise AppException("请选择目标版本", status_code=422)

    environment_id = body.environment_id or target.environment_id
    source = db.scalar(
        select(ReleaseProcess)
        .where(
            ReleaseProcess.application_id == body.application_id,
            ReleaseProcess.environment_id == environment_id,
            ReleaseProcess.status == "success",
            or_(ReleaseProcess.release_type.is_(None), ReleaseProcess.release_type != "rollback"),
        )
        .order_by(ReleaseProcess.created_at.desc(), ReleaseProcess.id.desc())
    )
    if not source:
        raise AppException("没有可作为当前版本的成功发布记录", status_code=404)
    if source.id == target.id:
        raise AppException("目标版本已经是当前版本，无需回滚", status_code=400)

    from_version = _release_label(source)
    to_version = _release_label(target)
    source.rollback_status = "requested"
    rollback = ReleaseService.create_release(
        db=db,
        application_id=source.application_id,
        environment_id=source.environment_id,
        created_by=current_user.id,
        release_type="rollback",
        pipeline_id=source.pipeline_id,
        release_notes=body.reason or "回滚请求",
        version=to_version,
        branch=target.branch,
        build_number=target.build_number,
        status="pending",
        approval_status="pending",
        config={
            "from_version": from_version,
            "to_version": to_version,
            "source_release_id": source.id,
            "target_release_id": target.id,
        },
    )
    ReleaseService.add_history(
        db=db,
        release_id=source.id,
        action="rollback.request",
        actor_id=current_user.id,
        status="requested",
        message=body.reason or "回滚请求已提交",
        details={
            "from_version": from_version,
            "to_version": to_version,
            "rollback_release_id": rollback.id,
            "target_release_id": target.id,
        },
    )
    ReleaseService.add_history(
        db=db,
        release_id=rollback.id,
        action="rollback.create",
        actor_id=current_user.id,
        status="pending",
        message=body.reason or f"提交回滚：{from_version} -> {to_version}",
        details={
            "from_version": from_version,
            "to_version": to_version,
            "source_release_id": source.id,
            "target_release_id": target.id,
        },
    )
    return ok(_release_item_by_id(db, rollback.id), message="回滚请求已提交")


@release_router.get("/", response_model=ApiResponse[Page[ReleaseItem]], summary="发布列表")
def list_releases(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    application_id: Optional[int] = Query(None, ge=1),
    environment_id: Optional[int] = Query(None, ge=1),
    pipeline_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None),
    approval_status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    skip: Optional[int] = Query(None, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=200),
):
    page, page_size = _page_from_params(page, page_size, skip, limit)
    return ok(
        CIService.list_release_items(
            db,
            page=page,
            page_size=page_size,
            application_id=application_id,
            environment_id=environment_id,
            pipeline_id=pipeline_id,
            status=status,
            approval_status=approval_status,
            keyword=keyword,
        )
    )


@release_router.post("/", response_model=ApiResponse[ReleaseItem], summary="创建发布")
def create_release(
    body: ReleaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    release = ReleaseService.create_release(
        db=db,
        application_id=body.application_id,
        environment_id=body.environment_id,
        created_by=current_user.id,
        release_type=body.release_type,
        strategy_id=body.strategy_id,
        pipeline_id=body.pipeline_id,
        release_notes=body.release_notes,
        version=body.version,
        branch=body.branch,
        build_number=body.build_number,
        config=body.config,
    )
    return ok(_release_item_by_id(db, release.id), message="创建成功")


@release_router.get("/{release_id}", response_model=ApiResponse[ReleaseDetailItem], summary="发布详情")
def get_release(
    release_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    release = ReleaseService.get_release(db, release_id)
    if not release:
        raise AppException("发布单不存在", status_code=404)
    return ok(_release_detail(db, release))


@release_router.patch("/{release_id}", response_model=ApiResponse[ReleaseItem], summary="更新发布")
def update_release(
    release_id: int,
    body: ReleaseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    release = ReleaseService.get_release(db, release_id)
    if not release:
        raise AppException("发布单不存在", status_code=404)
    data = body.model_dump(exclude_unset=True)
    for field, value in data.items():
        if hasattr(release, field):
            setattr(release, field, value)
    if release.started_at and release.completed_at and not release.duration_seconds:
        release.duration_seconds = max(0, int((release.completed_at - release.started_at).total_seconds()))
    db.commit()
    ReleaseService.add_history(
        db=db,
        release_id=release.id,
        action="update",
        actor_id=current_user.id,
        status=release.status,
        message="发布记录已更新",
        details={"fields": list(data.keys())},
    )
    return ok(_release_item_by_id(db, release.id), message="更新成功")


@release_router.post("/{release_id}/approve", response_model=ApiResponse[ReleaseItem], summary="批准发布")
def approve_release(
    release_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    release = ReleaseService.approve_release(db, release_id, current_user.id)
    return ok(_release_item_by_id(db, release.id), message="批准成功")


@release_router.post("/{release_id}/reject", response_model=ApiResponse[ReleaseItem], summary="拒绝发布")
def reject_release(
    release_id: int,
    body: ReleaseReject,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    release = ReleaseService.reject_release(db, release_id, current_user.id, body.message)
    return ok(_release_item_by_id(db, release.id), message="拒绝成功")


@release_router.post("/{release_id}/execute", response_model=ApiResponse[PipelineTriggerResult | ReleaseItem], summary="执行发布")
async def execute_release(
    release_id: int,
    body: PipelineTrigger = PipelineTrigger(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    release = ReleaseService.execute_release(db, release_id, current_user.id)
    if not release.pipeline_id:
        return ok(_release_item_by_id(db, release.id), message="启动成功")
    pipeline = CIService.get_pipeline(db, release.pipeline_id)
    if not pipeline:
        message = "发布关联流水线不存在"
        _mark_release_failed(db, release, current_user.id, message)
        raise AppException(message, status_code=404)
    provider = _provider_for_pipeline(db, pipeline)
    branch = body.branch or release.branch or pipeline.default_branch
    parameters = dict(body.parameters or {})
    if release.release_type == "rollback":
        config = release.config or {}
        parameters.setdefault("ROLLBACK_TARGET_VERSION", release.version or "")
        parameters.setdefault("ROLLBACK_TARGET_BUILD", release.build_number or "")
        parameters.setdefault("ROLLBACK_SOURCE_RELEASE_ID", str(config.get("source_release_id") or ""))
        parameters.setdefault("ROLLBACK_TARGET_RELEASE_ID", str(config.get("target_release_id") or ""))
    try:
        build_number = await provider.trigger_pipeline(
            project_key=pipeline.project_key or pipeline.pipeline_key,
            pipeline_key=pipeline.pipeline_key,
            branch=branch,
            parameters=parameters,
        )
    except Exception as exc:
        message = getattr(exc, "message", str(exc)) or "触发流水线失败"
        _mark_release_failed(db, release, current_user.id, message)
        if isinstance(exc, AppException):
            raise
        raise AppException(f"触发流水线失败: {message}", status_code=502) from exc
    release.build_number = build_number
    release.branch = branch
    release.started_at = release.started_at or utcnow()
    db.commit()
    build = CIService.record_build(
        db=db,
        pipeline_id=pipeline.id,
        build_number=build_number,
        status="running",
        branch=branch,
        triggered_by=current_user.username,
        started_at=release.started_at,
    )
    synced_release = CIService.sync_release_for_build(db, build=build, operator_id=current_user.id)
    return ok(
        PipelineTriggerResult(
            pipeline=_pipeline_item(db, pipeline),
            build=_build_item(build, synced_release.id if synced_release else release.id),
            release_id=synced_release.id if synced_release else release.id,
        ),
        message="发布已启动并触发流水线",
    )
