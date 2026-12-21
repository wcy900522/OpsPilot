"""Collection and query service for short-term Kubernetes Event history."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.models.k8s import K8sCluster
from app.models.kubernetes_event import KubernetesEventRecord
from app.services.kubernetes_gateway import KubernetesGateway


def _as_utc(value: str | datetime | None, fallback: datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return fallback
    else:
        return fallback
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class KubernetesEventService:
    """Persist only the Event stream; never cache Kubernetes resources."""

    @staticmethod
    def upsert_events(
        db: Session,
        cluster_id: int,
        items: list[dict[str, Any]],
        *,
        observed_at: datetime | None = None,
    ) -> dict[str, int]:
        observed_at = observed_at or datetime.now(timezone.utc)
        valid = [item for item in items if item.get("uid")]
        event_uids = list({str(item["uid"]) for item in valid})
        existing = {
            row.event_uid: row
            for row in db.scalars(
                select(KubernetesEventRecord).where(
                    KubernetesEventRecord.cluster_id == cluster_id,
                    KubernetesEventRecord.event_uid.in_(event_uids),
                )
            ).all()
        } if event_uids else {}

        inserted = 0
        updated = 0
        for item in valid:
            event_uid = str(item["uid"])
            record = existing.get(event_uid)
            if record is None:
                record = KubernetesEventRecord(
                    cluster_id=cluster_id,
                    event_uid=event_uid,
                    event_name=str(item.get("name") or event_uid),
                    first_observed_at=observed_at,
                    last_observed_at=observed_at,
                    last_event_at=_as_utc(item.get("event_time"), observed_at),
                )
                db.add(record)
                existing[event_uid] = record
                inserted += 1
            else:
                updated += 1

            record.event_name = str(item.get("name") or record.event_name)
            record.namespace = item.get("namespace")
            record.resource_version = item.get("resource_version")
            record.event_type = str(item.get("type") or "Normal")[:32]
            record.reason = item.get("reason")
            record.message = item.get("message")
            record.count = max(1, int(item.get("count") or 1))
            record.regarding_api_version = item.get("regarding_api_version")
            record.regarding_kind = item.get("regarding_kind")
            record.regarding_namespace = item.get("regarding_namespace")
            record.regarding_name = item.get("regarding_name")
            record.regarding_uid = item.get("regarding_uid")
            record.source_component = item.get("source_component")
            record.source_host = item.get("source_host")
            record.reporting_controller = item.get("reporting_controller")
            record.reporting_instance = item.get("reporting_instance")
            record.first_event_at = _as_utc(item.get("first_event_time"), observed_at)
            record.last_event_at = _as_utc(item.get("event_time"), observed_at)
            record.last_observed_at = observed_at

        return {"observed": len(items), "inserted": inserted, "updated": updated, "skipped": len(items) - len(valid)}

    @classmethod
    async def collect(
        cls,
        db: Session,
        cluster: K8sCluster,
        *,
        retention_days: int = 30,
    ) -> dict[str, Any]:
        observed_at = datetime.now(timezone.utc)
        all_items: list[dict[str, Any]] = []
        cursor: str | None = None
        pages = 0
        async with KubernetesGateway(cluster, timeout=45) as gateway:
            while True:
                page = await gateway.list_resources("events", limit=500, continue_token=cursor)
                all_items.extend(page["items"])
                pages += 1
                cursor = page.get("continue_token")
                if not cursor:
                    break
                if pages >= 100:
                    raise RuntimeError("Kubernetes Event collection exceeded 50,000 objects")

        stats = cls.upsert_events(db, cluster.id, all_items, observed_at=observed_at)
        cutoff = observed_at - timedelta(days=max(7, retention_days))
        pruned = db.execute(
            delete(KubernetesEventRecord).where(
                KubernetesEventRecord.cluster_id == cluster.id,
                KubernetesEventRecord.last_event_at < cutoff,
            )
        ).rowcount or 0
        db.commit()
        return {**stats, "pruned": pruned, "pages": pages, "observed_at": observed_at.isoformat()}

    @staticmethod
    def history(
        db: Session,
        cluster_id: int,
        *,
        hours: int,
        namespace: str | None = None,
        event_type: str | None = None,
        keyword: str | None = None,
        regarding_uid: str | None = None,
        allowed_namespaces: set[str] | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        filters = [
            KubernetesEventRecord.cluster_id == cluster_id,
            KubernetesEventRecord.last_event_at >= cutoff,
        ]
        if namespace:
            filters.append(KubernetesEventRecord.namespace == namespace)
        elif allowed_namespaces is not None:
            filters.append(KubernetesEventRecord.namespace.in_(sorted(allowed_namespaces)))
        if event_type:
            filters.append(KubernetesEventRecord.event_type == event_type)
        if regarding_uid:
            filters.append(KubernetesEventRecord.regarding_uid == regarding_uid)
        if keyword:
            pattern = f"%{keyword}%"
            filters.append(or_(
                KubernetesEventRecord.event_name.ilike(pattern),
                KubernetesEventRecord.reason.ilike(pattern),
                KubernetesEventRecord.message.ilike(pattern),
                KubernetesEventRecord.regarding_name.ilike(pattern),
            ))

        total = db.scalar(select(func.count(KubernetesEventRecord.id)).where(*filters)) or 0
        records = db.scalars(
            select(KubernetesEventRecord)
            .where(*filters)
            .order_by(KubernetesEventRecord.last_event_at.desc(), KubernetesEventRecord.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        items = [KubernetesEventService.serialize(item) for item in records]
        return {
            "items": items,
            "total": total,
            "continue_token": str(offset + limit) if offset + len(items) < total else None,
            "remaining_item_count": max(0, total - offset - len(items)),
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "source": "event-history",
            "stale": False,
        }

    @staticmethod
    def serialize(item: KubernetesEventRecord) -> dict[str, Any]:
        return {
            "record_id": item.id,
            "uid": item.event_uid,
            "resource_version": item.resource_version,
            "api_version": "v1",
            "kind": "Event",
            "name": item.event_name,
            "namespace": item.namespace,
            "labels": {},
            "annotations": {},
            "status": item.event_type,
            "type": item.event_type,
            "reason": item.reason,
            "message": item.message,
            "object": f"{item.regarding_kind or ''}/{item.regarding_name or ''}".strip("/"),
            "count": item.count,
            "event_time": item.last_event_at.isoformat(),
            "first_event_time": item.first_event_at.isoformat() if item.first_event_at else None,
            "regarding_api_version": item.regarding_api_version,
            "regarding_kind": item.regarding_kind,
            "regarding_namespace": item.regarding_namespace,
            "regarding_name": item.regarding_name,
            "regarding_uid": item.regarding_uid,
            "source_component": item.source_component,
            "source_host": item.source_host,
            "reporting_controller": item.reporting_controller,
            "reporting_instance": item.reporting_instance,
            "first_observed_at": item.first_observed_at.isoformat(),
            "last_observed_at": item.last_observed_at.isoformat(),
        }
