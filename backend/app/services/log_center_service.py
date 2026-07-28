"""Log Center provider integrations and service helpers."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import Select, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from app.core.crypto import decrypt, encrypt
from app.core.exceptions import AppException
from app.models.log_center import LogArchive, LogHistory, LogProviderConfig, LogSavedQuery, LogSourceConfig
from app.models.operations import OpsCommandLog, OpsLoginLog
from app.schemas.common import Page
from app.schemas.log_center import LogSearchRequest
from app.services.notification_sender import guard_external_url


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    """Treat naive datetimes as UTC so epoch/ISO conversions ignore server TZ."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _like_term(value: str) -> str:
    """Escape LIKE metacharacters so user keywords match literally."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _page(db: Session, stmt: Select, count_stmt: Select, page: int, page_size: int):
    total = int(db.scalar(count_stmt) or 0)
    items = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return Page.create(items=items, total=total, page=page, page_size=page_size)


class LogProviderClient:
    """Uniform client over Elasticsearch/OpenSearch/Loki/Graylog HTTP APIs."""

    def __init__(self, provider: LogProviderConfig):
        self.provider = provider
        self.base_url = provider.base_url.rstrip("/")

    def _client(self) -> httpx.Client:
        guard_external_url(self.base_url)
        headers = {}
        auth = None
        if self.provider.auth_type == "bearer" and self.provider.token_encrypted:
            headers["Authorization"] = f"Bearer {decrypt(self.provider.token_encrypted)}"
        elif self.provider.auth_type == "basic" and self.provider.username:
            auth = (self.provider.username, decrypt(self.provider.password_encrypted) or "")
        # External targets must not disable TLS verification (MITM guard).
        return httpx.Client(base_url=self.base_url, headers=headers, auth=auth, verify=True, timeout=15)

    def test(self) -> dict[str, Any]:
        path = {
            "elasticsearch": "/",
            "opensearch": "/",
            "loki": "/ready",
            "graylog": "/api/system",
        }.get(self.provider.provider_type)
        if not path:
            raise AppException("不支持的日志Provider类型", status_code=400)
        with self._client() as client:
            response = client.get(path)
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError:
                payload = {"text": response.text[:200]}
        return {"status": "active", "response": payload}

    def search(self, query: LogSearchRequest) -> dict[str, Any]:
        if self.provider.provider_type in {"elasticsearch", "opensearch"}:
            return self._search_elastic(query)
        if self.provider.provider_type == "loki":
            return self._search_loki(query)
        if self.provider.provider_type == "graylog":
            return self._search_graylog(query)
        raise AppException("不支持的日志Provider类型", status_code=400)

    def tail(self, query: str | None, lines: int) -> dict[str, Any]:
        search_req = LogSearchRequest(provider_id=self.provider.id, query=query, page=1, page_size=lines)
        return self.search(search_req)

    def _search_elastic(self, query: LogSearchRequest) -> dict[str, Any]:
        index = self.provider.index_pattern or "*"
        must: list[dict[str, Any]] = []
        if query.query or query.keyword:
            # simple_query_string never throws on user input and, with a limited
            # flag set, avoids Lucene query_string injection (field/regex/range).
            must.append({
                "simple_query_string": {
                    "query": query.query or query.keyword,
                    "flags": "AND|OR|NOT|PHRASE|PREFIX|WHITESPACE",
                    "default_operator": "and",
                }
            })
        if query.level:
            must.append({"term": {"level.keyword": query.level}})
        filters: list[dict[str, Any]] = []
        if query.start or query.end:
            range_query: dict[str, Any] = {}
            if query.start:
                range_query["gte"] = query.start.isoformat()
            if query.end:
                range_query["lte"] = query.end.isoformat()
            filters.append({"range": {"@timestamp": range_query}})
        body = {
            "from": (query.page - 1) * query.page_size,
            "size": query.page_size,
            "sort": [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}],
            "query": {"bool": {"must": must or [{"match_all": {}}], "filter": filters}},
        }
        with self._client() as client:
            response = client.post(f"/{index}/_search", json=body)
            response.raise_for_status()
            payload = response.json()
        hits = payload.get("hits", {})
        total = hits.get("total", {})
        total_value = total.get("value", 0) if isinstance(total, dict) else int(total or 0)
        items = [hit.get("_source", {}) | {"_id": hit.get("_id"), "_index": hit.get("_index")} for hit in hits.get("hits", [])]
        return {"total": total_value, "items": items, "provider": self.provider.provider_type, "took_ms": payload.get("took")}

    def _search_loki(self, query: LogSearchRequest) -> dict[str, Any]:
        loki_query = query.query or query.keyword or '{job=~".+"}'
        params: dict[str, Any] = {"query": loki_query, "limit": query.page_size}
        if query.start:
            params["start"] = int(_as_utc(query.start).timestamp() * 1_000_000_000)
        if query.end:
            params["end"] = int(_as_utc(query.end).timestamp() * 1_000_000_000)
        with self._client() as client:
            response = client.get("/loki/api/v1/query_range", params=params)
            response.raise_for_status()
            payload = response.json()
        items = []
        for stream in payload.get("data", {}).get("result", []):
            labels = stream.get("stream", {})
            for ts, line in stream.get("values", []):
                items.append({"timestamp": ts, "message": line, "labels": labels})
        return {"total": len(items), "items": items, "provider": "loki", "took_ms": None}

    def _search_graylog(self, query: LogSearchRequest) -> dict[str, Any]:
        # Absolute from/to window instead of a hardcoded relative "last 1h".
        to_time = _as_utc(query.end) if query.end else utcnow()
        from_time = _as_utc(query.start) if query.start else (to_time - timedelta(hours=24))
        params = {
            "query": query.query or query.keyword or "*",
            "limit": query.page_size,
            "offset": (query.page - 1) * query.page_size,
            "from": from_time.isoformat(),
            "to": to_time.isoformat(),
        }
        with self._client() as client:
            response = client.get("/api/search/universal/absolute", params=params)
            response.raise_for_status()
            payload = response.json()
        messages = payload.get("messages", [])
        items = [item.get("message", item) for item in messages]
        return {"total": int(payload.get("total_results") or len(items)), "items": items, "provider": "graylog", "took_ms": None}


class LogCenterService:
    SORTABLE = {"id", "name", "created_at", "updated_at", "status"}

    @staticmethod
    def list_rows(db: Session, model, *, page: int = 1, page_size: int = 20, keyword: str | None = None, filters: list[Any] | None = None):
        conditions = [model.is_deleted.is_(False)]
        if filters:
            conditions.extend(filters)
        if keyword and hasattr(model, "name"):
            conditions.append(model.name.ilike(_like_term(keyword), escape="\\"))
        stmt = select(model).where(*conditions).order_by(model.created_at.desc())
        count_stmt = select(func.count(model.id)).where(*conditions)
        return _page(db, stmt, count_stmt, page, page_size)

    @staticmethod
    def get_or_404(db: Session, model, row_id: int):
        row = db.get(model, row_id)
        if not row or row.is_deleted:
            raise AppException("数据不存在", status_code=404)
        return row

    @staticmethod
    def create_provider(db: Session, data: dict[str, Any], user_id: int) -> LogProviderConfig:
        row = LogProviderConfig(
            name=data["name"],
            provider_type=data["provider_type"],
            base_url=str(data["base_url"]).rstrip("/"),
            auth_type=data.get("auth_type") or "none",
            username=data.get("username"),
            password_encrypted=encrypt(data.get("password")),
            token_encrypted=encrypt(data.get("token")),
            index_pattern=data.get("index_pattern"),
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
    def update_provider(db: Session, row_id: int, data: dict[str, Any], user_id: int) -> LogProviderConfig:
        row = LogCenterService.get_or_404(db, LogProviderConfig, row_id)
        for key in ("name", "auth_type", "username", "index_pattern", "verify_tls", "labels", "enabled"):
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
        row = LogCenterService.get_or_404(db, model, row_id)
        row.is_deleted = True
        row.updated_by = user_id
        db.commit()

    @staticmethod
    def test_provider(db: Session, provider_id: int) -> dict[str, Any]:
        row = LogCenterService.get_or_404(db, LogProviderConfig, provider_id)
        try:
            result = LogProviderClient(row).test()
            row.status = "active"
            row.last_error = None
            row.last_sync_at = utcnow()
            db.commit()
            return result
        except Exception as exc:  # noqa: BLE001
            row.status = "error"
            row.last_error = str(exc)
            db.commit()
            raise AppException(f"日志Provider连接失败: {exc}", status_code=502) from exc

    @staticmethod
    def search(db: Session, query: LogSearchRequest, user_id: int) -> dict[str, Any]:
        start = time.perf_counter()
        if query.provider_id:
            provider = LogCenterService.get_or_404(db, LogProviderConfig, query.provider_id)
            try:
                result = LogProviderClient(provider).search(query)
            except httpx.HTTPError as exc:
                raise AppException(f"日志检索失败: {exc}", status_code=502) from exc
        else:
            result = {"total": 0, "items": [], "provider": None, "took_ms": 0}
        duration = int((time.perf_counter() - start) * 1000)
        db.add(LogHistory(query=query.model_dump(mode="json"), provider_id=query.provider_id, result_count=result["total"], duration_ms=duration, created_by=user_id))
        db.commit()
        result["took_ms"] = result.get("took_ms") or duration
        return result

    @staticmethod
    def audit_logs(db: Session, page: int, page_size: int, keyword: str | None = None):
        # Unify SSH commands and logins into one time-ordered stream so page and
        # total reflect the real combined dataset instead of a truncated slice.
        command_sel = select(
            literal("ssh_command").label("type"),
            OpsCommandLog.created_at.label("time"),
            OpsCommandLog.user_id.label("user_id"),
            OpsCommandLog.resource_id.label("resource_id"),
            OpsCommandLog.command.label("message"),
            OpsCommandLog.risk_level.label("risk_level"),
        )
        if keyword:
            command_sel = command_sel.where(OpsCommandLog.command.ilike(_like_term(keyword), escape="\\"))
        login_sel = select(
            literal("login").label("type"),
            OpsLoginLog.login_at.label("time"),
            OpsLoginLog.user_id.label("user_id"),
            OpsLoginLog.resource_id.label("resource_id"),
            OpsLoginLog.status.label("message"),
            OpsLoginLog.abnormal_type.label("risk_level"),
        )
        combined = union_all(command_sel, login_sel).subquery()
        total = int(db.scalar(select(func.count()).select_from(combined)) or 0)
        rows = db.execute(
            select(combined)
            .order_by(combined.c.time.desc().nullslast())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [
            {
                "type": row.type,
                "time": row.time.isoformat() if row.time else None,
                "user_id": row.user_id,
                "resource_id": row.resource_id,
                "message": row.message,
                "risk_level": row.risk_level,
            }
            for row in rows
        ]
        return Page.create(items=items, total=total, page=page, page_size=page_size)
