"""Request schemas for the live Kubernetes center APIs."""
from __future__ import annotations

from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, model_validator


class KubernetesManifestRequest(BaseModel):
    manifest: dict[str, Any] | None = None
    yaml_text: str | None = Field(None, max_length=1048576)
    namespace: str | None = Field(None, min_length=1, max_length=253)
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_payload(self) -> "KubernetesManifestRequest":
        if self.manifest is None and not self.yaml_text:
            raise ValueError("manifest或yaml_text至少提供一个")
        return self

    def parsed_manifest(self) -> dict[str, Any]:
        if self.manifest is not None:
            return self.manifest
        try:
            value = yaml.safe_load(self.yaml_text or "")
        except yaml.YAMLError as exc:
            raise ValueError(f"YAML格式错误: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError("YAML根节点必须是对象")
        return value


class KubernetesPatchRequest(BaseModel):
    patch: dict[str, Any] | None = None
    yaml_text: str | None = Field(None, max_length=1048576)
    resource_version: str | None = Field(None, max_length=128)
    dry_run: bool = False

    @model_validator(mode="after")
    def validate_payload(self) -> "KubernetesPatchRequest":
        if self.patch is None and not self.yaml_text:
            raise ValueError("patch或yaml_text至少提供一个")
        return self

    def parsed_patch(self) -> dict[str, Any]:
        if self.patch is not None:
            return self.patch
        try:
            value = yaml.safe_load(self.yaml_text or "")
        except yaml.YAMLError as exc:
            raise ValueError(f"YAML格式错误: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError("YAML根节点必须是对象")
        return value


class KubernetesDeleteRequest(BaseModel):
    uid: str | None = Field(None, max_length=128)
    propagation_policy: Literal["Foreground", "Background", "Orphan"] = "Background"
    grace_period_seconds: int | None = Field(None, ge=0, le=86400)
    dry_run: bool = False


class KubernetesScaleRequest(BaseModel):
    replicas: int = Field(..., ge=0, le=10000)


class KubernetesExportRequest(BaseModel):
    namespace: str | None = Field(None, max_length=253)
    keyword: str | None = Field(None, max_length=256)
    label_selector: str | None = Field(None, max_length=1024)
    field_selector: str | None = Field(None, max_length=1024)


class HelmReleaseInstallRequest(BaseModel):
    release_name: str = Field(..., pattern=r"^[a-z0-9](?:[-a-z0-9]*[a-z0-9])?$", max_length=53)
    namespace: str = Field(default="default", pattern=r"^[a-z0-9](?:[-a-z0-9]*[a-z0-9])?$", max_length=63)
    chart: str = Field(..., min_length=1, max_length=512)
    repository_url: str | None = Field(None, max_length=512)
    version: str | None = Field(None, max_length=128)
    values: dict[str, Any] = Field(default_factory=dict)
    values_yaml: str | None = Field(None, max_length=1048576)
    create_namespace: bool = False
    wait: bool = True
    atomic: bool = True
    timeout_seconds: int = Field(default=300, ge=30, le=1800)
    disable_openapi_validation: bool = False
    dry_run: bool = False

    @model_validator(mode="after")
    def parse_values_yaml(self):
        if self.values_yaml:
            try:
                parsed = yaml.safe_load(self.values_yaml)
            except yaml.YAMLError as exc:
                raise ValueError(f"Values YAML格式错误: {exc}") from exc
            if parsed is not None and not isinstance(parsed, dict):
                raise ValueError("Values YAML根节点必须为对象")
            self.values = parsed or {}
        return self


class HelmReleaseUpgradeRequest(BaseModel):
    chart: str = Field(..., min_length=1, max_length=512)
    repository_url: str | None = Field(None, max_length=512)
    version: str | None = Field(None, max_length=128)
    values: dict[str, Any] = Field(default_factory=dict)
    values_yaml: str | None = Field(None, max_length=1048576)
    reuse_values: bool = False
    wait: bool = True
    atomic: bool = True
    timeout_seconds: int = Field(default=300, ge=30, le=1800)
    disable_openapi_validation: bool = False
    skip_hooks: bool = False
    dry_run: bool = False

    @model_validator(mode="after")
    def parse_values_yaml(self):
        if self.values_yaml:
            try:
                parsed = yaml.safe_load(self.values_yaml)
            except yaml.YAMLError as exc:
                raise ValueError(f"Values YAML格式错误: {exc}") from exc
            if parsed is not None and not isinstance(parsed, dict):
                raise ValueError("Values YAML根节点必须为对象")
            self.values = parsed or {}
        return self


class HelmReleaseRollbackRequest(BaseModel):
    revision: int = Field(..., ge=1)
    wait: bool = True
    timeout_seconds: int = Field(default=300, ge=30, le=1800)
    dry_run: bool = False


class HelmReleaseUninstallRequest(BaseModel):
    keep_history: bool = True
    wait: bool = True
    timeout_seconds: int = Field(default=300, ge=30, le=1800)


class ArgoCDServerCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    base_url: str = Field(..., min_length=1, max_length=512)
    token: str = Field(..., min_length=1, max_length=16384)
    verify_tls: bool = True
    ca_cert: str | None = Field(None, max_length=65536)
    cluster_id: int | None = Field(None, ge=1)


class ArgoCDServerUpdateRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    base_url: str | None = Field(None, min_length=1, max_length=512)
    token: str | None = Field(None, min_length=1, max_length=16384)
    verify_tls: bool | None = None
    ca_cert: str | None = Field(None, max_length=65536)
    cluster_id: int | None = Field(None, ge=1)


class ArgoCDSyncRequest(BaseModel):
    revision: str | None = Field(None, max_length=256)
    prune: bool = False
    dry_run: bool = False
    strategy: Literal["hook", "apply"] = "hook"


class ArgoCDRefreshRequest(BaseModel):
    refresh_type: Literal["normal", "hard"] = "normal"


class ArgoCDRollbackRequest(BaseModel):
    history_id: int = Field(..., ge=0)
