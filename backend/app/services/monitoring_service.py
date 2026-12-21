"""Monitoring Center service layer with real datasource integrations."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Iterable

import httpx
from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.crypto import decrypt, encrypt
from app.core.exceptions import AppException
from app.models.application import Application
from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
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
from app.services.notification_sender import external_http_client, resilient_external_request
from app.services.server_resource_filter import server_resource_condition


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware(value: datetime | None) -> datetime | None:
    """Normalise a datetime to UTC-aware so arithmetic never mixes naive/aware."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _page(db: Session, stmt: Select, count_stmt: Select, page: int, page_size: int):
    total = int(db.scalar(count_stmt) or 0)
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return Page.create(items=items, total=total, page=page, page_size=page_size)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _alert_state_snapshot(row: MonitorAlert) -> dict[str, Any]:
    """Lifecycle only: never include externally supplied alert text or labels."""
    return {
        "status": row.status, "acknowledged_by": row.acknowledged_by,
        "acknowledged_at": _iso(_as_aware(row.acknowledged_at)),
        "ends_at": _iso(_as_aware(row.ends_at)), "closed_at": _iso(_as_aware(row.closed_at)),
        "updated_by": row.updated_by,
    }


def _datasource_runtime_snapshot(row: MonitorDatasource) -> dict[str, Any]:
    """Audit-safe state for an external check or sync; never retain provider text."""
    return {
        "id": row.id, "status": row.status,
        "last_sync_recorded": row.last_sync_at is not None,
        "error_recorded": bool(row.last_error),
    }


def _datasource_config_snapshot(row: MonitorDatasource) -> dict[str, Any]:
    return {
        "id": row.id, "name": row.name, "datasource_type": row.datasource_type,
        "auth_type": row.auth_type, "username": row.username,
        "verify_tls": row.verify_tls, "enabled": row.enabled,
        "authentication_configured": bool(row.password_encrypted or row.token_encrypted),
        "endpoint_configured": bool(row.base_url), "is_deleted": row.is_deleted,
    }


def _record_datasource_runtime_change(
    changes: list[dict[str, Any]] | None,
    row: MonitorDatasource,
    before: dict[str, Any] | None,
    **outcome: Any,
) -> None:
    if changes is not None:
        changes.append({
            "entity": "monitor_datasource_runtime", "entity_id": row.id,
            "before": before, "after": _datasource_runtime_snapshot(row) | outcome,
        })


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
    def create_datasource(db: Session, data: dict[str, Any], user_id: int,
                          *, audit_changes: list[dict[str, Any]] | None = None) -> MonitorDatasource:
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
        db.flush()
        after = _datasource_config_snapshot(row)
        db.commit()
        if audit_changes is not None:
            audit_changes.append({"entity": "monitor_datasource", "entity_id": after["id"], "before": None, "after": after})
        db.refresh(row)
        return row

    @staticmethod
    def update_datasource(db: Session, row_id: int, data: dict[str, Any], user_id: int,
                          *, audit_changes: list[dict[str, Any]] | None = None) -> MonitorDatasource:
        row = MonitoringService.get_or_404(db, MonitorDatasource, row_id)
        before = _datasource_config_snapshot(row) if audit_changes is not None else None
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
        after = _datasource_config_snapshot(row)
        db.commit()
        if audit_changes is not None:
            audit_changes.append({"entity": "monitor_datasource", "entity_id": after["id"], "before": before, "after": after})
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
        return external_http_client(
            base_url=ds.base_url.rstrip("/"),
            headers=headers,
            auth=auth,
            # External targets must not disable TLS verification (MITM guard).
            timeout=timeout,
        )

    @staticmethod
    def test_datasource(db: Session, ds_id: int, *, audit_changes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        before = _datasource_runtime_snapshot(ds) if audit_changes is not None else None
        path = "/api/v1/status/runtimeinfo" if ds.datasource_type == "prometheus" else "/api/v2/status"
        try:
            with MonitoringService._http_client(ds) as client:
                response = resilient_external_request(client, "GET", path)
                response.raise_for_status()
                payload = response.json()
            ds.status = "active"
            ds.last_error = None
            ds.last_sync_at = utcnow()
            db.commit()
            _record_datasource_runtime_change(audit_changes, ds, before, connection_tested=True, delivered=True)
            return {"status": "active", "response": payload}
        except AppException as exc:
            ds.status = "error"
            ds.last_error = "external request failed"
            db.commit()
            _record_datasource_runtime_change(audit_changes, ds, before, connection_tested=True, delivered=False)
            raise AppException("监控数据源连接失败", status_code=exc.status_code, code=exc.code) from exc
        except Exception as exc:  # noqa: BLE001
            ds.status = "error"
            ds.last_error = "external request failed"
            db.commit()
            _record_datasource_runtime_change(audit_changes, ds, before, connection_tested=True, delivered=False)
            raise AppException("监控数据源连接失败", status_code=502) from exc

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
                response = resilient_external_request(client, "GET", "/api/v1/query", params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            raise AppException("Prometheus 查询失败", status_code=502) from exc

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
                response = resilient_external_request(client, "GET", "/api/v1/query_range", params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            raise AppException("Prometheus 范围查询失败", status_code=502) from exc

    @staticmethod
    def validate_promql(db: Session, ds_id: int, query: str) -> dict[str, Any]:
        payload = MonitoringService.prometheus_query(db, ds_id, query)
        return {"valid": payload.get("status") == "success", "resultType": payload.get("data", {}).get("resultType")}

    @staticmethod
    def sync_targets(db: Session, ds_id: int, user_id: int, *, audit_changes: list[dict[str, Any]] | None = None) -> dict[str, int]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        before = _datasource_runtime_snapshot(ds) if audit_changes is not None else None
        if ds.datasource_type != "prometheus":
            raise AppException("数据源不是 Prometheus", status_code=400)
        try:
            with MonitoringService._http_client(ds) as client:
                response = resilient_external_request(client, "GET", "/api/v1/targets", params={"state": "any"})
                response.raise_for_status()
                payload = response.json()
        except Exception as exc:  # noqa: BLE001
            ds.status = "error"
            ds.last_error = "external request failed"
            db.commit()
            _record_datasource_runtime_change(audit_changes, ds, before, sync_type="targets", delivered=False)
            raise AppException("同步 Targets 失败", status_code=502) from exc
        active = payload.get("data", {}).get("activeTargets", []) or []
        dropped = payload.get("data", {}).get("droppedTargets", []) or []
        # Dedupe on the unique key so a single ON CONFLICT statement cannot hit
        # the same row twice within one batch.
        by_key: dict[str, dict[str, Any]] = {}
        for item, is_dropped in [(i, False) for i in active] + [(i, True) for i in dropped]:
            labels = item.get("labels") or item.get("discoveredLabels") or {}
            scrape_url = item.get("scrapeUrl") or labels.get("__address__") or ""
            external_id = f"{ds.id}:{scrape_url}:{labels.get('job', '')}:{labels.get('instance', '')}"
            by_key[external_id] = {
                "datasource_id": ds.id,
                "external_id": external_id,
                "target_type": MonitoringService._target_type_from_labels(labels),
                "name": labels.get("instance") or labels.get("pod") or labels.get("job") or scrape_url or external_id,
                "address": scrape_url or labels.get("__address__"),
                "status": item.get("health") or ("dropped" if is_dropped else "unknown"),
                "health": item.get("health"),
                "labels": labels,
                "last_error": item.get("lastError") or None,
                "last_scrape_at": MonitoringService._parse_dt(item.get("lastScrape")),
                "resource_id": MonitoringService._match_resource_id(db, labels),
                "cluster_id": MonitoringService._match_cluster_id(db, labels),
                "created_by": user_id,
                "updated_by": user_id,
                "is_deleted": False,
            }
        values = list(by_key.values())
        if values:
            stmt = insert(MonitorTarget).values(values)
            update_cols = (
                "target_type", "name", "address", "status", "health", "labels",
                "last_error", "last_scrape_at", "resource_id", "cluster_id", "updated_by", "is_deleted",
            )
            set_ = {col: getattr(stmt.excluded, col) for col in update_cols}
            set_["updated_at"] = func.now()
            db.execute(stmt.on_conflict_do_update(constraint="uq_monitor_target_external", set_=set_))
        ds.last_sync_at = utcnow()
        ds.status = "active"
        ds.last_error = None
        db.commit()
        _record_datasource_runtime_change(audit_changes, ds, before, sync_type="targets", delivered=True, synced=len(values))
        return {"synced": len(values)}

    @staticmethod
    def sync_metrics(db: Session, ds_id: int, user_id: int, *, audit_changes: list[dict[str, Any]] | None = None) -> dict[str, int]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        before = _datasource_runtime_snapshot(ds) if audit_changes is not None else None
        if ds.datasource_type != "prometheus":
            raise AppException("数据源不是 Prometheus", status_code=400)
        try:
            with MonitoringService._http_client(ds) as client:
                response = resilient_external_request(client, "GET", "/api/v1/metadata")
                response.raise_for_status()
                payload = response.json()
        except Exception as exc:  # noqa: BLE001
            ds.status = "error"
            ds.last_error = "external request failed"
            db.commit()
            _record_datasource_runtime_change(audit_changes, ds, before, sync_type="metrics", delivered=False)
            raise AppException("同步指标元数据失败", status_code=502) from exc
        by_name: dict[str, dict[str, Any]] = {}
        for metric_name, entries in (payload.get("data") or {}).items():
            entry = entries[0] if entries else {}
            by_name[metric_name] = {
                "datasource_id": ds.id,
                "metric_name": metric_name,
                "metric_type": entry.get("type"),
                "help_text": entry.get("help"),
                "unit": entry.get("unit"),
                "created_by": user_id,
                "updated_by": user_id,
                "is_deleted": False,
            }
        values = list(by_name.values())
        if values:
            stmt = insert(MonitorMetric).values(values)
            set_ = {col: getattr(stmt.excluded, col) for col in ("metric_type", "help_text", "unit", "updated_by", "is_deleted")}
            set_["updated_at"] = func.now()
            db.execute(stmt.on_conflict_do_update(constraint="uq_monitor_metric_datasource_name", set_=set_))
        ds.last_sync_at = utcnow()
        db.commit()
        _record_datasource_runtime_change(audit_changes, ds, before, sync_type="metrics", delivered=True, synced=len(values))
        return {"synced": len(values)}

    @staticmethod
    def sync_alerts(db: Session, ds_id: int, user_id: int, *, audit_changes: list[dict[str, Any]] | None = None) -> dict[str, int]:
        ds = MonitoringService.get_or_404(db, MonitorDatasource, ds_id)
        before = _datasource_runtime_snapshot(ds) if audit_changes is not None else None
        if ds.datasource_type == "alertmanager":
            path = "/api/v2/alerts"
            data_key = None
        elif ds.datasource_type == "prometheus":
            path = "/api/v1/alerts"
            data_key = "alerts"
        else:
            raise AppException("不支持的数据源类型", status_code=400)
        try:
            with MonitoringService._http_client(ds) as client:
                response = resilient_external_request(client, "GET", path)
                response.raise_for_status()
                payload = response.json()
        except Exception as exc:  # noqa: BLE001
            ds.status = "error"
            ds.last_error = "external request failed"
            db.commit()
            _record_datasource_runtime_change(audit_changes, ds, before, sync_type="alerts", delivered=False)
            raise AppException("同步告警失败", status_code=502) from exc
        alerts = payload if data_key is None and isinstance(payload, list) else payload.get("data", {}).get(data_key, [])
        is_prometheus = ds.datasource_type == "prometheus"
        by_fp: dict[str, dict[str, Any]] = {}
        for item in alerts or []:
            labels = item.get("labels") or {}
            annotations = item.get("annotations") or {}
            fingerprint = MonitoringService._fingerprint(
                labels, item.get("startsAt") or item.get("activeAt"), ds.id, item.get("fingerprint")
            )
            incoming_status = item.get("status", {}).get("state") if isinstance(item.get("status"), dict) else item.get("state", "firing")
            by_fp[fingerprint] = {
                "fingerprint": fingerprint,
                "datasource_id": ds.id if is_prometheus else None,
                "alertmanager_id": ds.id if not is_prometheus else None,
                "name": labels.get("alertname") or item.get("name") or "unknown",
                "severity": labels.get("severity") or "warning",
                "status": incoming_status,
                "source": ds.name,
                "summary": annotations.get("summary"),
                "description": annotations.get("description"),
                "labels": labels,
                "annotations": annotations,
                "starts_at": MonitoringService._parse_dt(item.get("startsAt") or item.get("activeAt")),
                "ends_at": MonitoringService._parse_dt(item.get("endsAt")),
                "resource_id": MonitoringService._match_resource_id(db, labels),
                "application_id": MonitoringService._match_application_id(db, labels),
                "cluster_id": MonitoringService._match_cluster_id(db, labels),
                "created_by": user_id,
                "updated_by": user_id,
                "is_deleted": False,
            }
        values = list(by_fp.values())
        if values:
            stmt = insert(MonitorAlert).values(values)
            update_cols = (
                "name", "severity", "source", "summary", "description", "labels", "annotations",
                "starts_at", "ends_at", "resource_id", "application_id", "cluster_id", "updated_by", "is_deleted",
            )
            set_ = {col: getattr(stmt.excluded, col) for col in update_cols}
            # Preserve operator-owned terminal states (ack/close) against source sync.
            set_["status"] = case(
                (MonitorAlert.status.in_(["acknowledged", "closed"]), MonitorAlert.status),
                else_=stmt.excluded.status,
            )
            # Only touch the id column that this datasource type owns.
            if is_prometheus:
                set_["datasource_id"] = stmt.excluded.datasource_id
            else:
                set_["alertmanager_id"] = stmt.excluded.alertmanager_id
            set_["updated_at"] = func.now()
            db.execute(stmt.on_conflict_do_update(constraint="uq_monitor_alert_fingerprint", set_=set_))
        ds.last_sync_at = utcnow()
        db.commit()
        _record_datasource_runtime_change(audit_changes, ds, before, sync_type="alerts", delivered=True, synced=len(values))
        return {"synced": len(values)}

    @staticmethod
    def alert_action(db: Session, alert_ids: list[int], action: str, user_id: int,
                     *, audit_changes: list[dict[str, Any]] | None = None) -> dict[str, int]:
        if action not in {"ack", "recover", "close"}:
            raise AppException("不支持的告警操作", status_code=400)
        rows = db.execute(select(MonitorAlert).where(MonitorAlert.id.in_(alert_ids), MonitorAlert.is_deleted.is_(False))).scalars().all()
        now = utcnow()
        pending_changes = []
        for row in rows:
            before = _alert_state_snapshot(row) if audit_changes is not None else None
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
            if audit_changes is not None:
                pending_changes.append({
                    "entity": "monitor_alert", "entity_id": row.id,
                    "before": before, "after": _alert_state_snapshot(row),
                })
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
        if audit_changes is not None:
            audit_changes.extend(pending_changes)
        return {"updated": len(rows)}

    @staticmethod
    def alert_action_with_dispatch(db: Session, alert_ids: list[int], action: str, user_id: int, sender,
                                   *, audit_changes: list[dict[str, Any]] | None = None) -> dict[str, int]:
        result = MonitoringService.alert_action(db, alert_ids, action, user_id, audit_changes=audit_changes)
        dispatch_results = MonitoringService.dispatch_alert_notifications(
            db, alert_ids, user_id, sender, audit_changes=audit_changes,
        )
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
    def dispatch_alert_notifications(db: Session, alert_ids: list[int], user_id: int, sender,
                                     *, audit_changes: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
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
                if audit_changes is not None:
                    audit_changes.append({
                        "entity": "monitor_notification_delivery", "entity_id": channel.id, "before": None,
                        "after": {"attempted": False, "delivered": False, "alert_count": 0,
                                  "outcome": "policy_not_matched"},
                    })
                continue
            payload = MonitoringService._notification_payload(matched_alerts)
            delivery = {"attempted": True, "delivered": False, "alert_count": len(matched_alerts),
                        "outcome": "send_failed"}
            try:
                sender(channel, payload)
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
            else:
                delivery.update(delivered=True, outcome="sender_returned")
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
            finally:
                if audit_changes is not None:
                    audit_changes.append({
                        "entity": "monitor_notification_delivery", "entity_id": channel.id,
                        "before": None, "after": delivery,
                    })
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
            "resource_count": int(db.scalar(select(func.count(CloudResource.id)).where(resource_display_condition())) or 0),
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
        cluster_ids = [cluster.id for cluster in rows]

        def counts_by_cluster(model) -> dict[int, int]:
            if not cluster_ids:
                return {}
            return {
                int(cluster_id): int(count)
                for cluster_id, count in db.execute(
                    select(model.cluster_id, func.count(model.id))
                    .where(model.cluster_id.in_(cluster_ids))
                    .group_by(model.cluster_id)
                ).all()
            }

        namespace_counts = counts_by_cluster(K8sNamespace)
        deployment_counts = counts_by_cluster(K8sDeployment)
        service_counts = counts_by_cluster(K8sServiceResource)
        ingress_counts = counts_by_cluster(K8sIngressResource)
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
                    "namespace_count": namespace_counts.get(cluster.id, 0),
                    "deployment_count": deployment_counts.get(cluster.id, 0),
                    "service_count": service_counts.get(cluster.id, 0),
                    "ingress_count": ingress_counts.get(cluster.id, 0),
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
        application_ids = [app.id for app in rows]
        environment_counts = (
            {
                int(application_id): int(count)
                for application_id, count in db.execute(
                    select(Environment.application_id, func.count(Environment.id))
                    .where(Environment.application_id.in_(application_ids))
                    .group_by(Environment.application_id)
                ).all()
            }
            if application_ids
            else {}
        )
        items = []
        for app in rows:
            items.append({
                "id": app.id,
                "name": app.name,
                "object_type": "application",
                "status": app.status,
                "primary_ip": app.access_url,
                "metadata": {"code": app.code, "owner_id": app.owner_id, "environment_count": environment_counts.get(app.id, 0), "service_type": app.service_type},
                "metrics": None,
            })
        return Page.create(items=items, total=total, page=page, page_size=page_size)

    @staticmethod
    def compute_sla(db: Session, scope_type: str, scope_id: int | None, start: datetime, end: datetime) -> MonitorSla:
        start = _as_aware(start)
        end = _as_aware(end)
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
            int(((_as_aware(a.ends_at) or end) - _as_aware(a.starts_at)).total_seconds())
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
            host = str(value).split(":")[0].strip()
            if not host:
                continue
            # Exact IP match: wrap the (possibly comma-joined) column so the host
            # only matches a whole address, i.e. 10.0.0.1 never matches 10.0.0.10.
            safe = host.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            token = f"%,{safe},%"
            row = db.scalar(
                select(CloudResource).where(
                    or_(
                        func.concat(",", CloudResource.private_ip, ",").like(token, escape="\\"),
                        func.concat(",", CloudResource.public_ip, ",").like(token, escape="\\"),
                        CloudResource.instance_name == host,
                    )
                ).limit(1)
            )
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
    def _fingerprint(labels: dict[str, Any], starts_at: Any, datasource_id: Any = None, external: str | None = None) -> str:
        # Namespace every fingerprint by datasource so identical labels+startsAt
        # from different sources never collide under the global unique index.
        base = external if external else repr(sorted(labels.items())) + str(starts_at)
        raw = f"{datasource_id}|{base}"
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
