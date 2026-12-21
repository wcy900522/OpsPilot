"""Kubernetes persisted resource schemas."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator


class K8sClusterCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    api_server: HttpUrl
    auth_type: str = Field("token", pattern=r"^(token|client_certificate)$")
    token: str | None = Field(None, min_length=1, max_length=16384)
    client_cert: str | None = Field(None, max_length=65536)
    client_key: str | None = Field(None, max_length=65536)
    cluster_type: str | None = Field(None, max_length=32)
    ca_cert: str | None = None
    verify_tls: bool = True
    namespace_filter: dict[str, Any] | None = None
    environment_id: int | None = Field(None, ge=1)
    cloud_account_id: int | None = Field(None, ge=1)
    discovery_enabled: bool = True
    discovery_interval_minutes: int = Field(360, ge=5, le=10080)
    discovery_timeout_seconds: int = Field(300, ge=30, le=1800)
    discovery_maintenance_start: str | None = Field(None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    discovery_maintenance_end: str | None = Field(None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    @field_validator("name", "token", "client_cert", "client_key", "cluster_type", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_credentials(self):
        if self.auth_type == "token" and not self.token:
            raise ValueError("Token认证必须提供token")
        if self.auth_type == "client_certificate" and (not self.client_cert or not self.client_key):
            raise ValueError("客户端证书认证必须同时提供证书和私钥")
        if bool(self.discovery_maintenance_start) != bool(self.discovery_maintenance_end):
            raise ValueError("自动发现维护暂停窗口必须同时设置开始和结束时间")
        if self.discovery_maintenance_start and self.discovery_maintenance_start == self.discovery_maintenance_end:
            raise ValueError("自动发现维护暂停窗口开始和结束时间不能相同")
        return self


class K8sClusterUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    api_server: HttpUrl | None = None
    token: str | None = Field(None, min_length=1, max_length=16384)
    auth_type: str | None = Field(None, pattern=r"^(token|client_certificate)$")
    client_cert: str | None = Field(None, max_length=65536)
    client_key: str | None = Field(None, max_length=65536)
    cluster_type: str | None = Field(None, max_length=32)
    ca_cert: str | None = None
    verify_tls: bool | None = None
    namespace_filter: dict[str, Any] | None = None
    environment_id: int | None = Field(None, ge=1)
    cloud_account_id: int | None = Field(None, ge=1)
    status: str | None = Field(None, max_length=32)
    discovery_enabled: bool | None = None
    discovery_interval_minutes: int | None = Field(None, ge=5, le=10080)
    discovery_timeout_seconds: int | None = Field(None, ge=30, le=1800)
    discovery_maintenance_start: str | None = Field(None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    discovery_maintenance_end: str | None = Field(None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    @field_validator("name", "token", "client_cert", "client_key", "cluster_type", "status", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @model_validator(mode="after")
    def validate_discovery_window(self):
        provided = {
            name for name in ("discovery_maintenance_start", "discovery_maintenance_end")
            if name in self.model_fields_set
        }
        if provided and provided != {"discovery_maintenance_start", "discovery_maintenance_end"}:
            raise ValueError("更新维护暂停窗口时必须同时提交开始和结束时间")
        if bool(self.discovery_maintenance_start) != bool(self.discovery_maintenance_end):
            raise ValueError("自动发现维护暂停窗口必须同时设置开始和结束时间")
        if self.discovery_maintenance_start and self.discovery_maintenance_start == self.discovery_maintenance_end:
            raise ValueError("自动发现维护暂停窗口开始和结束时间不能相同")
        return self


class K8sKubeconfigImport(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    kubeconfig: str = Field(..., min_length=1, max_length=1_048_576)
    context: str | None = Field(None, max_length=253)
    cluster_type: str | None = Field(None, max_length=32)
    verify_tls: bool = True
    environment_id: int | None = Field(None, ge=1)
    cloud_account_id: int | None = Field(None, ge=1)

    @field_validator("name", "context", "cluster_type", mode="before")
    @classmethod
    def strip_import_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class K8sClusterSync(BaseModel):
    status: str = Field("unknown", min_length=1, max_length=32)

    @field_validator("status", mode="before")
    @classmethod
    def strip_status(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class K8sNamespaceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128, pattern=r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$")
    labels: dict[str, str] | str | None = None
    status: str | None = Field("Active", max_length=32)
    raw_data: dict[str, Any] | None = None


class K8sDeploymentCreate(BaseModel):
    namespace: str = Field("default", min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=128)
    image: str | None = Field(None, max_length=255)
    replicas: int | None = Field(None, ge=0)
    ready_replicas: int | None = Field(None, ge=0)
    status: str | None = Field(None, max_length=32)
    raw_data: dict[str, Any] | None = None

    @field_validator("namespace", "name", "image", "status", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class K8sDeploymentUpdate(BaseModel):
    namespace: str | None = Field(None, min_length=1, max_length=128)
    name: str | None = Field(None, min_length=1, max_length=128)
    image: str | None = Field(None, max_length=255)
    replicas: int | None = Field(None, ge=0)
    ready_replicas: int | None = Field(None, ge=0)
    status: str | None = Field(None, max_length=32)
    raw_data: dict[str, Any] | None = None

    @field_validator("namespace", "name", "image", "status", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class K8sServiceCreate(BaseModel):
    namespace: str = Field("default", min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=128)
    service_type: Optional[str] = Field(None, max_length=64)
    cluster_ip: Optional[str] = Field(None, max_length=128)
    external_ip: Optional[str] = Field(None, max_length=256)
    ports: Optional[list[dict[str, Any]]] = None
    selector: Optional[dict[str, Any]] = None
    status: Optional[str] = Field(None, max_length=32)
    raw_data: Optional[dict[str, Any]] = None

    @field_validator("namespace", "name", "service_type", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class K8sIngressCreate(BaseModel):
    namespace: str = Field("default", min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=128)
    ingress_class: Optional[str] = Field(None, max_length=128)
    hosts: Optional[list[str]] = None
    paths: Optional[list[dict[str, Any]]] = None
    address: Optional[str] = Field(None, max_length=256)
    tls: Optional[dict[str, Any]] = None
    status: Optional[str] = Field(None, max_length=32)
    raw_data: Optional[dict[str, Any]] = None

    @field_validator("namespace", "name", "ingress_class", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class HelmReleaseCreate(BaseModel):
    cluster_id: int = Field(..., ge=1)
    namespace: str = Field("default", min_length=1, max_length=128)
    release_name: str = Field(..., min_length=1, max_length=128)
    chart_name: str | None = Field(None, max_length=128)
    chart_version: str | None = Field(None, max_length=64)
    values: dict[str, Any] | None = None
    raw_data: dict[str, Any] | None = None


class ClusterHelmInstall(BaseModel):
    namespace: str = Field("default", min_length=1, max_length=128)
    name: str | None = Field(None, max_length=128)
    release_name: str | None = Field(None, max_length=128)
    chart: str | None = Field(None, max_length=128)
    chart_name: str | None = Field(None, max_length=128)
    version: str | None = Field(None, max_length=64)
    chart_version: str | None = Field(None, max_length=64)
    values: dict[str, Any] | str | None = None
    raw_data: dict[str, Any] | None = None


class ArgoCDApplicationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    repo_url: str | None = Field(None, max_length=512)
    repoUrl: str | None = Field(None, max_length=512)
    target_revision: str | None = Field("HEAD", max_length=128)
    sync_policy: dict[str, Any] | None = None
    path: str | None = Field(None, max_length=512)
    destination: str | None = Field(None, max_length=512)
    cluster_id: int | None = Field(None, ge=1)
    raw_data: dict[str, Any] | None = None
