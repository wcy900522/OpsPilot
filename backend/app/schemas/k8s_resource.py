"""Kubernetes persisted resource schemas."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator


class K8sClusterCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    api_server: HttpUrl
    token: str = Field(..., min_length=1, max_length=8192)
    cluster_type: str | None = Field(None, max_length=32)
    ca_cert: str | None = None
    namespace_filter: dict[str, Any] | None = None
    environment_id: int | None = Field(None, ge=1)
    cloud_account_id: int | None = Field(None, ge=1)

    @field_validator("name", "token", "cluster_type", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class K8sClusterUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    api_server: HttpUrl | None = None
    token: str | None = Field(None, min_length=1, max_length=8192)
    cluster_type: str | None = Field(None, max_length=32)
    ca_cert: str | None = None
    namespace_filter: dict[str, Any] | None = None
    environment_id: int | None = Field(None, ge=1)
    cloud_account_id: int | None = Field(None, ge=1)
    status: str | None = Field(None, max_length=32)

    @field_validator("name", "token", "cluster_type", "status", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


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
