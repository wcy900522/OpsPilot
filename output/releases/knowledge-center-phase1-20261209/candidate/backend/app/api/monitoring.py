"""Monitoring Center API.

All endpoints are backed by persisted CMDB/application/Kubernetes data or real
Prometheus/AlertManager/notification integrations. Empty pages mean there is no
configured datasource or no discovered data yet.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.audit_change import record_audit_change
from app.core.crypto import decrypt, encrypt
from app.core.exceptions import AppException
from app.database.session import get_db
from app.models.monitoring import (
    MonitorAlert,
    MonitorAlertRule,
    MonitorDashboard,
    MonitorDashboardWidget,
    MonitorDatasource,
    MonitorMetric,
    MonitorNotification,
    MonitorSla,
    MonitorTarget,
)
from app.models.user import User
from app.schemas.common import ApiResponse, Page, ok
from app.schemas.monitoring import (
    AlertActionRequest,
    AlertConvergenceOut,
    AlertOut,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
    DashboardCreate,
    DashboardOut,
    DashboardUpdate,
    DatasourceCreate,
    DatasourceOut,
    DatasourceUpdate,
    MetricOut,
    MonitorObjectOut,
    NotificationCreate,
    NotificationDispatchOut,
    NotificationOut,
    NotificationTestRequest,
    NotificationUpdate,
    OverviewOut,
    PromQueryRequest,
    PromRangeQueryRequest,
    SlaComputeRequest,
    SlaOut,
    TargetOut,
    WidgetCreate,
    WidgetOut,
    WidgetUpdate,
)
from app.services.monitoring_service import MonitoringService, utcnow
from app.services.notification_sender import send_notification


router = APIRouter(prefix="/monitoring", tags=["监控中心 Monitoring"])

SECRET_KEYS = ("password", "token", "secret", "key", "webhook", "url", "dsn")


def _audit_datasource_snapshot(row: MonitorDatasource) -> dict:
    # URLs, labels and error text can contain credentials; omit their values.
    return {
        "id": row.id, "name": row.name, "datasource_type": row.datasource_type,
        "auth_type": row.auth_type, "username": row.username,
        "verify_tls": row.verify_tls, "enabled": row.enabled,
        "authentication_configured": bool(row.password_encrypted or row.token_encrypted),
        "endpoint_configured": bool(row.base_url), "is_deleted": row.is_deleted,
    }


def _audit_notification_snapshot(row: MonitorNotification) -> dict:
    # Free-form config/policy may embed secrets under arbitrary key names.
    return {
        "id": row.id, "name": row.name, "channel_type": row.channel_type,
        "enabled": row.enabled, "config_configured": bool(row.config),
        "policy_configured": bool(row.policy), "is_deleted": row.is_deleted,
    }


def _audit_alert_rule_snapshot(row: MonitorAlertRule) -> dict:
    # Expressions, labels and annotations may include sensitive literal values.
    return {
        "id": row.id, "name": row.name, "datasource_id": row.datasource_id,
        "rule_type": row.rule_type, "severity": row.severity, "duration": row.duration,
        "enabled": row.enabled, "expression_configured": bool(row.promql),
        "is_deleted": row.is_deleted,
    }


def _audit_dashboard_snapshot(row: MonitorDashboard) -> dict:
    return {
        "id": row.id, "name": row.name, "scope": row.scope, "is_public": row.is_public,
        "refresh_interval": row.refresh_interval, "created_by": row.created_by,
        "layout_configured": bool(row.layout), "is_deleted": row.is_deleted,
    }


def _audit_widget_snapshot(row: MonitorDashboardWidget) -> dict:
    return {
        "id": row.id, "dashboard_id": row.dashboard_id, "title": row.title,
        "widget_type": row.widget_type, "datasource_id": row.datasource_id,
        "sort_order": row.sort_order, "is_deleted": row.is_deleted,
        "expression_configured": bool(row.promql), "options_configured": bool(row.options),
        "layout_configured": bool(row.layout),
    }


def _alert_action_with_audit(db: Session, payload: AlertActionRequest, action: str,
                             user: User, request: Request | None):
    changes = []
    try:
        return MonitoringService.alert_action_with_dispatch(
            db, payload.alert_ids, action, user.id, _send_notification, audit_changes=changes,
        )
    finally:
        # State is committed before dispatch. Preserve that fact even if dispatch fails.
        for change in changes:
            record_audit_change(request, **change)


def _datasource_action_with_audit(db: Session, datasource_id: int, action, request: Request | None):
    changes = []
    try:
        return action(audit_changes=changes)
    finally:
        for change in changes:
            record_audit_change(request, **change)


def _is_secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in SECRET_KEYS)


def _encrypt_config(value: Any) -> Any:
    if isinstance(value, dict):
        encrypted = {}
        for key, item in value.items():
            if isinstance(item, str) and item and _is_secret_key(key):
                encrypted[key] = {"__encrypted__": encrypt(item)}
            else:
                encrypted[key] = _encrypt_config(item)
        return encrypted
    if isinstance(value, list):
        return [_encrypt_config(item) for item in value]
    return value


def _decrypt_config(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value.keys()) == {"__encrypted__"}:
            return decrypt(value.get("__encrypted__")) or ""
        return {key: _decrypt_config(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_decrypt_config(item) for item in value]
    return value


def _mask_config(value: Any) -> Any:
    if isinstance(value, dict):
        if "__encrypted__" in value:
            return "******"
        return {key: ("******" if _is_secret_key(key) and isinstance(item, str) else _mask_config(item)) for key, item in value.items()}
    if isinstance(value, list):
        return [_mask_config(item) for item in value]
    return value


def _notification_out(row: MonitorNotification) -> NotificationOut:
    return NotificationOut.model_validate(row).model_copy(update={"config": _mask_config(row.config or {})})


def _page_from_rows(rows: list[Any], total: int, page: int, page_size: int) -> Page[Any]:
    return Page.create(items=rows, total=total, page=page, page_size=page_size)


def _list_query(
    db: Session,
    model,
    *,
    page: int,
    page_size: int,
    keyword: str | None = None,
    keyword_columns: tuple[str, ...] = ("name",),
    filters: list[Any] | None = None,
    sort: str = "created_at",
    order: str = "desc",
) -> Page[Any]:
    return MonitoringService.list_rows(
        db,
        model,
        page=page,
        page_size=page_size,
        keyword=keyword,
        keyword_columns=keyword_columns,
        filters=filters,
        sort=sort,
        order=order,
    )


@router.get("/overview", response_model=ApiResponse[OverviewOut], summary="监控总览")
def overview(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    return ok(MonitoringService.overview(db))


@router.get("/objects/hosts", response_model=ApiResponse[Page[MonitorObjectOut]], summary="主机监控对象")
def host_objects(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    return ok(MonitoringService.host_objects(db, page, page_size, keyword))


@router.get("/objects/kubernetes", response_model=ApiResponse[Page[MonitorObjectOut]], summary="Kubernetes监控对象")
def k8s_objects(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    return ok(MonitoringService.k8s_objects(db, page, page_size, keyword))


@router.get("/objects/applications", response_model=ApiResponse[Page[MonitorObjectOut]], summary="应用监控对象")
def application_objects(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    return ok(MonitoringService.application_objects(db, page, page_size, keyword))


@router.get("/datasources", response_model=ApiResponse[Page[DatasourceOut]], summary="数据源列表")
def list_datasources(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    datasource_type: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    filters = [MonitorDatasource.datasource_type == datasource_type] if datasource_type else None
    return ok(_list_query(db, MonitorDatasource, page=page, page_size=page_size, keyword=keyword, filters=filters))


@router.post("/datasources", response_model=ApiResponse[DatasourceOut], summary="新增数据源")
def create_datasource(
    payload: DatasourceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("prometheus", "manage")),
    request: Request = None,
):
    changes = []
    try:
        return ok(MonitoringService.create_datasource(db, payload.model_dump(), user.id, audit_changes=changes))
    finally:
        for change in changes:
            record_audit_change(request, **change)


@router.get("/datasources/{datasource_id}", response_model=ApiResponse[DatasourceOut], summary="数据源详情")
def get_datasource(
    datasource_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    return ok(MonitoringService.get_or_404(db, MonitorDatasource, datasource_id))


@router.put("/datasources/{datasource_id}", response_model=ApiResponse[DatasourceOut], summary="编辑数据源")
def update_datasource(
    datasource_id: int,
    payload: DatasourceUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("prometheus", "manage")),
    request: Request = None,
):
    changes = []
    try:
        return ok(MonitoringService.update_datasource(
            db, datasource_id, payload.model_dump(exclude_unset=True), user.id, audit_changes=changes,
        ))
    finally:
        for change in changes:
            record_audit_change(request, **change)


@router.delete("/datasources/{datasource_id}", response_model=ApiResponse[dict], summary="删除数据源")
def delete_datasource(
    datasource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("prometheus", "manage")),
    request: Request = None,
):
    before = _audit_datasource_snapshot(MonitoringService.get_or_404(db, MonitorDatasource, datasource_id))
    MonitoringService.soft_delete(db, MonitorDatasource, datasource_id, user.id)
    record_audit_change(request, entity="monitor_datasource", entity_id=datasource_id,
                        before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.post("/datasources/{datasource_id}/test", response_model=ApiResponse[dict], summary="测试数据源连接")
def test_datasource(
    datasource_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("prometheus", "manage")),
    request: Request = None,
):
    return ok(_datasource_action_with_audit(
        db, datasource_id, lambda **kwargs: MonitoringService.test_datasource(db, datasource_id, **kwargs), request,
    ))


@router.post("/datasources/{datasource_id}/sync-targets", response_model=ApiResponse[dict], summary="同步Targets")
def sync_targets(
    datasource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("prometheus", "manage")),
    request: Request = None,
):
    return ok(_datasource_action_with_audit(
        db, datasource_id, lambda **kwargs: MonitoringService.sync_targets(db, datasource_id, user.id, **kwargs), request,
    ))


@router.post("/datasources/{datasource_id}/sync-metrics", response_model=ApiResponse[dict], summary="同步指标元数据")
def sync_metrics(
    datasource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("prometheus", "manage")),
    request: Request = None,
):
    return ok(_datasource_action_with_audit(
        db, datasource_id, lambda **kwargs: MonitoringService.sync_metrics(db, datasource_id, user.id, **kwargs), request,
    ))


@router.post("/datasources/{datasource_id}/sync-alerts", response_model=ApiResponse[dict], summary="同步告警")
def sync_alerts(
    datasource_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    return ok(_datasource_action_with_audit(
        db, datasource_id, lambda **kwargs: MonitoringService.sync_alerts(db, datasource_id, user.id, **kwargs), request,
    ))


@router.get("/targets", response_model=ApiResponse[Page[TargetOut]], summary="监控目标列表")
def list_targets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    target_type: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    filters = []
    if target_type:
        filters.append(MonitorTarget.target_type == target_type)
    if status:
        filters.append(MonitorTarget.status == status)
    return ok(_list_query(db, MonitorTarget, page=page, page_size=page_size, keyword=keyword, keyword_columns=("name", "address"), filters=filters))


@router.get("/metrics", response_model=ApiResponse[Page[MetricOut]], summary="指标元数据")
def list_metrics(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    datasource_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    filters = [MonitorMetric.datasource_id == datasource_id] if datasource_id else None
    return ok(_list_query(db, MonitorMetric, page=page, page_size=page_size, keyword=keyword, keyword_columns=("metric_name", "help_text"), filters=filters))


@router.post("/prometheus/query", response_model=ApiResponse[dict], summary="PromQL即时查询")
def prometheus_query(
    payload: PromQueryRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    return ok(MonitoringService.prometheus_query(db, payload.datasource_id, payload.query, payload.time))


@router.post("/prometheus/query-range", response_model=ApiResponse[dict], summary="PromQL范围查询")
def prometheus_range_query(
    payload: PromRangeQueryRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "view")),
):
    return ok(MonitoringService.prometheus_range_query(db, payload.datasource_id, payload.query, payload.start, payload.end, payload.step))


@router.post("/prometheus/validate", response_model=ApiResponse[dict], summary="PromQL语法校验")
def validate_promql(
    payload: PromQueryRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("monitor", "edit")),
):
    return ok(MonitoringService.validate_promql(db, payload.datasource_id, payload.query))


@router.get("/dashboards", response_model=ApiResponse[Page[DashboardOut]], summary="Dashboard列表")
def list_dashboards(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    return ok(_list_query(db, MonitorDashboard, page=page, page_size=page_size, keyword=keyword))


@router.post("/dashboards", response_model=ApiResponse[DashboardOut], summary="新增Dashboard")
def create_dashboard(
    payload: DashboardCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "manage")),
    request: Request = None,
):
    row = MonitorDashboard(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(row)
    db.flush()
    after = _audit_dashboard_snapshot(row)
    db.commit()
    record_audit_change(request, entity="monitor_dashboard", entity_id=after["id"],
                        before=None, after=after)
    db.refresh(row)
    return ok(row)


@router.get("/dashboards/{dashboard_id}", response_model=ApiResponse[DashboardOut], summary="Dashboard详情")
def get_dashboard(
    dashboard_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    return ok(MonitoringService.get_or_404(db, MonitorDashboard, dashboard_id))


@router.put("/dashboards/{dashboard_id}", response_model=ApiResponse[DashboardOut], summary="编辑Dashboard")
def update_dashboard(
    dashboard_id: int,
    payload: DashboardUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "manage")),
    request: Request = None,
):
    row = MonitoringService.get_or_404(db, MonitorDashboard, dashboard_id)
    before = _audit_dashboard_snapshot(row)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    row.updated_by = user.id
    after = _audit_dashboard_snapshot(row)
    db.commit()
    record_audit_change(request, entity="monitor_dashboard", entity_id=after["id"],
                        before=before, after=after)
    db.refresh(row)
    return ok(row)


@router.delete("/dashboards/{dashboard_id}", response_model=ApiResponse[dict], summary="删除Dashboard")
def delete_dashboard(
    dashboard_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "manage")),
    request: Request = None,
):
    before = _audit_dashboard_snapshot(MonitoringService.get_or_404(db, MonitorDashboard, dashboard_id))
    MonitoringService.soft_delete(db, MonitorDashboard, dashboard_id, user.id)
    record_audit_change(request, entity="monitor_dashboard", entity_id=dashboard_id,
                        before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.get("/dashboards/{dashboard_id}/widgets", response_model=ApiResponse[Page[WidgetOut]], summary="Dashboard组件列表")
def list_widgets(
    dashboard_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("dashboard", "view")),
):
    MonitoringService.get_or_404(db, MonitorDashboard, dashboard_id)
    filters = [MonitorDashboardWidget.dashboard_id == dashboard_id]
    return ok(_list_query(db, MonitorDashboardWidget, page=page, page_size=page_size, filters=filters, sort="sort_order", order="asc"))


@router.post("/dashboards/{dashboard_id}/widgets", response_model=ApiResponse[WidgetOut], summary="新增Dashboard组件")
def create_widget(
    dashboard_id: int,
    payload: WidgetCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "manage")),
    request: Request = None,
):
    MonitoringService.get_or_404(db, MonitorDashboard, dashboard_id)
    row = MonitorDashboardWidget(**payload.model_dump(), dashboard_id=dashboard_id, created_by=user.id, updated_by=user.id)
    db.add(row)
    db.flush()
    after = _audit_widget_snapshot(row)
    db.commit()
    record_audit_change(request, entity="monitor_dashboard_widget", entity_id=after["id"],
                        before=None, after=after)
    db.refresh(row)
    return ok(row)


@router.put("/widgets/{widget_id}", response_model=ApiResponse[WidgetOut], summary="编辑Dashboard组件")
def update_widget(
    widget_id: int,
    payload: WidgetUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "manage")),
    request: Request = None,
):
    row = MonitoringService.get_or_404(db, MonitorDashboardWidget, widget_id)
    before = _audit_widget_snapshot(row)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    row.updated_by = user.id
    after = _audit_widget_snapshot(row)
    db.commit()
    record_audit_change(request, entity="monitor_dashboard_widget", entity_id=after["id"],
                        before=before, after=after)
    db.refresh(row)
    return ok(row)


@router.delete("/widgets/{widget_id}", response_model=ApiResponse[dict], summary="删除Dashboard组件")
def delete_widget(
    widget_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("dashboard", "manage")),
    request: Request = None,
):
    before = _audit_widget_snapshot(MonitoringService.get_or_404(db, MonitorDashboardWidget, widget_id))
    MonitoringService.soft_delete(db, MonitorDashboardWidget, widget_id, user.id)
    record_audit_change(request, entity="monitor_dashboard_widget", entity_id=widget_id,
                        before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.get("/alerts", response_model=ApiResponse[Page[AlertOut]], summary="告警列表")
def list_alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("alert", "view")),
):
    filters = []
    if status == "firing,active":
        filters.append(MonitorAlert.status.in_(("firing", "active")))
    elif status:
        filters.append(MonitorAlert.status == status)
    if severity == "critical,fatal":
        filters.append(MonitorAlert.severity.in_(("critical", "fatal")))
    elif severity:
        filters.append(MonitorAlert.severity == severity)
    return ok(_list_query(db, MonitorAlert, page=page, page_size=page_size, keyword=keyword, keyword_columns=("name", "summary", "description"), filters=filters, sort="starts_at"))


@router.get("/alerts/converged", response_model=ApiResponse[Page[AlertConvergenceOut]], summary="收敛告警列表")
def list_converged_alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("alert", "view")),
):
    return ok(MonitoringService.converged_alerts(db, page=page, page_size=page_size, keyword=keyword, status=status, severity=severity))


@router.post("/alerts/ack", response_model=ApiResponse[dict], summary="确认告警")
def acknowledge_alerts(
    payload: AlertActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    return ok(_alert_action_with_audit(db, payload, "ack", user, request))


@router.post("/alerts/recover", response_model=ApiResponse[dict], summary="恢复告警")
def recover_alerts(
    payload: AlertActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    return ok(_alert_action_with_audit(db, payload, "recover", user, request))


@router.post("/alerts/close", response_model=ApiResponse[dict], summary="关闭告警")
def close_alerts(
    payload: AlertActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    return ok(_alert_action_with_audit(db, payload, "close", user, request))


@router.post("/alerts/dispatch", response_model=ApiResponse[list[NotificationDispatchOut]], summary="告警通知联动")
def dispatch_alert_notifications(
    payload: AlertActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    changes = []
    try:
        return ok(MonitoringService.dispatch_alert_notifications(
            db, payload.alert_ids, user.id, _send_notification, audit_changes=changes,
        ))
    finally:
        # External sends cannot be rolled back by a subsequent database error.
        for change in changes:
            record_audit_change(request, **change)


@router.get("/alert-rules", response_model=ApiResponse[Page[AlertRuleOut]], summary="告警规则列表")
def list_alert_rules(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("alert", "view")),
):
    return ok(_list_query(db, MonitorAlertRule, page=page, page_size=page_size, keyword=keyword, keyword_columns=("name", "promql")))


@router.post("/alert-rules", response_model=ApiResponse[AlertRuleOut], summary="新增告警规则")
def create_alert_rule(
    payload: AlertRuleCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    row = MonitorAlertRule(**payload.model_dump(), created_by=user.id, updated_by=user.id)
    db.add(row)
    db.flush()
    after = _audit_alert_rule_snapshot(row)
    db.commit()
    record_audit_change(request, entity="monitor_alert_rule", entity_id=after["id"], before=None, after=after)
    db.refresh(row)
    return ok(row)


@router.put("/alert-rules/{rule_id}", response_model=ApiResponse[AlertRuleOut], summary="编辑告警规则")
def update_alert_rule(
    rule_id: int,
    payload: AlertRuleUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    row = MonitoringService.get_or_404(db, MonitorAlertRule, rule_id)
    before = _audit_alert_rule_snapshot(row)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    row.updated_by = user.id
    after = _audit_alert_rule_snapshot(row)
    db.commit()
    record_audit_change(request, entity="monitor_alert_rule", entity_id=after["id"], before=before, after=after)
    db.refresh(row)
    return ok(row)


@router.post("/alert-rules/{rule_id}/test", response_model=ApiResponse[dict], summary="测试告警规则PromQL")
def test_alert_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    row = MonitoringService.get_or_404(db, MonitorAlertRule, rule_id)
    if not row.datasource_id:
        raise AppException("告警规则未绑定 Prometheus 数据源", status_code=400)
    result = MonitoringService.validate_promql(db, row.datasource_id, row.promql)
    row.last_eval_at = utcnow()
    row.last_eval_result = result
    db.commit()
    record_audit_change(request, entity="monitor_alert_rule_evaluation", entity_id=row.id,
                        before=None, after={"evaluated": True, "result_recorded": bool(result)})
    return ok(result)


@router.delete("/alert-rules/{rule_id}", response_model=ApiResponse[dict], summary="删除告警规则")
def delete_alert_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("alert", "manage")),
    request: Request = None,
):
    before = _audit_alert_rule_snapshot(MonitoringService.get_or_404(db, MonitorAlertRule, rule_id))
    MonitoringService.soft_delete(db, MonitorAlertRule, rule_id, user.id)
    record_audit_change(request, entity="monitor_alert_rule", entity_id=rule_id,
                        before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.get("/notifications", response_model=ApiResponse[Page[NotificationOut]], summary="通知渠道列表")
def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("notification", "manage")),
):
    page_data = _list_query(db, MonitorNotification, page=page, page_size=page_size, keyword=keyword)
    return ok(_page_from_rows([_notification_out(row) for row in page_data.items], page_data.total, page, page_size))


@router.post("/notifications", response_model=ApiResponse[NotificationOut], summary="新增通知渠道")
def create_notification(
    payload: NotificationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("notification", "manage")),
    request: Request = None,
):
    data = payload.model_dump()
    data["config"] = _encrypt_config(data["config"])
    row = MonitorNotification(**data, created_by=user.id, updated_by=user.id)
    db.add(row)
    db.flush()
    after = _audit_notification_snapshot(row)
    db.commit()
    record_audit_change(request, entity="monitor_notification", entity_id=after["id"], before=None, after=after)
    db.refresh(row)
    return ok(_notification_out(row))


@router.put("/notifications/{notification_id}", response_model=ApiResponse[NotificationOut], summary="编辑通知渠道")
def update_notification(
    notification_id: int,
    payload: NotificationUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("notification", "manage")),
    request: Request = None,
):
    row = MonitoringService.get_or_404(db, MonitorNotification, notification_id)
    before = _audit_notification_snapshot(row)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, _encrypt_config(value) if key == "config" and value is not None else value)
    row.updated_by = user.id
    after = _audit_notification_snapshot(row)
    db.commit()
    record_audit_change(request, entity="monitor_notification", entity_id=after["id"], before=before, after=after)
    db.refresh(row)
    return ok(_notification_out(row))


@router.post("/notifications/{notification_id}/test", response_model=ApiResponse[dict], summary="测试通知渠道")
def test_notification(
    notification_id: int,
    payload: NotificationTestRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("notification", "manage")),
    request: Request = None,
):
    row = MonitoringService.get_or_404(db, MonitorNotification, notification_id)
    config = _decrypt_config(row.config or {})
    try:
        _send_notification(row.channel_type, config, payload)
        row.last_test_at = utcnow()
        row.last_error = None
        db.commit()
        record_audit_change(request, entity="monitor_notification_delivery", entity_id=row.id,
                            before=None, after={"attempted": True, "delivered": True, "test_recorded": True})
        return ok({"status": "sent"})
    except Exception as exc:  # noqa: BLE001
        row.last_test_at = utcnow()
        row.last_error = "notification delivery failed"
        db.commit()
        record_audit_change(request, entity="monitor_notification_delivery", entity_id=row.id,
                            before=None, after={"attempted": True, "delivered": False, "test_recorded": True})
        raise AppException("通知渠道测试失败", status_code=502) from exc


@router.delete("/notifications/{notification_id}", response_model=ApiResponse[dict], summary="删除通知渠道")
def delete_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("notification", "manage")),
    request: Request = None,
):
    before = _audit_notification_snapshot(MonitoringService.get_or_404(db, MonitorNotification, notification_id))
    MonitoringService.soft_delete(db, MonitorNotification, notification_id, user.id)
    record_audit_change(request, entity="monitor_notification", entity_id=notification_id,
                        before=before, after={"deleted": True})
    return ok({"deleted": True})


@router.get("/sla", response_model=ApiResponse[Page[SlaOut]], summary="SLA统计列表")
def list_sla(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    scope_type: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("sla", "view")),
):
    filters = [MonitorSla.scope_type == scope_type] if scope_type else None
    return ok(_list_query(db, MonitorSla, page=page, page_size=page_size, filters=filters, sort="period_end"))


@router.post("/sla/compute", response_model=ApiResponse[SlaOut], summary="计算SLA")
def compute_sla(
    payload: SlaComputeRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("sla", "view")),
    request: Request = None,
):
    if payload.end <= payload.start:
        raise AppException("结束时间必须晚于开始时间", status_code=400)
    row = MonitoringService.compute_sla(db, payload.scope_type, payload.scope_id, payload.start, payload.end)
    record_audit_change(request, entity="monitor_sla", entity_id=row.id, before=None, after={
        "scope_type": row.scope_type, "scope_id": row.scope_id, "availability": row.availability,
        "incident_count": row.incident_count, "alert_count": row.alert_count,
    })
    return ok(row)


def _send_notification(channel_or_type, config_or_payload: dict[str, Any], payload: NotificationTestRequest | dict[str, Any] | None = None) -> None:
    send_notification(channel_or_type, config_or_payload, payload)
