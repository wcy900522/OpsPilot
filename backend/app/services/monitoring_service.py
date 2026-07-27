"""Monitoring Center service layer with real datasource integrations."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Iterable

import httpx
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.crypto import decrypt, encrypt
from app.core.exceptions import AppException
from app.models.application import Application
from app.models.cloud_resource import CloudResource
from app.models.environment import Environment
from app.models.k8s import K8sCluster, K8sDeployment, K8sIngressResource, K8sNamespace, K8sServiceResource
from app.models.monitoring import (
    MonitorAlert,
    MonitorAlertRule,
    MonitorAnnotation,
    MonitorDashboard,
    MonitorDashboardWidget,
    MonitorDatasource,
    MonitorMetric,
    MonitorNotification,
    MonitorSla,
    MonitorTarget,
)
from app.schemas.common import Page
from app.services.server_resource_filter import server_resource_condition


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _page(db: Session, stmt: Select, count_stmt: Select, page: int, page_size: int):
    total = int(db.scalar(count_stmt) or 0)
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return Page.create(items=items, total=total, page=page, page_size=page_size)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


class MonitoringService:
    """Monitoring CRUD, discovery and Prometheus/AlertManager integrations."""

    SORTABLE = {"id", "name", "created_at", "updated_at", "status", "severity", "starts_at", "period_end", "sort_order"}

    @staticmethod
    def _sort_column(model, sort: str):
        if sort not in MonitoringService.SORTABLE:
            sort = "created_at"
        return getattr(model, sort, getattr(model, "created_at"))

    @staticmethod
    def list_rows(
        db: Session,
        model,
        *,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        keyword_columns: Iterable[str] = ("name",),
        filters: list[Any] | None = None,
        sort: str = "created_at",
        order: str = "desc",
    ):
        conditions = [model.is_deleted.is_(False)]
        if filters:
            conditions.extend(filters)
        if keyword:
            search = f"%{keyword.strip()}%"
            clauses = [getattr(model, col).ilike(search) for col in keyword_columns if hasattr(model, col)]
            if clauses:
                conditions.append(or_(*clauses))
        stmt = select(model).where(*conditions)
        count_stmt = select(func.count(model.id)).where(*conditions)
        sort_col = MonitoringService._sort_column(model, sort)
        stmt = stmt.order_by(sort_col.asc() if order == "asc" else sort_col.desc())
        return _page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def get_or_404(db: Session, model, row_id: int):
        row = db.get(model, row_id)
        if not row or row.is_deleted:
            raise AppException("数据不存在", status_code=404)
        return row

    @staticmethod
    def create_datasource(db: Session, data: dict[str, Any], user_id: int) -> MonitorDatasource:
        row = MonitorDatasource(
            name=data["name"],
            datasource_type=data.get("datasource_type", "prometheus"),
            base_url=str(data["base_url"]).rstrip("/"),
            auth_type=data.get("auth_type") or "none",
            username=data.get("username"),
            password_encrypted=encrypt(data.get("password")),
            token_encrypted=encrypt(data.get("token")),
            verify_tls=bool(data.get("verify_tls", True)),
            labels=data.get("labels"),
            enabled=bool(data.get("enabled", True)),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def update_datasource(db: Session, row_id: int, data: dict[str, Any], user_id: int) -> MonitorDatasource:
        row = MonitoringService.get_or_404(db, MonitorDatasource, row_id)
        for key in ("name", "auth_type", "username", "verify_tls", "labels", "enabled"):
            if key in data:
                setattr(row, key, data[key])
        if data.get("base_url") is not None:
            row.base_url = str(data["base_url"]).rstrip("/")
        if data.get("password") is not None:
            row.password_encrypted = encrypt(data["password"])
        if data.get("token") is not None:
            row.token_encrypted = encrypt(data["token"])
        row.updated_by = user_id
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def soft_delete(db: Session, model, row_id: int, user_id: int) -> None:
        row = MonitoringService.get_or_404(db, model, row_id)
        row.is_deleted = True
        row.updated_by = user_id
        db.commit()

    @staticmethod
    def _http_client(ds: MonitorDatasource, *, timeout: float = 10) -> httpx.Client:
        headers = {}
        auth = None
        if ds.auth_type == "bearer" and ds.token_encrypted:
            headers["Authorization"] = f"Bearer {decrypt(ds.token_encrypted)}"
        elif ds.auth_type == "basic" and ds.username:
            auth = (ds.username, decrypt(ds.password_encrypted) or "")
        return httpx.Client(
            base_url=ds.base_url.rstrip("/"),
            headers=headers,
            auth=auth,
            verify=ds.verify_tls,
            timeout=timeout,
        )

    @staticmethod
    def test_datasource(db: Session, ds_id: int) -> dict[str, Any]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        path = "/api/v1/status/runtimeinfo" if ds.datasource_type == "prometheus" else "/api/v2/status"
        try:
            with MonitoringService._http_client(ds) as client:
                response = client.get(path)
                response.raise_for_status()
                payload = response.json()
            ds.status = "active"
            ds.last_error = None
            ds.last_sync_at = utcnow()
            db.commit()
            return {"status": "active", "response": payload}
        except Exception as exc:  # noqa: BLE001
            ds.status = "error"
            ds.last_error = str(exc)
            db.commit()
            raise AppException(f"监控数据源连接失败: {exc}", status_code=502) from exc

    @staticmethod
    def prometheus_query(db: Session, ds_id: int, query: str, time: datetime | None = None) -> dict[str, Any]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        if ds.datasource_type != "prometheus":
            raise AppException("数据源不是 Prometheus", status_code=400)
        params: dict[str, Any] = {"query": query}
        if time:
            params["time"] = time.timestamp()
        try:
            with MonitoringService._http_client(ds) as client:
                response = client.get("/api/v1/query", params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            raise AppException(f"Prometheus 查询失败: {exc}", status_code=502) from exc

    @staticmethod
    def prometheus_range_query(
        db: Session, ds_id: int, query: str, start: datetime, end: datetime, step: str
    ) -> dict[str, Any]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        if ds.datasource_type != "prometheus":
            raise AppException("数据源不是 Prometheus", status_code=400)
        params = {"query": query, "start": start.timestamp(), "end": end.timestamp(), "step": step}
        try:
            with MonitoringService._http_client(ds) as client:
                response = client.get("/api/v1/query_range", params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            raise AppException(f"Prometheus 范围查询失败: {exc}", status_code=502) from exc

    @staticmethod
    def validate_promql(db: Session, ds_id: int, query: str) -> dict[str, Any]:
        payload = MonitoringService.prometheus_query(db, ds_id, query)
        return {"valid": payload.get("status") == "success", "resultType": payload.get("data", {}).get("resultType")}

    @staticmethod
    def sync_targets(db: Session, ds_id: int, user_id: int) -> dict[str, int]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        if ds.datasource_type != "prometheus":
            raise AppException("数据源不是 Prometheus", status_code=400)
        with MonitoringService._http_client(ds) as client:
            response = client.get("/api/v1/targets", params={"state": "any"})
            response.raise_for_status()
            payload = response.json()
        active = payload.get("data", {}).get("activeTargets", []) or []
        dropped = payload.get("data", {}).get("droppedTargets", []) or []
        count = 0
        for item in active + dropped:
            labels = item.get("labels") or item.get("discoveredLabels") or {}
            scrape_url = item.get("scrapeUrl") or labels.get("__address__") or ""
            external_id = f"{ds.id}:{scrape_url}:{labels.get('job', '')}:{labels.get('instance', '')}"
            row = db.scalar(select(MonitorTarget).where(MonitorTarget.datasource_id == ds.id, MonitorTarget.external_id == external_id))
            if row is None:
                row = MonitorTarget(datasource_id=ds.id, external_id=external_id, created_by=user_id)
                db.add(row)
            row.target_type = MonitoringService._target_type_from_labels(labels)
            row.name = labels.get("instance") or labels.get("pod") or labels.get("job") or scrape_url or external_id
            row.address = scrape_url or labels.get("__address__")
            row.status = item.get("health") or ("dropped" if item in dropped else "unknown")
            row.health = item.get("health")
            row.labels = labels
            row.last_error = item.get("lastError") or None
            row.last_scrape_at = MonitoringService._parse_dt(item.get("lastScrape"))
            row.resource_id = MonitoringService._match_resource_id(db, labels)
            row.cluster_id = MonitoringService._match_cluster_id(db, labels)
            row.updated_by = user_id
            row.is_deleted = False
            count += 1
        ds.last_sync_at = utcnow()
        ds.status = "active"
        ds.last_error = None
        db.commit()
        return {"synced": count}

    @staticmethod
    def sync_metrics(db: Session, ds_id: int, user_id: int) -> dict[str, int]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        if ds.datasource_type != "prometheus":
            raise AppException("数据源不是 Prometheus", status_code=400)
        with MonitoringService._http_client(ds) as client:
            response = client.get("/api/v1/metadata")
            response.raise_for_status()
            payload = response.json()
        count = 0
        for metric_name, entries in (payload.get("data") or {}).items():
            entry = entries[0] if entries else {}
            row = db.scalar(select(MonitorMetric).where(MonitorMetric.datasource_id == ds.id, MonitorMetric.metric_name == metric_name))
            if row is None:
                row = MonitorMetric(datasource_id=ds.id, metric_name=metric_name, created_by=user_id)
                db.add(row)
            row.metric_type = entry.get("type")
            row.help_text = entry.get("help")
            row.unit = entry.get("unit")
            row.updated_by = user_id
            row.is_deleted = False
            count += 1
        ds.last_sync_at = utcnow()
        db.commit()
        return {"synced": count}

    @staticmethod
    def sync_alerts(db: Session, ds_id: int, user_id: int) -> dict[str, int]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        if ds.datasource_type == "alertmanager":
            path = "/api/v2/alerts"
            data_key = None
        elif ds.datasource_type == "prometheus":
            path = "/api/v1/alerts"
            data_key = "alerts"
        else:
            raise AppException("不支持的数据源类型", status_code=400)
        with MonitoringService._http_client(ds) as client:
            response = client.get(path)
            response.raise_for_status()
            payload = response.json()
        alerts = payload if data_key is None and isinstance(payload, list) else payload.get("data", {}).get(data_key, [])
        count = 0
        for item in alerts or []:
            labels = item.get("labels") or {}
            annotations = item.get("annotations") or {}
            fingerprint = item.get("fingerprint") or MonitoringService._fingerprint(labels, item.get("startsAt") or item.get("activeAt"))
            row = db.scalar(select(MonitorAlert).where(MonitorAlert.fingerprint == fingerprint))
            if row is None:
                row = MonitorAlert(fingerprint=fingerprint, created_by=user_id)
                db.add(row)
            row.datasource_id = ds.id if ds.datasource_type == "prometheus" else row.datasource_id
            row.alertmanager_id = ds.id if ds.datasource_type == "alertmanager" else row.alertmanager_id
            row.name = labels.get("alertname") or item.get("name") or "unknown"
            row.severity = labels.get("severity") or "warning"
            row.status = item.get("status", {}).get("state") if isinstance(item.get("status"), dict) else item.get("state", "firing")
            row.source = ds.name
            row.summary = annotations.get("summary")
            row.description = annotations.get("description")
            row.labels = labels
            row.annotations = annotations
            row.starts_at = MonitoringService._parse_dt(item.get("startsAt") or item.get("activeAt"))
            row.ends_at = MonitoringService._parse_dt(item.get("endsAt"))
            row.resource_id = MonitoringService._match_resource_id(db, labels)
            row.application_id = MonitoringService._match_application_id(db, labels)
            row.cluster_id = MonitoringService._match_cluster_id(db, labels)
            row.updated_by = user_id
            row.is_deleted = False
            count += 1
        ds.last_sync_at = utcnow()
        db.commit()
        return {"synced": count}

    @staticmethod
    def alert_action(db: Session, alert_ids: list[int], action: str, user_id: int) -> dict[str, int]:
        rows = db.execute(select(MonitorAlert).where(MonitorAlert.id.in_(alert_ids), MonitorAlert.is_deleted.is_(False))).scalars().all()
        now = utcnow()
        for row in rows:
            if action == "ack":
                row.status = "acknowledged"
                row.acknowledged_at = now
                row.acknowledged_by = user_id
            elif action == "recover":
                row.status = "resolved"
                row.ends_at = row.ends_at or now
            elif action == "close":
                row.status = "closed"
                row.closed_at = now
            row.updated_by = user_id
            db.add(
                MonitorAnnotation(
                    event_time=now,
                    event_type=f"alert.{action}",
                    title=f"{row.name} {action}",
                    description=row.summary or row.description,
                    scope_type="alert",
                    scope_id=row.id,
                    payload={
                        "alert_id": row.id,
                        "fingerprint": row.fingerprint,
                        "severity": row.severity,
                        "resource_id": row.resource_id,
                        "application_id": row.application_id,
                        "operator_id": user_id,
                    },
                    created_by=user_id,
                    updated_by=user_id,
                )
            )
        db.commit()
        return {"updated": len(rows)}

    @staticmethod
    def alert_action_with_dispatch(db: Session, alert_ids: list[int], action: str, user_id: int, sender) -> dict[str, int]:
        result = MonitoringService.alert_action(db, alert_ids, action, user_id)
        dispatch_results = MonitoringService.dispatch_alert_notifications(db, alert_ids, user_id, sender)
        result["dispatched"] = len([item for item in dispatch_results if item.get("delivered")])
        return result

    @staticmethod
    def converged_alerts(
        db: Session,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        status: str | None = None,
        severity: str | None = None,
    ) -> Page[dict[str, Any]]:
        conditions = [MonitorAlert.is_deleted.is_(False)]
        if status:
            conditions.append(MonitorAlert.status == status)
        if severity:
            conditions.append(MonitorAlert.severity == severity)
        if keyword:
            like = f"%{keyword.strip()}%"
            conditions.append(or_(MonitorAlert.name.ilike(like), MonitorAlert.summary.ilike(like), MonitorAlert.description.ilike(like)))
        rows = db.execute(select(MonitorAlert).where(*conditions).order_by(MonitorAlert.starts_at.desc().nullslast(), MonitorAlert.created_at.desc()).limit(5000)).scalars().all()
        groups: dict[str, dict[str, Any]] = {}
        active_status = {"firing", "active"}
        for row in rows:
            labels = row.labels or {}
            key_parts = [
                row.name or "unknown",
                row.severity or "warning",
                str(row.resource_id or labels.get("instance") or labels.get("pod") or ""),
                str(row.application_id or labels.get("application") or labels.get("app") or ""),
                str(row.cluster_id or labels.get("cluster") or ""),
                row.source or "",
            ]
            fingerprint = hashlib.sha256("|".join(key_parts).encode("utf-8")).hexdigest()
            item = groups.get(fingerprint)
            if not item:
                item = {
                    "fingerprint": fingerprint,
                    "name": row.name,
                    "severity": row.severity,
                    "status": row.status,
                    "source": row.source,
                    "resource_id": row.resource_id,
                    "application_id": row.application_id,
                    "cluster_id": row.cluster_id,
                    "alert_count": 0,
                    "active_count": 0,
                    "acknowledged_count": 0,
                    "latest_started_at": row.starts_at,
                    "latest_ended_at": row.ends_at,
                    "summary": row.summary or row.description,
                    "labels": row.labels,
                    "annotations": row.annotations,
                }
                groups[fingerprint] = item
            item["alert_count"] += 1
            if row.status in active_status:
                item["active_count"] += 1
            if row.status == "acknowledged":
                item["acknowledged_count"] += 1
            latest = item.get("latest_started_at")
            if row.starts_at and (not latest or row.starts_at > latest):
                item["latest_started_at"] = row.starts_at
                item["latest_ended_at"] = row.ends_at
                item["status"] = row.status
                item["summary"] = row.summary or row.description
                item["labels"] = row.labels
                item["annotations"] = row.annotations
        items = sorted(groups.values(), key=lambda item: item.get("latest_started_at") or item.get("latest_ended_at") or utcnow(), reverse=True)
        total = len(items)
        return Page.create(items[(page - 1) * page_size : (page - 1) * page_size + page_size], total=total, page=page, page_size=page_size)

    @staticmethod
    def notification_targets(db: Session, alert_ids: list[int]) -> list[dict[str, Any]]:
        alerts = db.execute(select(MonitorAlert).where(MonitorAlert.id.in_(alert_ids), MonitorAlert.is_deleted.is_(False))).scalars().all()
        notifications = db.execute(select(MonitorNotification).where(MonitorNotification.is_deleted.is_(False), MonitorNotification.enabled.is_(True))).scalars().all()
        results: list[dict[str, Any]] = []
        for channel in notifications:
            matched_alerts = [alert for alert in alerts if MonitoringService._notification_matches(channel.policy or {}, alert)]
            results.append(
                {
                    "notification_id": channel.id,
                    "notification_name": channel.name,
                    "channel_type": channel.channel_type,
                    "matched": bool(matched_alerts),
                    "alert_ids": [alert.id for alert in matched_alerts],
                    "reason": None if matched_alerts else "policy_not_matched",
                }
            )
        return results

    @staticmethod
    def dispatch_alert_notifications(db: Session, alert_ids: list[int], user_id: int, sender) -> list[dict[str, Any]]:
        alerts = db.execute(select(MonitorAlert).where(MonitorAlert.id.in_(alert_ids), MonitorAlert.is_deleted.is_(False))).scalars().all()
        if not alerts:
            return []
        notifications = db.execute(select(MonitorNotification).where(MonitorNotification.is_deleted.is_(False), MonitorNotification.enabled.is_(True))).scalars().all()
        results: list[dict[str, Any]] = []
        for channel in notifications:
            matched_alerts = [alert for alert in alerts if MonitoringService._notification_matches(channel.policy or {}, alert)]
            if not matched_alerts:
                results.append(
                    {
                        "notification_id": channel.id,
                        "notification_name": channel.name,
                        "channel_type": channel.channel_type,
                        "matched": False,
                        "delivered": False,
                        "reason": "policy_not_matched",
                    }
                )
                continue
            payload = MonitoringService._notification_payload(matched_alerts)
            try:
                sender(channel, payload)
                channel.last_error = None
                results.append(
                    {
                        "notification_id": channel.id,
                        "notification_name": channel.name,
                        "channel_type": channel.channel_type,
                        "matched": True,
                        "delivered": True,
                        "payload": payload,
                    }
                )
                db.add(
                    MonitorAnnotation(
                        event_time=utcnow(),
                        event_type="alert.notification",
                        title=f"告警通知已发送: {channel.name}",
                        description=payload.get("message"),
                        scope_type="notification",
                        scope_id=channel.id,
                        payload={"alert_ids": [alert.id for alert in matched_alerts], "channel_type": channel.channel_type},
                        created_by=user_id,
                        updated_by=user_id,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                channel.last_error = str(exc)
                results.append(
                    {
                        "notification_id": channel.id,
                        "notification_name": channel.name,
                        "channel_type": channel.channel_type,
                        "matched": True,
                        "delivered": False,
                        "reason": str(exc),
                        "payload": payload,
                    }
                )
        db.commit()
        return results

    @staticmethod
    def overview(db: Session) -> dict[str, int]:
        return {
            "datasource_count": int(db.scalar(select(func.count(MonitorDatasource.id)).where(MonitorDatasource.is_deleted.is_(False))) or 0),
            "active_datasource_count": int(db.scalar(select(func.count(MonitorDatasource.id)).where(MonitorDatasource.is_deleted.is_(False), MonitorDatasource.status == "active")) or 0),
            "target_count": int(db.scalar(select(func.count(MonitorTarget.id)).where(MonitorTarget.is_deleted.is_(False))) or 0),
            "firing_alert_count": int(db.scalar(select(func.count(MonitorAlert.id)).where(MonitorAlert.is_deleted.is_(False), MonitorAlert.status.in_(["firing", "active"]))) or 0),
            "critical_alert_count": int(db.scalar(select(func.count(MonitorAlert.id)).where(MonitorAlert.is_deleted.is_(False), MonitorAlert.severity.in_(["critical", "fatal"]))) or 0),
            "resource_count": int(db.scalar(select(func.count(CloudResource.id))) or 0),
            "k8s_cluster_count": int(db.scalar(select(func.count(K8sCluster.id))) or 0),
            "application_count": int(db.scalar(select(func.count(Application.id))) or 0),
        }

    @staticmethod
    def host_objects(db: Session, page: int, page_size: int, keyword: str | None = None):
        conditions = [server_resource_condition()]
        if keyword:
            search = f"%{keyword}%"
            conditions.append(or_(CloudResource.instance_name.ilike(search), CloudResource.private_ip.ilike(search), CloudResource.public_ip.ilike(search)))
        total = int(db.scalar(select(func.count(CloudResource.id)).where(*conditions)) or 0)
        rows = db.execute(select(CloudResource).where(*conditions).order_by(CloudResource.sync_time.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
        items = [
            {
                "id": r.id,
                "name": r.instance_name or r.instance_id,
                "object_type": "host",
                "status": r.status,
                "primary_ip": r.private_ip or r.public_ip,
                "metadata": {"cloud_type": r.cloud_type, "region": r.region, "os_type": r.os_type},
                "metrics": None,
            }
            for r in rows
        ]
        return Page.create(items=items, total=total, page=page, page_size=page_size)

    @staticmethod
    def k8s_objects(db: Session, page: int, page_size: int, keyword: str | None = None):
        conditions = []
        if keyword:
            conditions.append(K8sCluster.name.ilike(f"%{keyword}%"))
        total = int(db.scalar(select(func.count(K8sCluster.id)).where(*conditions)) or 0)
        rows = db.execute(select(K8sCluster).where(*conditions).order_by(K8sCluster.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
        items = []
        for cluster in rows:
            items.append({
                "id": cluster.id,
                "name": cluster.name,
                "object_type": "kubernetes",
                "status": cluster.status,
                "primary_ip": cluster.api_server,
                "metadata": {
                    "cluster_type": cluster.cluster_type,
                    "namespace_count": db.scalar(select(func.count(K8sNamespace.id)).where(K8sNamespace.cluster_id == cluster.id)) or 0,
                    "deployment_count": db.scalar(select(func.count(K8sDeployment.id)).where(K8sDeployment.cluster_id == cluster.id)) or 0,
                    "service_count": db.scalar(select(func.count(K8sServiceResource.id)).where(K8sServiceResource.cluster_id == cluster.id)) or 0,
                    "ingress_count": db.scalar(select(func.count(K8sIngressResource.id)).where(K8sIngressResource.cluster_id == cluster.id)) or 0,
                },
                "metrics": None,
            })
        return Page.create(items=items, total=total, page=page, page_size=page_size)

    @staticmethod
    def application_objects(db: Session, page: int, page_size: int, keyword: str | None = None):
        conditions = []
        if keyword:
            conditions.append(or_(Application.name.ilike(f"%{keyword}%"), Application.code.ilike(f"%{keyword}%")))
        total = int(db.scalar(select(func.count(Application.id)).where(*conditions)) or 0)
        rows = db.execute(select(Application).where(*conditions).order_by(Application.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
        items = []
        for app in rows:
            env_count = db.scalar(select(func.count(Environment.id)).where(Environment.application_id == app.id)) or 0
            items.append({
                "id": app.id,
                "name": app.name,
                "object_type": "application",
                "status": app.status,
                "primary_ip": app.access_url,
                "metadata": {"code": app.code, "owner_id": app.owner_id, "environment_count": env_count, "service_type": app.service_type},
                "metrics": None,
            })
        return Page.create(items=items, total=total, page=page, page_size=page_size)

    @staticmethod
    def compute_sla(db: Session, scope_type: str, scope_id: int | None, start: datetime, end: datetime) -> MonitorSla:
        filters = [MonitorAlert.is_deleted.is_(False), MonitorAlert.starts_at >= start, MonitorAlert.starts_at <= end]
        if scope_type == "resource" and scope_id:
            filters.append(MonitorAlert.resource_id == scope_id)
        elif scope_type == "application" and scope_id:
            filters.append(MonitorAlert.application_id == scope_id)
        elif scope_type == "cluster" and scope_id:
            filters.append(MonitorAlert.cluster_id == scope_id)
        alerts = db.execute(select(MonitorAlert).where(*filters)).scalars().all()
        incident_count = len([a for a in alerts if a.severity in {"critical", "fatal"}])
        durations = [
            int(((a.ends_at or end) - a.starts_at).total_seconds())
            for a in alerts
            if a.starts_at
        ]
        downtime = sum(max(0, d) for d in durations)
        total = max(1, int((end - start).total_seconds()))
        row = MonitorSla(
            scope_type=scope_type,
            scope_id=scope_id,
            period_start=start,
            period_end=end,
            availability=max(0, round((1 - downtime / total) * 100, 4)),
            mttr_seconds=int(sum(durations) / len(durations)) if durations else 0,
            mtbf_seconds=int(total / incident_count) if incident_count else total,
            incident_count=incident_count,
            alert_count=len(alerts),
            report={"downtime_seconds": downtime},
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def _target_type_from_labels(labels: dict[str, Any]) -> str:
        job = str(labels.get("job", "")).lower()
        if "kube" in job or labels.get("pod") or labels.get("namespace"):
            return "kubernetes"
        if "mysql" in job or "postgres" in job or "redis" in job or "mongo" in job:
            return "database"
        if "kafka" in job or "rabbit" in job or "nacos" in job or "etcd" in job:
            return "middleware"
        return "host"

    @staticmethod
    def _match_resource_id(db: Session, labels: dict[str, Any]) -> int | None:
        candidates = [labels.get("instance"), labels.get("ip"), labels.get("private_ip"), labels.get("node")]
        for value in [c for c in candidates if c]:
            host = str(value).split(":")[0]
            row = db.scalar(select(CloudResource).where(or_(CloudResource.private_ip.ilike(f"%{host}%"), CloudResource.public_ip.ilike(f"%{host}%"), CloudResource.instance_name == host)).limit(1))
            if row:
                return row.id
        return None

    @staticmethod
    def _match_cluster_id(db: Session, labels: dict[str, Any]) -> int | None:
        name = labels.get("cluster") or labels.get("cluster_name")
        if not name:
            return None
        row = db.scalar(select(K8sCluster).where(K8sCluster.name == str(name)).limit(1))
        return row.id if row else None

    @staticmethod
    def _match_application_id(db: Session, labels: dict[str, Any]) -> int | None:
        name = labels.get("application") or labels.get("app") or labels.get("service")
        if not name:
            return None
        row = db.scalar(select(Application).where(or_(Application.name == str(name), Application.code == str(name))).limit(1))
        return row.id if row else None

    @staticmethod
    def _parse_dt(value: Any) -> datetime | None:
        if not value or not isinstance(value, str):
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _fingerprint(labels: dict[str, Any], starts_at: Any) -> str:
        raw = repr(sorted(labels.items())) + str(starts_at)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _notification_matches(policy: dict[str, Any], alert: MonitorAlert) -> bool:
        if not policy:
            return True

        def match_list(key: str, value: Any) -> bool:
            expected = policy.get(key)
            if not expected:
                return True
            values = expected if isinstance(expected, list) else [expected]
            return str(value) in {str(item) for item in values}

        if not match_list("severity", alert.severity):
            return False
        if not match_list("status", alert.status):
            return False
        if not match_list("source", alert.source):
            return False
        if not match_list("resource_id", alert.resource_id):
            return False
        if not match_list("application_id", alert.application_id):
            return False
        labels = alert.labels or {}
        label_rules = policy.get("labels") or {}
        if isinstance(label_rules, dict):
            for key, expected in label_rules.items():
                actual = labels.get(key)
                values = expected if isinstance(expected, list) else [expected]
                if str(actual) not in {str(item) for item in values}:
                    return False
        return True

    @staticmethod
    def _notification_payload(alerts: list[MonitorAlert]) -> dict[str, Any]:
        severity_order = {"fatal": 5, "critical": 4, "warning": 3, "info": 2}
        highest = max((alert.severity or "warning" for alert in alerts), key=lambda value: severity_order.get(value, 1))
        first = alerts[0]
        subject = f"[{highest}] {first.name} 等 {len(alerts)} 条告警"
        lines = []
        for alert in alerts[:10]:
            lines.append(
                f"- {alert.name} [{alert.severity}/{alert.status}] "
                f"{alert.summary or alert.description or ''}".strip()
            )
        if len(alerts) > 10:
            lines.append(f"- 另有 {len(alerts) - 10} 条告警未展开")
        return {
            "subject": subject,
            "message": "\n".join(lines),
            "alert_count": len(alerts),
            "severity": highest,
            "alert_ids": [alert.id for alert in alerts],
        }
