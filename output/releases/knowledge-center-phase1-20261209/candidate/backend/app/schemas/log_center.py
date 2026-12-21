"""Schemas for Log Center APIs."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl


ProviderType = Literal["elasticsearch", "opensearch", "loki", "graylog"]
AuthType = Literal["none", "basic", "bearer"]


class LogProviderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    provider_type: ProviderType
    base_url: HttpUrl
    auth_type: AuthType = "none"
    username: str | None = Field(None, max_length=128)
    password: str | None = Field(None, max_length=4096)
    token: str | None = Field(None, max_length=4096)
    index_pattern: str | None = Field(None, max_length=256)
    verify_tls: bool = True
    labels: dict[str, Any] | None = None
    enabled: bool = True


class LogProviderUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    base_url: HttpUrl | None = None
    auth_type: AuthType | None = None
    username: str | None = Field(None, max_length=128)
    password: str | None = Field(None, max_length=4096)
    token: str | None = Field(None, max_length=4096)
    index_pattern: str | None = Field(None, max_length=256)
    verify_tls: bool | None = None
    labels: dict[str, Any] | None = None
    enabled: bool | None = None


class LogProviderOut(BaseModel):
    id: int
    name: str
    provider_type: str
    base_url: str
    auth_type: str
    username: str | None
    index_pattern: str | None
    verify_tls: bool
    labels: dict[str, Any] | None
    enabled: bool
    status: str
    last_error: str | None
    last_sync_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LogSourceCreate(BaseModel):
    provider_id: int | None = None
    name: str = Field(..., min_length=1, max_length=128)
    source_type: Literal["linux", "windows", "kubernetes", "application", "audit", "custom"]
    collection_mode: Literal["provider", "agent", "tail", "journalctl", "winrm", "kubectl"] = "provider"
    path_pattern: str | None = Field(None, max_length=512)
    query_template: str | None = None
    resource_id: int | None = None
    application_id: int | None = None
    environment_id: int | None = None
    cluster_id: int | None = None
    namespace: str | None = Field(None, max_length=128)
    workload: str | None = Field(None, max_length=256)
    pod: str | None = Field(None, max_length=256)
    container: str | None = Field(None, max_length=256)
    labels: dict[str, Any] | None = None
    enabled: bool = True


class LogSourceUpdate(BaseModel):
    provider_id: int | None = None
    name: str | None = Field(None, min_length=1, max_length=128)
    collection_mode: str | None = Field(None, max_length=32)
    path_pattern: str | None = Field(None, max_length=512)
    query_template: str | None = None
    resource_id: int | None = None
    application_id: int | None = None
    environment_id: int | None = None
    cluster_id: int | None = None
    namespace: str | None = Field(None, max_length=128)
    workload: str | None = Field(None, max_length=256)
    pod: str | None = Field(None, max_length=256)
    container: str | None = Field(None, max_length=256)
    labels: dict[str, Any] | None = None
    enabled: bool | None = None


class LogSourceOut(BaseModel):
    id: int
    provider_id: int | None
    name: str
    source_type: str
    collection_mode: str
    path_pattern: str | None
    resource_id: int | None
    application_id: int | None
    environment_id: int | None
    cluster_id: int | None
    namespace: str | None
    pod: str | None
    container: str | None
    labels: dict[str, Any] | None
    enabled: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LogSearchRequest(BaseModel):
    provider_id: int | None = None
    query: str | None = None
    keyword: str | None = None
    regex: str | None = None
    start: datetime | None = None
    end: datetime | None = None
    source_type: str | None = None
    resource_id: int | None = None
    application_id: int | None = None
    environment_id: int | None = None
    cluster_id: int | None = None
    namespace: str | None = None
    pod: str | None = None
    container: str | None = None
    level: str | None = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=500)


class LogSearchResult(BaseModel):
    total: int
    items: list[dict[str, Any]]
    provider: str | None = None
    took_ms: int | None = None


class LogTailRequest(BaseModel):
    provider_id: int
    query: str | None = None
    source_id: int | None = None
    lines: int = Field(200, ge=1, le=5000)


class LogArchiveCreate(BaseModel):
    provider_id: int | None = None
    name: str = Field(..., min_length=1, max_length=128)
    scope: dict[str, Any] | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    compression: Literal["gzip", "zip", "tar.gz"] = "tar.gz"
    storage_type: Literal["oss", "cos", "minio", "nas"]
    storage_path: str | None = Field(None, max_length=1024)


class LogArchiveOut(BaseModel):
    id: int
    provider_id: int | None
    name: str
    scope: dict[str, Any] | None
    period_start: datetime | None
    period_end: datetime | None
    compression: str
    storage_type: str
    storage_path: str | None
    status: str
    error_message: str | None
    size_bytes: int | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SavedQueryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str | None = None
    query: dict[str, Any]
    is_public: bool = False


class SavedQueryOut(BaseModel):
    id: int
    name: str
    description: str | None
    query: dict[str, Any]
    is_public: bool
    created_by: int | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
