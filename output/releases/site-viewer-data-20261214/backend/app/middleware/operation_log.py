"""Operation audit-log middleware.

Records every authenticated, state-changing request (POST/PUT/DELETE/PATCH)
into ``operation_logs`` with the acting user, a human-readable operation name,
the request path, **sanitized request parameters**, resulting status code,
failure detail, duration and client IP. Read requests are skipped to keep the
audit trail signal-rich.

Two audit findings shaped this module:

**P1-04** — it used to open a synchronous ``SessionLocal`` and COMMIT inside the
request path, on the event loop. Every write request paid an extra connect +
INSERT + COMMIT, and that blocking call stalled *all* concurrent requests on the
single-threaded loop. Records now enter a durable local outbox and a background
consumer writes them in batches off the event loop.

**P1-05** — it recorded only *that* something changed, never *what*. Compliance
(等保) and any real post-incident investigation need the parameters. They are
captured with a key blacklist applied recursively, so passwords, secrets, tokens
and keys never reach the table.
"""
from __future__ import annotations

import contextlib
import json
import logging
import math
import re
import time
from typing import Any

import jwt
from starlette.requests import Request

from app.core.config import settings
from app.core.security import decode_access_token

logger = logging.getLogger("opspilot.audit")

_AUDITED_METHODS = {"POST", "PUT", "DELETE", "PATCH"}
_SENSITIVE_READ_PATHS = (
    re.compile(r"/api/knowledge/(?:attachments/[^/]+|documents/\d+/versions(?:/.*)?)$"),
    re.compile(r"/api/kubernetes/clusters/\d+/pods/[^/]+/[^/]+/logs(?:/(?:stream|download))?$"),
    re.compile(r"/api/finops/cost-line-items/export/?$"),
)

# Substring match, case-insensitive: catches password / old_password /
# access_key / secret_key / api_token / webhook_secret / private_key / ...
_REDACTED_KEY_PARTS = (
    "password", "passwd", "secret", "token", "key", "credential",
    "authorization", "cookie", "session_key", "private",
)
_REDACTED = "***"

# Caps. An audit row must never be the reason a request is slow or a disk fills.
_MAX_BODY_BYTES = 64 * 1024
_MAX_PARAM_CHARS = 8000
_MAX_ERROR_CHARS = 2000

# Integration configuration accepts arbitrary JSON and credential-bearing URLs.
# Use an allowlist for these write bodies, including rejected/unauthorized ones.
_CONFIG_WRITE_PATH = re.compile(
    r"/api/(?:monitoring/(?:datasources|notifications|alert-rules|dashboards|widgets)"
    r"|log-center/(?:providers|sources|archives|saved-queries))(?:/[^/]+)?(?:/widgets)?/?$"
)
_ALERT_ACTION_PATH = re.compile(r"/api/monitoring/alerts/(?:ack|recover|close|dispatch)/?$")
_QUERY_ACTION_PATH = re.compile(
    r"/api/(?:monitoring/prometheus/(?:query|query-range|validate)|log-center/(?:search|tail))/?$"
)
_AUTOMATION_ACTION_PATH = re.compile(r"/api/automation(?:/.*)?$")
_CLOUD_ACCOUNT_ACTION_PATH = re.compile(r"/api/accounts(?:/.*)?$")
_KUBERNETES_ACTION_PATH = re.compile(
    r"/api/(?:kubernetes|k8s-clusters|helm-releases|argocd-apps|argocd-applications)(?:/.*)?$"
)
_APPLICATION_ACTION_PATH = re.compile(r"/api/applications(?:/.*)?$")
_CICD_ACTION_PATH = re.compile(r"/api/(?:ci-platforms|pipelines|releases)(?:/.*)?$")
_OPS_ACTION_PATH = re.compile(r"/api/(?:ops|terminal|roles)(?:/.*)?$")
_OPS_FILE_ACTION_PATH = re.compile(
    r"/api/ops/files/(?:upload|remove|move|mkdir|compress|extract|chmod)/?$"
)
_GOVERNANCE_ACTION_PATH = re.compile(r"/api/(?:finops|cloud-resource-center|system|resources|windows)(?:/.*)?$")
_CONFIG_AUDIT_FIELDS = {
    "name", "datasource_type", "provider_type", "channel_type", "auth_type",
    "username", "enabled", "verify_tls",
    "datasource_id", "rule_type", "severity", "duration", "provider_id", "source_type",
    "collection_mode", "resource_id", "application_id", "environment_id", "cluster_id",
    "title", "widget_type", "sort_order", "is_public", "refresh_interval",
    "compression", "storage_type",
}
_QUERY_AUDIT_FIELDS = {"datasource_id", "provider_id", "page", "page_size", "lines"}
_OPS_FILE_AUDIT_FIELDS = {"resource_id", "recursive", "mode"}

# (method, compiled path regex) -> friendly Chinese operation label
_OPERATION_RULES: list[tuple[str, re.Pattern, str]] = [
    ("GET", re.compile(r"/finops/cost-line-items/export/?$"), "导出资源级账单"),
    ("POST", re.compile(r"/monitoring/certificates/?$"), "新增域名证书监控"),
    ("PUT", re.compile(r"/monitoring/certificates/\d+/?$"), "编辑域名证书监控"),
    ("DELETE", re.compile(r"/monitoring/certificates/\d+/?$"), "删除域名证书监控"),
    ("POST", re.compile(r"/monitoring/certificates/\d+/check/?$"), "检测域名 SSL 证书"),
    ("POST", re.compile(r"/monitoring/dashboards/?$"), "新增监控Dashboard"),
    ("PUT", re.compile(r"/monitoring/dashboards/\d+/?$"), "编辑监控Dashboard"),
    ("DELETE", re.compile(r"/monitoring/dashboards/\d+/?$"), "删除监控Dashboard"),
    ("POST", re.compile(r"/monitoring/dashboards/\d+/widgets/?$"), "新增监控组件"),
    ("PUT", re.compile(r"/monitoring/widgets/\d+/?$"), "编辑监控组件"),
    ("DELETE", re.compile(r"/monitoring/widgets/\d+/?$"), "删除监控组件"),
    ("POST", re.compile(r"/monitoring/alerts/dispatch/?$"), "分发告警通知"),
    ("POST", re.compile(r"/monitoring/datasources/\d+/test/?$"), "测试监控数据源连接"),
    ("POST", re.compile(r"/monitoring/datasources/\d+/sync-targets/?$"), "同步监控Targets"),
    ("POST", re.compile(r"/monitoring/datasources/\d+/sync-metrics/?$"), "同步监控指标元数据"),
    ("POST", re.compile(r"/monitoring/datasources/\d+/sync-alerts/?$"), "同步监控告警"),
    ("POST", re.compile(r"/monitoring/alert-rules/\d+/test/?$"), "测试告警规则"),
    ("POST", re.compile(r"/monitoring/notifications/\d+/test/?$"), "测试通知渠道"),
    ("POST", re.compile(r"/monitoring/sla/compute/?$"), "计算监控SLA"),
    ("POST", re.compile(r"/monitoring/alert-rules/?$"), "新增告警规则"),
    ("PUT", re.compile(r"/monitoring/alert-rules/\d+/?$"), "编辑告警规则"),
    ("DELETE", re.compile(r"/monitoring/alert-rules/\d+/?$"), "删除告警规则"),
    ("POST", re.compile(r"/log-center/sources/?$"), "新增日志源"),
    ("PUT", re.compile(r"/log-center/sources/\d+/?$"), "编辑日志源"),
    ("DELETE", re.compile(r"/log-center/sources/\d+/?$"), "删除日志源"),
    ("POST", re.compile(r"/monitoring/alerts/ack/?$"), "确认告警"),
    ("POST", re.compile(r"/monitoring/alerts/recover/?$"), "恢复告警"),
    ("POST", re.compile(r"/monitoring/alerts/close/?$"), "关闭告警"),
    ("POST", re.compile(r"/monitoring/datasources/?$"), "新增监控数据源"),
    ("PUT", re.compile(r"/monitoring/datasources/\d+/?$"), "编辑监控数据源"),
    ("DELETE", re.compile(r"/monitoring/datasources/\d+/?$"), "删除监控数据源"),
    ("POST", re.compile(r"/monitoring/notifications/?$"), "新增通知渠道"),
    ("PUT", re.compile(r"/monitoring/notifications/\d+/?$"), "编辑通知渠道"),
    ("DELETE", re.compile(r"/monitoring/notifications/\d+/?$"), "删除通知渠道"),
    ("POST", re.compile(r"/log-center/providers/?$"), "新增日志Provider"),
    ("PUT", re.compile(r"/log-center/providers/\d+/?$"), "编辑日志Provider"),
    ("DELETE", re.compile(r"/log-center/providers/\d+/?$"), "删除日志Provider"),
    ("POST", re.compile(r"/log-center/archives/?$"), "创建日志归档任务"),
    ("POST", re.compile(r"/log-center/saved-queries/?$"), "保存日志查询"),
    ("POST", re.compile(r"/log-center/providers/\d+/test/?$"), "测试日志Provider连接"),
    ("POST", re.compile(r"/automation/templates/?$"), "新增自动化模板"),
    ("POST", re.compile(r"/ci-platforms/?$"), "新增CI平台"),
    ("PUT", re.compile(r"/ci-platforms/\d+/?$"), "编辑CI平台"),
    ("DELETE", re.compile(r"/ci-platforms/\d+/?$"), "删除CI平台"),
    ("POST", re.compile(r"^/ci-platforms/\d+/test-connection/?$"), "测试CI平台连接"),
    ("POST", re.compile(r"^/ci-platforms/\d+/webhook/?$"), "处理CI平台Webhook"),
    ("POST", re.compile(r"/pipelines/?$"), "新增流水线"),
    ("PUT", re.compile(r"/pipelines/\d+/?$"), "编辑流水线"),
    ("DELETE", re.compile(r"/pipelines/\d+/?$"), "删除流水线"),
    ("POST", re.compile(r"^/pipelines/\d+/trigger/?$"), "触发流水线"),
    ("POST", re.compile(r"^/pipelines/\d+/builds/\d+/sync/?$"), "同步流水线构建"),
    ("POST", re.compile(r"^/pipelines/\d+/sync-latest/?$"), "同步最新流水线构建"),
    ("POST", re.compile(r"^/pipelines/\d+/builds/\d+/cancel/?$"), "取消流水线构建"),
    ("POST", re.compile(r"^/releases/?$"), "创建发布"),
    ("POST", re.compile(r"^/releases/rollback/?$"), "创建发布回滚"),
    ("PATCH", re.compile(r"^/releases/\d+/?$"), "更新发布"),
    ("POST", re.compile(r"^/releases/\d+/approve/?$"), "批准发布"),
    ("POST", re.compile(r"^/releases/\d+/reject/?$"), "拒绝发布"),
    ("POST", re.compile(r"^/releases/\d+/execute/?$"), "执行发布"),
    ("POST", re.compile(r"/auth/login$"), "用户登录"),
    ("POST", re.compile(r"/auth/logout$"), "退出登录"),
    ("POST", re.compile(r"/auth/change-password$"), "修改本人密码"),
    ("POST", re.compile(r"/users/\d+/reset-password$"), "重置用户密码"),
    ("PUT", re.compile(r"/users/\d+/role$"), "变更用户角色"),
    ("POST", re.compile(r"/accounts$"), "新增云账号"),
    ("PUT", re.compile(r"/accounts/\d+$"), "编辑云账号"),
    ("DELETE", re.compile(r"/accounts/\d+$"), "删除云账号"),
    ("POST", re.compile(r"/accounts/\d+/test$"), "测试连接"),
    ("POST", re.compile(r"/accounts/\d+/sync$"), "触发同步"),
    ("POST", re.compile(r"/automation/execute$"), "执行自动化脚本"),
    ("POST", re.compile(r"/automation/executions/\d+/approve$"), "审批自动化执行"),
    ("POST", re.compile(r"/ops/permissions/grant$"), "授予资源权限"),
    ("DELETE", re.compile(r"/ops/permissions/\d+$"), "撤销资源权限"),
    ("POST", re.compile(r"/ops/credentials$"), "创建主机凭据"),
    ("PUT", re.compile(r"/ops/credentials/\d+$"), "更新主机凭据"),
    ("DELETE", re.compile(r"/ops/credentials/\d+$"), "删除主机凭据"),
    ("POST", re.compile(r"/ops/credentials/\d+/test-connection$"), "测试主机凭据连接"),
    ("POST", re.compile(r"/ops/unified/credentials$"), "创建统一主机凭据"),
    ("PUT", re.compile(r"/ops/unified/credentials/\d+$"), "更新统一主机凭据"),
    ("DELETE", re.compile(r"/ops/unified/credentials/\d+$"), "删除统一主机凭据"),
    ("POST", re.compile(r"/ops/sessions$"), "创建统一运维会话"),
    ("POST", re.compile(r"/ops/sessions/[^/]+/disconnect$"), "断开统一运维会话"),
    ("POST", re.compile(r"/ops/files/upload$"), "上传运维文件"),
    ("POST", re.compile(r"/ops/files/remove$"), "删除运维文件"),
    ("POST", re.compile(r"/ops/files/move$"), "移动运维文件"),
    ("POST", re.compile(r"/ops/files/mkdir$"), "创建运维目录"),
    ("POST", re.compile(r"/ops/files/compress$"), "压缩运维文件"),
    ("POST", re.compile(r"/ops/files/extract$"), "解压运维文件"),
    ("POST", re.compile(r"/ops/files/chmod$"), "修改运维文件权限"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/secrets/[^/]+/[^/]+/reveal$"), "查看Kubernetes Secret"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/discovery$"), "执行Kubernetes资源发现"),
    ("POST", re.compile(r"/kubernetes/access-grants$"), "创建Kubernetes访问授权"),
    ("DELETE", re.compile(r"/kubernetes/access-grants/\d+$"), "删除Kubernetes访问授权"),
    ("POST", re.compile(r"/kubernetes/argocd/servers$"), "新增ArgoCD Server"),
    ("PUT", re.compile(r"/kubernetes/argocd/servers/\d+$"), "更新ArgoCD Server"),
    ("DELETE", re.compile(r"/kubernetes/argocd/servers/\d+$"), "停用ArgoCD Server"),
    ("POST", re.compile(r"/kubernetes/argocd/servers/\d+/test$"), "测试ArgoCD Server连接"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/helm/releases$"), "安装Helm Release"),
    ("PUT", re.compile(r"/kubernetes/clusters/\d+/helm/releases/[^/]+/[^/]+$"), "升级Helm Release"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/helm/releases/[^/]+/[^/]+/rollback$"), "回滚Helm Release"),
    ("DELETE", re.compile(r"/kubernetes/clusters/\d+/helm/releases/[^/]+/[^/]+$"), "卸载Helm Release"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/resources/[^/]+$"), "创建Kubernetes资源"),
    ("PATCH", re.compile(r"/kubernetes/clusters/\d+/resources/[^/]+/[^/]+$"), "修改Kubernetes资源"),
    ("DELETE", re.compile(r"/kubernetes/clusters/\d+/resources/[^/]+/[^/]+$"), "删除Kubernetes资源"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/workloads/[^/]+/[^/]+/[^/]+/scale$"), "扩缩容Kubernetes工作负载"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/workloads/[^/]+/[^/]+/[^/]+/restart$"), "重启Kubernetes工作负载"),
    ("POST", re.compile(r"/kubernetes/argocd/servers/\d+/applications/[^/]+/refresh$"), "刷新ArgoCD应用"),
    ("POST", re.compile(r"/kubernetes/argocd/servers/\d+/applications/[^/]+/sync$"), "同步ArgoCD应用"),
    ("POST", re.compile(r"/kubernetes/argocd/servers/\d+/applications/[^/]+/rollback$"), "回滚ArgoCD应用"),
    ("POST", re.compile(r"/applications/\d+/releases$"), "创建应用发布记录"),
    ("PATCH", re.compile(r"/applications/\d+/releases/\d+$"), "更新应用发布记录"),
    ("POST", re.compile(r"/applications/\d+/releases/\d+/rollback$"), "提交应用发布回滚"),
    ("POST", re.compile(r"/kubernetes/clusters/\d+/resources/[^/]+/exports$"), "创建Kubernetes资源导出"),
    ("DELETE", re.compile(r"/kubernetes/exports/[^/]+$"), "取消Kubernetes资源导出"),
    ("POST", re.compile(r"/kubernetes/exports/[^/]+/retry$"), "重试Kubernetes资源导出"),
    ("POST", re.compile(r"/dictionaries/$"), "创建系统数据字典"),
    ("PUT", re.compile(r"/dictionaries/\d+$"), "更新系统数据字典"),
    ("DELETE", re.compile(r"/dictionaries/\d+$"), "删除系统数据字典"),
]


def _operation_name(method: str, path: str) -> str:
    for m, pattern, label in _OPERATION_RULES:
        if m == method and pattern.search(path):
            return label
    return f"{method} {path}"


def _client_ip(request: Request) -> str:
    from app.api.deps import client_ip

    return client_ip(request) or "unknown"


def _is_redacted_key(key: str) -> bool:
    lowered = key.lower()
    if lowered == "keyword":
        return False
    return lowered in {"otp", "totp"} or any(part in lowered for part in _REDACTED_KEY_PARTS)


def sanitize(value: Any, _depth: int = 0) -> Any:
    """Recursively replace sensitive values with ``***``.

    Blacklist by key name rather than by value, because a secret is only
    recognisable by what it is called. Depth is bounded so a pathological payload
    cannot make auditing expensive.
    """
    if _depth > 6:
        return "<truncated>"
    if isinstance(value, float) and not math.isfinite(value):
        return "<non-finite number>"
    if isinstance(value, dict):
        return {
            key: (_REDACTED if _is_redacted_key(str(key)) else sanitize(item, _depth + 1))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [sanitize(item, _depth + 1) for item in value[:50]]
    if isinstance(value, str) and len(value) > 512:
        return value[:512] + "…"
    return value


def _token_claims(request: Request) -> dict[str, Any] | None:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    try:
        return decode_access_token(auth.split(" ", 1)[1].strip())
    except jwt.PyJWTError:
        return None


# Kept as an import alias for existing internal consumers.
from app.core.audit_writer import AuditWriter as _AuditWriter

_writer = _AuditWriter()


class OperationLogMiddleware:
    """Observe ASGI messages without consuming/rebuilding response streams."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not settings.operation_audit_enabled:
            return await self.app(scope, receive, send)
        request = Request(scope)
        method, path = request.method.upper(), request.url.path
        sensitive_read = method == "GET" and any(pattern.search(path) for pattern in _SENSITIVE_READ_PATHS)
        if not ((method in _AUDITED_METHODS or sensitive_read) and "/api/" in path):
            return await self.app(scope, receive, send)

        raw_body, error_body = bytearray(), bytearray()
        body_size = error_size = 0
        status_code = 500
        content_type = ""
        completed = False
        started = time.monotonic()

        async def observed_receive():
            nonlocal body_size
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                body_size += len(body)
                raw_body.extend(body[:max(0, _MAX_BODY_BYTES - len(raw_body))])
            return message

        async def observed_send(message):
            nonlocal status_code, content_type, error_size, completed
            if message["type"] == "http.response.start":
                status_code = message["status"]
                content_type = dict(message.get("headers", [])).get(b"content-type", b"").decode("latin-1")
            elif message["type"] == "http.response.body":
                if status_code >= 400:
                    body = message.get("body", b"")
                    error_size += len(body)
                    error_body.extend(body[:max(0, _MAX_BODY_BYTES - len(error_body))])
                completed = not message.get("more_body", False)
            await send(message)

        try:
            await self.app(scope, observed_receive, observed_send)
        finally:
            try:
                claims = _token_claims(request)
                username, user_id = None, None
                if claims:
                    username = claims.get("username") or claims.get("sub")
                    with contextlib.suppress(TypeError, ValueError):
                        user_id = int(claims.get("sub"))
                if username is None and path.endswith("/auth/login"):
                    username = "(login attempt)"
                params = self._params(request, bytes(raw_body))
                if body_size > _MAX_BODY_BYTES:
                    params = {**(params or {}), "body": f"<{body_size} bytes, not recorded>"}
                request_id = scope.get("state", {}).get("request_id")
                if request_id:
                    params = {**(params or {}), "request_id": request_id}
                audit_changes = scope.get("state", {}).get("audit_changes")
                if audit_changes:
                    cleaned_changes = sanitize(audit_changes)
                    params = {**(params or {}), "changes": cleaned_changes,
                              "change_count": len(audit_changes),
                              "changes_truncated": len(cleaned_changes) < len(audit_changes)}
                params = self._bounded_params(params)
                await _writer.submit({
                    "username": None if username is None else str(username)[:64],
                    "user_id": user_id,
                    "operation": _operation_name(method, path)[:128],
                    "method": method,
                    "request_path": path[:512],
                    "status_code": status_code,
                    "ip": _client_ip(request),
                    "request_params": params,
                    "error_detail": self._error_detail(
                        status_code, bytes(error_body), content_type,
                        oversized=error_size > _MAX_BODY_BYTES,
                    ) if completed else "<response interrupted>",
                    "duration_ms": int((time.monotonic() - started) * 1000),
                })
            except Exception as exc:
                # Local disk failure is a visible incident, never a silent drop.
                logger.critical("audit durable enqueue failed (%s)", type(exc).__name__)

    @staticmethod
    def _params(request: Request, raw_body: bytes) -> dict | None:
        """Sanitized query + body parameters, or ``None`` when there are none."""
        params: dict[str, Any] = {}

        def clean(value):
            if request.url.path.startswith("/api/knowledge/"):
                return _REDACTED
            if _OPS_FILE_ACTION_PATH.fullmatch(request.url.path):
                if not isinstance(value, dict):
                    return _REDACTED
                # File names, absolute paths and the credential selector can
                # expose workload topology. The committed action snapshot holds
                # the resource ID and operation; only the safe execution flags
                # are useful in the generic request record.
                value = {
                    key: item if key in _OPS_FILE_AUDIT_FIELDS
                    and (
                        (key == "resource_id" and str(item).isdigit())
                        or (key == "recursive" and str(item).lower() in {"true", "false"})
                        or (key == "mode" and bool(re.fullmatch(r"[0-7]{3,4}", str(item))))
                    ) else _REDACTED
                    for key, item in value.items()
                }
                return sanitize(value)
            if (_AUTOMATION_ACTION_PATH.fullmatch(request.url.path)
                    or _CLOUD_ACCOUNT_ACTION_PATH.fullmatch(request.url.path)
                    or _KUBERNETES_ACTION_PATH.fullmatch(request.url.path)
                    or _APPLICATION_ACTION_PATH.fullmatch(request.url.path)
                    or _CICD_ACTION_PATH.fullmatch(request.url.path)
                    or _OPS_ACTION_PATH.fullmatch(request.url.path)
                    or _GOVERNANCE_ACTION_PATH.fullmatch(request.url.path)):
                # Scripts, target selectors, parameters and approval comments are
                # potentially sensitive free-form inputs. Cloud provider config,
                # manifests, patches, Helm values and application release or
                # integration configuration, host credentials, terminal inputs,
                # RBAC descriptions and governance rules have the same property.
                # Dedicated change snapshots retain only allowlisted metadata or
                # fingerprints, so middleware capture must not duplicate inputs.
                return _REDACTED
            if _ALERT_ACTION_PATH.fullmatch(request.url.path):
                if not isinstance(value, dict):
                    return _REDACTED
                value = {
                    key: item if key == "alert_ids" and isinstance(item, list)
                    and all(type(element) is int for element in item) else _REDACTED
                    for key, item in value.items()
                }
            if _CONFIG_WRITE_PATH.fullmatch(request.url.path):
                if not isinstance(value, dict):
                    return _REDACTED
                value = {
                    key: item if key in _CONFIG_AUDIT_FIELDS and not isinstance(item, (dict, list)) else _REDACTED
                    for key, item in value.items()
                }
            if _QUERY_ACTION_PATH.fullmatch(request.url.path):
                if not isinstance(value, dict):
                    return _REDACTED
                value = {
                    key: item if key in _QUERY_AUDIT_FIELDS and type(item) is int else _REDACTED
                    for key, item in value.items()
                }
            return sanitize(value)

        if request.query_params:
            params["query"] = clean(dict(request.query_params))

        if raw_body:
            if len(raw_body) > _MAX_BODY_BYTES:
                params["body"] = f"<{len(raw_body)} bytes, not recorded>"
            else:
                try:
                    params["body"] = clean(json.loads(raw_body))
                except (ValueError, UnicodeDecodeError, RecursionError):
                    # Non-JSON (file upload, form post): record only its shape.
                    params["body"] = f"<non-json, {len(raw_body)} bytes>"

        if not params:
            return None
        return OperationLogMiddleware._bounded_params(params)

    @staticmethod
    def _bounded_params(params: dict | None) -> dict | None:
        """Apply the row-size cap after middleware metadata is attached too."""
        if not params:
            return None
        serialized = json.dumps(params, ensure_ascii=False, default=str)
        if len(serialized) > _MAX_PARAM_CHARS:
            result = {"truncated": True, "preview": serialized[:_MAX_PARAM_CHARS]}
            if "change_count" in params:
                result.update(change_count=params["change_count"], changes_truncated=True)
            return result
        return params

    @staticmethod
    def _error_detail(status_code: int, body: bytes, content_type: str, *, oversized: bool = False) -> str | None:
        if status_code < 400:
            return None
        if oversized:
            # Never log an incomplete JSON prefix: a cut-off secret cannot be
            # reliably identified/redacted by its containing key.
            return "<error response exceeds capture limit>"
        if not body:
            return None
        if "json" not in content_type.lower():
            return "<non-json error response>"
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeError, RecursionError):
            return "<invalid JSON error response>"

        def hide_validation_input(value, depth=0):
            if depth > 6:
                return "<truncated>"
            if isinstance(value, dict):
                return {key: (_REDACTED if key in {"input", "ctx"} else hide_validation_input(item, depth + 1)) for key, item in value.items()}
            if isinstance(value, list):
                return [hide_validation_input(item, depth + 1) for item in value[:50]]
            return value

        cleaned = sanitize(hide_validation_input(payload))
        return json.dumps(cleaned, ensure_ascii=False)[:_MAX_ERROR_CHARS]
