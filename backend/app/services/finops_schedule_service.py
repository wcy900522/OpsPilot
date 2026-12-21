"""Configuration and actual dispatch outcomes for the daily FinOps plan."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.platform_health import PlatformHealthSnapshot
from app.models.user import User
from app.services.rbac_service import RBACService

OUTCOME_KEY = "finops_daily_dispatch"
DAILY_HOUR_UTC = 2
DAILY_MINUTE_UTC = 15


def configured_actor(db: Session) -> tuple[User | None, str | None]:
    if settings.finops_scheduler_actor_id is None:
        return None, "尚未配置 FinOps 每日任务的专用执行账号，请由管理员配置。"
    actor = db.get(User, settings.finops_scheduler_actor_id)
    if actor is None or not RBACService.check_permission(db, actor.id, "finops", "cost_sync"):
        return None, "FinOps 每日任务的执行账号不存在、已停用或不具备要求的权限。"
    return actor, None


def record_dispatch(db: Session, *, status: str, detail: str, tasks: list[dict] | None = None, now: datetime | None = None):
    """Keep the latest real invocation in a separate existing snapshot row.

    The health refresher never writes this key. Outcome recording therefore
    cannot be lost when it refreshes the public FinOps readiness snapshot.
    No artificial execution task or unaudited actor is created for a skip.
    """
    from sqlalchemy import select

    now = now or datetime.now(timezone.utc)
    row = db.scalar(select(PlatformHealthSnapshot).where(PlatformHealthSnapshot.service_key == OUTCOME_KEY))
    if row is None:
        row = PlatformHealthSnapshot(service_key=OUTCOME_KEY, service_name="FinOps 每日计划触发结果")
        db.add(row)
    row.status = status
    row.source = "scheduler_daily_dispatch"
    row.detail = detail
    row.observed_at = now
    row.expires_at = now + timedelta(days=7)
    row.payload = {"tasks": tasks or []}
    db.commit()


def schedule_checks(db: Session, now: datetime) -> list[dict]:
    from sqlalchemy import select

    actor, error = configured_actor(db)
    checks = [{"key": "actor", "label": "执行配置", "status": "healthy" if actor else "unconfigured",
               "detail": error or "专用执行账号有效；每日 10:15（北京时间）触发。"}]
    due = now.replace(hour=DAILY_HOUR_UTC, minute=DAILY_MINUTE_UTC, second=0, microsecond=0)
    if now < due:
        due -= timedelta(days=1)
    row = db.scalar(select(PlatformHealthSnapshot).where(PlatformHealthSnapshot.service_key == OUTCOME_KEY))
    observed = row.observed_at if row else None
    if observed and observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    if observed and due <= observed <= now:
        status = {"enqueued": "healthy", "skipped": "blocked", "failed": "unavailable"}.get(row.status, "unknown")
        detail = row.detail
    elif now - due < timedelta(minutes=5):
        status, detail = "unknown", "当前轮次正在等待触发记录，稍后刷新。"
    else:
        status, detail = "unknown", "尚未观测到本轮每日计划触发记录；不代表已成功执行。"
    checks.append({"key": "dispatch", "label": "最近计划触发", "status": status,
                   "detail": detail, "observed_at": observed.isoformat() if observed else None})
    return checks
