"""Real Argo CD Server REST gateway and audited lifecycle operations."""
from __future__ import annotations

import copy
import hashlib
import ssl
from datetime import datetime, timedelta, timezone
from time import perf_counter
from typing import Any, Awaitable, Callable
from urllib.parse import quote, urlparse
from uuid import uuid4

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.crypto import decrypt, encrypt
from app.core.exceptions import AppException
from app.models.kubernetes_argocd import KubernetesArgoCDOperation, KubernetesArgoCDServer
from app.models.user import User


SENSITIVE_KEYS = {
    "password", "bearertoken", "sshprivatekey", "tlsclientcertdata", "tlsclientcertkey",
    "githubappprivatekey", "values", "valuesobject", "jwtTokens", "token",
    "clientsecret", "refreshtoken",
}


def _redact(value: Any) -> Any:
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key.lower() in {entry.lower() for entry in SENSITIVE_KEYS}:
            result[key] = "<redacted>"
        elif key == "parameters" and isinstance(item, list):
            result[key] = [{**{k: v for k, v in entry.items() if k != "value"}, "value": "<redacted>"} for entry in item]
        else:
            result[key] = _redact(item)
    return result


def summarize_application(item: dict[str, Any]) -> dict[str, Any]:
    metadata = item.get("metadata") or {}
    spec = item.get("spec") or {}
    status = item.get("status") or {}
    source = spec.get("source") or ((spec.get("sources") or [{}])[0])
    destination = spec.get("destination") or {}
    operation = status.get("operationState") or {}
    return {
        "name": metadata.get("name"),
        "namespace": metadata.get("namespace"),
        "project": spec.get("project") or "default",
        "repo_url": source.get("repoURL"),
        "path": source.get("path"),
        "chart": source.get("chart"),
        "target_revision": source.get("targetRevision"),
        "destination_server": destination.get("server") or destination.get("name"),
        "destination_namespace": destination.get("namespace"),
        "health_status": (status.get("health") or {}).get("status") or "Unknown",
        "sync_status": (status.get("sync") or {}).get("status") or "Unknown",
        "revision": (status.get("sync") or {}).get("revision"),
        "operation_phase": operation.get("phase"),
        "operation_message": operation.get("message"),
        "reconciled_at": status.get("reconciledAt"),
        "created_at": metadata.get("creationTimestamp"),
    }


class ArgoCDGateway:
    def __init__(self, server: KubernetesArgoCDServer, *, timeout: float = 30.0) -> None:
        self.server = server
        self.base_url = server.base_url.rstrip("/")
        token = decrypt(server.token) or ""
        if not token:
            raise AppException("ArgoCD Token未配置", status_code=422, code="argocd_token_missing")
        verify: bool | ssl.SSLContext = server.verify_tls
        if server.verify_tls and server.ca_cert:
            try:
                verify = ssl.create_default_context(cadata=server.ca_cert)
            except ssl.SSLError as exc:
                raise AppException("ArgoCD CA证书无效", status_code=422) from exc
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=10),
            verify=verify,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.client.aclose()

    async def request(self, method: str, path: str, *, params=None, json_body=None) -> httpx.Response:
        try:
            response = await self.client.request(method, f"{self.base_url}{path}", params=params, json=json_body)
        except httpx.TimeoutException as exc:
            raise AppException("ArgoCD Server请求超时", status_code=504, code="argocd_timeout") from exc
        except httpx.ConnectError as exc:
            raise AppException("无法连接ArgoCD Server", status_code=502, code="argocd_unavailable") from exc
        if response.is_success:
            return response
        try:
            payload = response.json()
            message = payload.get("message") or payload.get("error") or response.reason_phrase
        except (ValueError, AttributeError):
            message = response.reason_phrase
        if response.status_code == 401:
            raise AppException("ArgoCD Token无效或已过期", status_code=502, code="argocd_credential_invalid")
        if response.status_code == 403:
            raise AppException("ArgoCD RBAC权限不足", status_code=403, code="argocd_forbidden")
        mapped = {404: 404, 409: 409, 422: 422, 429: 503, 503: 503}.get(response.status_code, 502)
        raise AppException(f"ArgoCD API请求失败: {str(message)[:300]}", status_code=mapped, code="argocd_api_error")

    async def version(self) -> str | None:
        payload = (await self.request("GET", "/api/version")).json()
        return payload.get("Version") or payload.get("version")

    async def applications(self, *, project: str | None = None, selector: str | None = None) -> list[dict[str, Any]]:
        payload = (await self.request(
            "GET", "/api/v1/applications",
            params={key: value for key, value in {"project": project, "selector": selector}.items() if value},
        )).json()
        return [summarize_application(item) for item in payload.get("items") or []]

    async def application(self, name: str, *, refresh: str | None = None) -> dict[str, Any]:
        payload = (await self.request(
            "GET", f"/api/v1/applications/{quote(name, safe='-._~')}",
            params={"refresh": refresh} if refresh else None,
        )).json()
        sanitized = _redact(copy.deepcopy(payload))
        metadata = sanitized.get("metadata") or {}
        metadata.pop("managedFields", None)
        return {
            "summary": summarize_application(payload),
            "application": sanitized,
            "history": (payload.get("status") or {}).get("history") or [],
            "resources": (payload.get("status") or {}).get("resources") or [],
        }

    async def projects(self) -> list[dict[str, Any]]:
        items = (await self.request("GET", "/api/v1/projects")).json().get("items") or []
        return [_redact(item) for item in items]

    async def repositories(self) -> list[dict[str, Any]]:
        items = (await self.request("GET", "/api/v1/repositories")).json().get("items") or []
        return [_redact(item) for item in items]

    async def sync(self, name: str, *, revision: str | None, prune: bool, dry_run: bool, strategy: str) -> dict[str, Any]:
        body: dict[str, Any] = {"prune": prune, "dryRun": dry_run}
        if revision:
            body["revision"] = revision
        body["strategy"] = {"hook": {}} if strategy == "hook" else {"apply": {"force": False}}
        payload = (await self.request(
            "POST", f"/api/v1/applications/{quote(name, safe='-._~')}/sync", json_body=body
        )).json()
        return {"summary": summarize_application(payload), "dry_run": dry_run}

    async def rollback(self, name: str, history_id: int) -> dict[str, Any]:
        payload = (await self.request(
            "POST", f"/api/v1/applications/{quote(name, safe='-._~')}/rollback",
            json_body={"id": history_id},
        )).json()
        return {"summary": summarize_application(payload), "history_id": history_id}


class KubernetesArgoCDService:
    @staticmethod
    def validate_url(value: str) -> str:
        parsed = urlparse((value or "").strip())
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise AppException("ArgoCD Server必须是无凭据、无查询参数的HTTPS地址", status_code=422)
        return value.rstrip("/")

    @staticmethod
    def create_server(db: Session, **values) -> KubernetesArgoCDServer:
        existing = db.scalar(select(KubernetesArgoCDServer).where(KubernetesArgoCDServer.name == values["name"]))
        if existing and existing.enabled:
            raise AppException("ArgoCD Server名称已存在", status_code=409)
        token = values.pop("token")
        values["base_url"] = KubernetesArgoCDService.validate_url(values["base_url"])
        if existing:
            for key, value in values.items():
                setattr(existing, key, value)
            existing.token = encrypt(token)
            existing.credential_fingerprint = hashlib.sha256(token.encode()).hexdigest()
            existing.enabled = True
            existing.status = "unknown"
            db.commit()
            db.refresh(existing)
            return existing
        server = KubernetesArgoCDServer(
            **values,
            token=encrypt(token),
            credential_fingerprint=hashlib.sha256(token.encode()).hexdigest(),
        )
        db.add(server)
        db.commit()
        db.refresh(server)
        return server

    @staticmethod
    def update_server(db: Session, server: KubernetesArgoCDServer, **values) -> KubernetesArgoCDServer:
        token = values.pop("token", None)
        if "base_url" in values and values["base_url"]:
            values["base_url"] = KubernetesArgoCDService.validate_url(values["base_url"])
        if "name" in values and values["name"] != server.name and db.scalar(
            select(KubernetesArgoCDServer).where(KubernetesArgoCDServer.name == values["name"])
        ):
            raise AppException("ArgoCD Server名称已存在", status_code=409)
        for key, value in values.items():
            if value is not None:
                setattr(server, key, value)
        if token:
            server.token = encrypt(token)
            server.credential_fingerprint = hashlib.sha256(token.encode()).hexdigest()
        db.commit()
        db.refresh(server)
        return server

    @staticmethod
    async def execute(
        db: Session,
        server: KubernetesArgoCDServer,
        *,
        application: str,
        action: str,
        user: User,
        client_ip: str | None,
        request_summary: dict[str, Any],
        operation: Callable[[], Awaitable[dict[str, Any]]],
        dry_run: bool = False,
    ) -> tuple[KubernetesArgoCDOperation, dict[str, Any]]:
        stale_before = datetime.now(timezone.utc) - timedelta(hours=1)
        db.execute(
            update(KubernetesArgoCDOperation)
            .where(
                KubernetesArgoCDOperation.status == "running",
                KubernetesArgoCDOperation.started_at < stale_before,
            )
            .values(
                status="failed", error="后端异常退出，操作状态已恢复",
                finished_at=datetime.now(timezone.utc),
            )
        )
        record = KubernetesArgoCDOperation(
            operation_id=uuid4().hex,
            server_id=server.id,
            cluster_id=server.cluster_id,
            application=application,
            action=action,
            status="running",
            dry_run=dry_run,
            request_summary=request_summary,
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
            raise AppException("该ArgoCD Application已有操作运行中", status_code=409) from exc
        started = perf_counter()
        try:
            result = await operation()
            record.status = "validated" if dry_run else "succeeded"
            record.result_summary = result.get("summary") or result
            return record, result
        except AppException as exc:
            record.status = "failed"
            record.error = exc.message[:1000]
            raise
        except Exception as exc:  # noqa: BLE001
            record.status = "failed"
            record.error = "ArgoCD操作发生未预期错误"
            raise AppException("ArgoCD操作失败", status_code=502) from exc
        finally:
            record.finished_at = datetime.now(timezone.utc)
            record.duration_ms = int((perf_counter() - started) * 1000)
            db.commit()
