"""Audited orchestration for controlled Helm lifecycle operations."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from time import perf_counter
from typing import Any, Awaitable, Callable
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.kubernetes_helm import KubernetesHelmOperation
from app.models.user import User
from app.services.helm_runner import HelmCommandError


class KubernetesHelmService:
    @staticmethod
    def _values_hash(values: dict[str, Any] | None) -> str | None:
        if not values:
            return None
        payload = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(payload).hexdigest()

    @classmethod
    async def execute(
        cls,
        db: Session,
        *,
        cluster_id: int,
        namespace: str,
        release_name: str,
        action: str,
        user: User,
        client_ip: str | None,
        operation: Callable[[], Awaitable[None]],
        chart: str | None = None,
        chart_version: str | None = None,
        revision: int | None = None,
        values: dict[str, Any] | None = None,
        dry_run: bool = False,
        command: list[Any] | None = None,
    ) -> KubernetesHelmOperation:
        stale_before = datetime.now(timezone.utc) - timedelta(hours=1)
        db.execute(
            update(KubernetesHelmOperation)
            .where(
                KubernetesHelmOperation.status == "running",
                KubernetesHelmOperation.started_at < stale_before,
            )
            .values(status="failed", error="后端异常退出，操作状态已恢复", finished_at=datetime.now(timezone.utc))
        )
        record = KubernetesHelmOperation(
            operation_id=uuid4().hex,
            cluster_id=cluster_id,
            namespace=namespace,
            release_name=release_name,
            action=action,
            chart=chart,
            chart_version=chart_version,
            requested_revision=revision,
            status="running",
            dry_run=dry_run,
            values_sha256=cls._values_hash(values),
            command=command,
            user_id=user.id,
            username=user.username,
            client_ip=client_ip,
            started_at=datetime.now(timezone.utc),
        )
        db.add(record)
        try:
            db.commit()
            db.refresh(record)
        except IntegrityError as exc:
            db.rollback()
            raise AppException("该Helm Release已有正在执行的操作", status_code=409) from exc

        started = perf_counter()
        try:
            await operation()
            record.status = "validated" if dry_run else "succeeded"
        except Exception as exc:
            record.status = "failed"
            record.error = str(exc)[:4000]
            if isinstance(exc, HelmCommandError):
                raise AppException(
                    f"Helm执行失败: {str(exc)[:1000]}",
                    status_code=422,
                    code="helm_command_failed",
                ) from exc
            raise
        finally:
            record.finished_at = datetime.now(timezone.utc)
            record.duration_ms = int((perf_counter() - started) * 1000)
            db.commit()
            db.refresh(record)
        return record

    @staticmethod
    def serialize(item: KubernetesHelmOperation) -> dict[str, Any]:
        return {
            "operation_id": item.operation_id,
            "cluster_id": item.cluster_id,
            "namespace": item.namespace,
            "release_name": item.release_name,
            "action": item.action,
            "chart": item.chart,
            "chart_version": item.chart_version,
            "requested_revision": item.requested_revision,
            "status": item.status,
            "dry_run": item.dry_run,
            "values_sha256": item.values_sha256,
            "username": item.username,
            "client_ip": item.client_ip,
            "started_at": item.started_at.isoformat(),
            "finished_at": item.finished_at.isoformat() if item.finished_at else None,
            "duration_ms": item.duration_ms,
            "error": item.error,
        }
