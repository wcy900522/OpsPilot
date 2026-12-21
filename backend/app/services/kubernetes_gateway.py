"""Live, multi-cluster Kubernetes API gateway.

Kubernetes is the source of truth for every object returned by this module.
PostgreSQL is used only to resolve encrypted cluster connection settings.
"""
from __future__ import annotations

import copy
import asyncio
import base64
import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, AsyncIterator
from urllib.parse import quote

import httpx
import yaml

from app.core.exceptions import AppException
from app.core.config import settings
from app.models.k8s import K8sCluster
from app.services.k8s_service import K8sService


@dataclass(frozen=True)
class KubernetesResourceDefinition:
    key: str
    kind: str
    api_version: str
    collection_path: str
    namespaced: bool

    def collection(self, namespace: str | None = None) -> str:
        if not namespace or not self.namespaced:
            return self.collection_path
        suffix = self.collection_path.rsplit("/", 1)[-1]
        if self.collection_path.startswith("/api/v1/"):
            return f"/api/v1/namespaces/{_segment(namespace)}/{suffix}"
        prefix = self.collection_path.rsplit("/", 1)[0]
        return f"{prefix}/namespaces/{_segment(namespace)}/{suffix}"

    def item(self, name: str, namespace: str | None = None) -> str:
        if self.namespaced and not namespace:
            raise AppException("namespace参数不能为空", status_code=422)
        return f"{self.collection(namespace)}/{_segment(name)}"


RESOURCE_DEFINITIONS: dict[str, KubernetesResourceDefinition] = {
    "nodes": KubernetesResourceDefinition("nodes", "Node", "v1", "/api/v1/nodes", False),
    "namespaces": KubernetesResourceDefinition("namespaces", "Namespace", "v1", "/api/v1/namespaces", False),
    "pods": KubernetesResourceDefinition("pods", "Pod", "v1", "/api/v1/pods", True),
    "services": KubernetesResourceDefinition("services", "Service", "v1", "/api/v1/services", True),
    "endpoints": KubernetesResourceDefinition("endpoints", "Endpoints", "v1", "/api/v1/endpoints", True),
    "configmaps": KubernetesResourceDefinition("configmaps", "ConfigMap", "v1", "/api/v1/configmaps", True),
    "secrets": KubernetesResourceDefinition("secrets", "Secret", "v1", "/api/v1/secrets", True),
    "persistentvolumes": KubernetesResourceDefinition("persistentvolumes", "PersistentVolume", "v1", "/api/v1/persistentvolumes", False),
    "persistentvolumeclaims": KubernetesResourceDefinition("persistentvolumeclaims", "PersistentVolumeClaim", "v1", "/api/v1/persistentvolumeclaims", True),
    "events": KubernetesResourceDefinition("events", "Event", "v1", "/api/v1/events", True),
    "deployments": KubernetesResourceDefinition("deployments", "Deployment", "apps/v1", "/apis/apps/v1/deployments", True),
    "statefulsets": KubernetesResourceDefinition("statefulsets", "StatefulSet", "apps/v1", "/apis/apps/v1/statefulsets", True),
    "daemonsets": KubernetesResourceDefinition("daemonsets", "DaemonSet", "apps/v1", "/apis/apps/v1/daemonsets", True),
    "replicasets": KubernetesResourceDefinition("replicasets", "ReplicaSet", "apps/v1", "/apis/apps/v1/replicasets", True),
    "jobs": KubernetesResourceDefinition("jobs", "Job", "batch/v1", "/apis/batch/v1/jobs", True),
    "cronjobs": KubernetesResourceDefinition("cronjobs", "CronJob", "batch/v1", "/apis/batch/v1/cronjobs", True),
    "ingresses": KubernetesResourceDefinition("ingresses", "Ingress", "networking.k8s.io/v1", "/apis/networking.k8s.io/v1/ingresses", True),
    "networkpolicies": KubernetesResourceDefinition("networkpolicies", "NetworkPolicy", "networking.k8s.io/v1", "/apis/networking.k8s.io/v1/networkpolicies", True),
    "endpointslices": KubernetesResourceDefinition("endpointslices", "EndpointSlice", "discovery.k8s.io/v1", "/apis/discovery.k8s.io/v1/endpointslices", True),
    "storageclasses": KubernetesResourceDefinition("storageclasses", "StorageClass", "storage.k8s.io/v1", "/apis/storage.k8s.io/v1/storageclasses", False),
    "argocdapplications": KubernetesResourceDefinition("argocdapplications", "Application", "argoproj.io/v1alpha1", "/apis/argoproj.io/v1alpha1/applications", True),
}

WORKLOAD_KEYS = {
    "pods",
    "deployments",
    "statefulsets",
    "daemonsets",
    "replicasets",
    "jobs",
    "cronjobs",
}

_RETRYABLE_READ_METHODS = {"GET", "HEAD", "OPTIONS"}
_K8S_READ_RETRY_ATTEMPTS = 3
_K8S_READ_RETRY_DELAY_SECONDS = 0.2
_K8S_CIRCUIT_FAILURE_THRESHOLD = 3
_K8S_CIRCUIT_COOLDOWN_SECONDS = 30.0


class _KubernetesReadCircuitBreaker:
    """Process-local availability guard keyed by Kubernetes API origin."""

    def __init__(self) -> None:
        self._states: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            failures, opened_at = self._states.get(key, (0, 0.0))
            if failures < _K8S_CIRCUIT_FAILURE_THRESHOLD:
                return True
            if now - opened_at >= _K8S_CIRCUIT_COOLDOWN_SECONDS:
                self._states.pop(key, None)
                return True
            return False

    def success(self, key: str) -> None:
        with self._lock:
            self._states.pop(key, None)

    def failure(self, key: str) -> None:
        with self._lock:
            failures, _ = self._states.get(key, (0, 0.0))
            self._states[key] = (failures + 1, time.monotonic())

    def reset(self) -> None:
        with self._lock:
            self._states.clear()


_kubernetes_read_circuit = _KubernetesReadCircuitBreaker()


def _segment(value: str) -> str:
    value = (value or "").strip()
    if not value or value in {".", ".."} or "/" in value:
        raise AppException("Kubernetes资源名称不合法", status_code=422)
    return quote(value, safe="-._~")


def _age_seconds(value: str | None) -> int | None:
    if not value:
        return None
    try:
        created = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return max(0, int((datetime.now(timezone.utc) - created).total_seconds()))
    except (TypeError, ValueError):
        return None


_RFC3339_TIMESTAMP = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})$"
)


def _validated_log_since_time(value: str | None) -> str | None:
    """Validate a Kubernetes log cursor without losing nanosecond precision."""
    if value is None:
        return None
    candidate = value.strip()
    if not _RFC3339_TIMESTAMP.fullmatch(candidate):
        raise AppException("日志续传时间戳格式不合法", status_code=422)
    try:
        parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppException("日志续传时间戳格式不合法", status_code=422) from exc
    if parsed.tzinfo is None:
        raise AppException("日志续传时间戳必须包含时区", status_code=422)
    return candidate


def _quantity_to_bytes(value: str | None) -> int | None:
    if not value:
        return None
    units = {
        "Ki": 1024,
        "Mi": 1024**2,
        "Gi": 1024**3,
        "Ti": 1024**4,
        "K": 1000,
        "M": 1000**2,
        "G": 1000**3,
        "T": 1000**4,
    }
    for suffix, multiplier in units.items():
        if value.endswith(suffix):
            try:
                return int(float(value[: -len(suffix)]) * multiplier)
            except ValueError:
                return None
    try:
        return int(value)
    except ValueError:
        return None


def _quantity_to_cpu_millicores(value: str | None) -> float | None:
    if not value:
        return None
    units = {"n": 0.000001, "u": 0.001, "m": 1.0}
    for suffix, multiplier in units.items():
        if value.endswith(suffix):
            try:
                return float(value[: -len(suffix)]) * multiplier
            except ValueError:
                return None
    try:
        return float(value) * 1000
    except ValueError:
        return None


def _ready_condition(conditions: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((item for item in conditions if item.get("type") == "Ready"), None)


def _selector_expression(selector: dict[str, Any] | None) -> str | None:
    if not selector:
        return None
    # Service selectors are plain maps; workload selectors use matchLabels and
    # matchExpressions. Values originate from Kubernetes objects, not users.
    if "matchLabels" not in selector and "matchExpressions" not in selector:
        return ",".join(f"{key}={value}" for key, value in sorted(selector.items())) or None
    parts = [f"{key}={value}" for key, value in sorted((selector.get("matchLabels") or {}).items())]
    for expression in selector.get("matchExpressions") or []:
        key = expression.get("key")
        operator = expression.get("operator")
        values = expression.get("values") or []
        if not key:
            continue
        if operator == "In":
            parts.append(f"{key} in ({','.join(values)})")
        elif operator == "NotIn":
            parts.append(f"{key} notin ({','.join(values)})")
        elif operator == "Exists":
            parts.append(key)
        elif operator == "DoesNotExist":
            parts.append(f"!{key}")
    return ",".join(parts) or None


def _owned_by(summary: dict[str, Any], owner_uids: set[str]) -> bool:
    return any(reference.get("uid") in owner_uids for reference in summary.get("owner_references") or [])


def _pod_references_config(pod: dict[str, Any], resource_key: str, name: str) -> bool:
    """Check Pod references without returning any referenced Secret data."""
    spec = pod.get("spec") or {}
    for volume in spec.get("volumes") or []:
        if resource_key == "configmaps" and (volume.get("configMap") or {}).get("name") == name:
            return True
        if resource_key == "secrets" and (volume.get("secret") or {}).get("secretName") == name:
            return True
        for source in ((volume.get("projected") or {}).get("sources") or []):
            if resource_key == "configmaps" and (source.get("configMap") or {}).get("name") == name:
                return True
            if resource_key == "secrets" and (source.get("secret") or {}).get("name") == name:
                return True
    if resource_key == "secrets" and any(
        item.get("name") == name for item in spec.get("imagePullSecrets") or []
    ):
        return True
    containers = (
        (spec.get("containers") or [])
        + (spec.get("initContainers") or [])
        + (spec.get("ephemeralContainers") or [])
    )
    reference_key = "configMapRef" if resource_key == "configmaps" else "secretRef"
    value_key = "configMapKeyRef" if resource_key == "configmaps" else "secretKeyRef"
    for container in containers:
        if any((entry.get(reference_key) or {}).get("name") == name for entry in container.get("envFrom") or []):
            return True
        if any(
            (((entry.get("valueFrom") or {}).get(value_key) or {}).get("name") == name)
            for entry in container.get("env") or []
        ):
            return True
    return False


def sanitize_manifest(resource: dict[str, Any], *, reveal_secret: bool = False) -> dict[str, Any]:
    """Return a UI-safe Kubernetes object without mutating the source payload."""
    result = copy.deepcopy(resource)
    metadata = result.get("metadata") or {}
    metadata.pop("managedFields", None)
    if result.get("kind") == "Secret" and not reveal_secret:
        result.pop("data", None)
        result.pop("stringData", None)
        result["dataKeys"] = sorted((resource.get("data") or {}).keys())
    return result


def summarize_resource(resource_key: str, item: dict[str, Any]) -> dict[str, Any]:
    metadata = item.get("metadata") or {}
    spec = item.get("spec") or {}
    status = item.get("status") or {}
    created_at = metadata.get("creationTimestamp")
    summary: dict[str, Any] = {
        "uid": metadata.get("uid"),
        "resource_version": metadata.get("resourceVersion"),
        "api_version": item.get("apiVersion"),
        "kind": item.get("kind"),
        "name": metadata.get("name"),
        "namespace": metadata.get("namespace"),
        "labels": metadata.get("labels") or {},
        "annotations": metadata.get("annotations") or {},
        "owner_references": metadata.get("ownerReferences") or [],
        "created_at": created_at,
        "age_seconds": _age_seconds(created_at),
        "status": status.get("phase") or "Active",
    }

    if resource_key == "nodes":
        ready = _ready_condition(status.get("conditions") or [])
        capacity = status.get("capacity") or {}
        allocatable = status.get("allocatable") or {}
        node_info = status.get("nodeInfo") or {}
        addresses = {entry.get("type"): entry.get("address") for entry in status.get("addresses") or []}
        summary.update({
            "ready": bool(ready and ready.get("status") == "True"),
            "status": "Ready" if ready and ready.get("status") == "True" else "NotReady",
            "cpu": capacity.get("cpu"),
            "memory": capacity.get("memory"),
            "memory_bytes": _quantity_to_bytes(capacity.get("memory")),
            "allocatable": allocatable,
            "allocatable_cpu_millicores": _quantity_to_cpu_millicores(allocatable.get("cpu")),
            "allocatable_memory_bytes": _quantity_to_bytes(allocatable.get("memory")),
            "kubelet_version": node_info.get("kubeletVersion"),
            "container_runtime": node_info.get("containerRuntimeVersion"),
            "os_image": node_info.get("osImage"),
            "kernel_version": node_info.get("kernelVersion"),
            "architecture": node_info.get("architecture"),
            "internal_ip": addresses.get("InternalIP"),
        })
    elif resource_key == "namespaces":
        summary["status"] = status.get("phase") or "Unknown"
    elif resource_key == "pods":
        container_statuses = status.get("containerStatuses") or []
        summary.update({
            "status": status.get("phase") or "Unknown",
            "node": spec.get("nodeName"),
            "pod_ip": status.get("podIP"),
            "host_ip": status.get("hostIP"),
            "qos_class": status.get("qosClass"),
            "restarts": sum(int(entry.get("restartCount") or 0) for entry in container_statuses),
            "ready": sum(1 for entry in container_statuses if entry.get("ready")),
            "containers": len(spec.get("containers") or []),
            "images": [entry.get("image") for entry in spec.get("containers") or []],
        })
    elif resource_key in {"deployments", "statefulsets", "replicasets"}:
        summary.update({
            "replicas": spec.get("replicas", 0),
            "ready_replicas": status.get("readyReplicas", 0),
            "available_replicas": status.get("availableReplicas", 0),
            "updated_replicas": status.get("updatedReplicas", 0),
            "strategy": (spec.get("strategy") or {}).get("type"),
            "images": [
                container.get("image")
                for container in (((spec.get("template") or {}).get("spec") or {}).get("containers") or [])
            ],
        })
        summary["status"] = "Ready" if summary["ready_replicas"] == summary["replicas"] else "Progressing"
    elif resource_key == "daemonsets":
        summary.update({
            "desired": status.get("desiredNumberScheduled", 0),
            "ready": status.get("numberReady", 0),
            "available": status.get("numberAvailable", 0),
            "updated": status.get("updatedNumberScheduled", 0),
        })
        summary["status"] = "Ready" if summary["ready"] == summary["desired"] else "Progressing"
    elif resource_key == "jobs":
        summary.update({
            "completions": spec.get("completions"),
            "succeeded": status.get("succeeded", 0),
            "failed": status.get("failed", 0),
            "active": status.get("active", 0),
        })
        summary["status"] = "Failed" if summary["failed"] else ("Complete" if summary["succeeded"] else "Running")
    elif resource_key == "cronjobs":
        summary.update({
            "schedule": spec.get("schedule"),
            "suspend": spec.get("suspend", False),
            "last_schedule_time": status.get("lastScheduleTime"),
            "active": len(status.get("active") or []),
        })
        summary["status"] = "Suspended" if summary["suspend"] else "Active"
    elif resource_key == "services":
        ports = spec.get("ports") or []
        ingress = ((status.get("loadBalancer") or {}).get("ingress") or [])
        summary.update({
            "type": spec.get("type"),
            "cluster_ip": spec.get("clusterIP"),
            "external_ips": spec.get("externalIPs") or [entry.get("ip") or entry.get("hostname") for entry in ingress],
            "ports": ports,
            "selector": spec.get("selector") or {},
        })
    elif resource_key in {"endpoints", "endpointslices"}:
        addresses = []
        for subset in item.get("subsets") or []:
            addresses.extend(entry.get("ip") for entry in subset.get("addresses") or [] if entry.get("ip"))
        for endpoint in item.get("endpoints") or []:
            addresses.extend(endpoint.get("addresses") or [])
        summary.update({"addresses": addresses, "ports": item.get("ports") or []})
    elif resource_key == "ingresses":
        rules = spec.get("rules") or []
        summary.update({
            "class": spec.get("ingressClassName"),
            "hosts": [rule.get("host") for rule in rules if rule.get("host")],
            "paths": [
                path.get("path")
                for rule in rules
                for path in ((rule.get("http") or {}).get("paths") or [])
            ],
            "address": ",".join(
                entry.get("ip") or entry.get("hostname") or ""
                for entry in ((status.get("loadBalancer") or {}).get("ingress") or [])
            ).strip(","),
        })
    elif resource_key == "networkpolicies":
        summary.update({"policy_types": spec.get("policyTypes") or [], "pod_selector": spec.get("podSelector") or {}})
    elif resource_key == "persistentvolumes":
        claim = spec.get("claimRef") or {}
        summary.update({
            "capacity": (spec.get("capacity") or {}).get("storage"),
            "access_modes": spec.get("accessModes") or [],
            "reclaim_policy": spec.get("persistentVolumeReclaimPolicy"),
            "storage_class": spec.get("storageClassName"),
            "claim": f"{claim.get('namespace')}/{claim.get('name')}" if claim.get("name") else None,
            "status": status.get("phase") or "Unknown",
        })
    elif resource_key == "persistentvolumeclaims":
        summary.update({
            "volume": spec.get("volumeName"),
            "capacity": (status.get("capacity") or {}).get("storage"),
            "access_modes": status.get("accessModes") or spec.get("accessModes") or [],
            "storage_class": spec.get("storageClassName"),
            "status": status.get("phase") or "Unknown",
        })
    elif resource_key == "storageclasses":
        summary.update({
            "provisioner": item.get("provisioner"),
            "reclaim_policy": item.get("reclaimPolicy"),
            "volume_binding_mode": item.get("volumeBindingMode"),
            "allow_expansion": item.get("allowVolumeExpansion", False),
            "default": metadata.get("annotations", {}).get("storageclass.kubernetes.io/is-default-class") == "true",
        })
    elif resource_key == "configmaps":
        summary["data_keys"] = sorted((item.get("data") or {}).keys())
    elif resource_key == "secrets":
        summary.update({"type": item.get("type"), "data_keys": sorted((item.get("data") or {}).keys())})
    elif resource_key == "events":
        involved = item.get("involvedObject") or item.get("regarding") or {}
        source = item.get("source") or item.get("deprecatedSource") or {}
        series = item.get("series") or {}
        summary.update({
            "status": item.get("type") or "Normal",
            "type": item.get("type"),
            "reason": item.get("reason"),
            "message": item.get("message") or item.get("note"),
            "object": f"{involved.get('kind', '')}/{involved.get('name', '')}".strip("/"),
            "count": item.get("count") or series.get("count") or 1,
            "event_time": (
                item.get("eventTime")
                or series.get("lastObservedTime")
                or item.get("lastTimestamp")
                or item.get("firstTimestamp")
                or created_at
            ),
            "first_event_time": item.get("firstTimestamp") or item.get("eventTime") or created_at,
            "regarding_api_version": involved.get("apiVersion"),
            "regarding_kind": involved.get("kind"),
            "regarding_namespace": involved.get("namespace"),
            "regarding_name": involved.get("name"),
            "regarding_uid": involved.get("uid"),
            "source_component": source.get("component"),
            "source_host": source.get("host"),
            "reporting_controller": item.get("reportingController"),
            "reporting_instance": item.get("reportingInstance"),
        })
    elif resource_key == "argocdapplications":
        sync = status.get("sync") or {}
        health = status.get("health") or {}
        source = spec.get("source") or {}
        destination = spec.get("destination") or {}
        summary.update({
            "status": health.get("status") or "Unknown",
            "health_status": health.get("status"),
            "sync_status": sync.get("status"),
            "revision": sync.get("revision"),
            "repo_url": source.get("repoURL"),
            "target_revision": source.get("targetRevision"),
            "destination": destination.get("server") or destination.get("name"),
            "destination_namespace": destination.get("namespace"),
        })
    return summary


class KubernetesGateway:
    """A short-lived, cluster-scoped client with a stable service contract."""

    SEARCH_CURSOR_PREFIX = "opspilot-search."
    MAX_GLOBAL_SEARCH_ITEMS = 50_000
    MAX_GLOBAL_SEARCH_PAGES = 100

    def __init__(self, cluster: K8sCluster, *, timeout: float | None = None) -> None:
        self.cluster = cluster
        self.base_url = cluster.api_server.rstrip("/")
        try:
            headers = K8sService._k8s_headers(cluster)
        except AppException as exc:
            if exc.status_code != 401:
                raise
            raise AppException(
                exc.message,
                status_code=502,
                code=exc.code,
                details={"upstream_status": 401},
            ) from exc
        request_timeout = timeout if timeout is not None else settings.kubernetes_api_timeout_seconds
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(request_timeout, connect=min(10.0, request_timeout)),
            verify=K8sService._k8s_verify(cluster),
            headers=headers,
        )

    async def __aenter__(self) -> "KubernetesGateway":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.client.aclose()

    @staticmethod
    def definition(resource_key: str) -> KubernetesResourceDefinition:
        definition = RESOURCE_DEFINITIONS.get(resource_key.lower())
        if not definition:
            raise AppException("不支持的Kubernetes资源类型", status_code=404)
        return definition

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        normalized_method = method.upper()
        is_safe_read = normalized_method in _RETRYABLE_READ_METHODS
        if is_safe_read and not _kubernetes_read_circuit.allow(self.base_url):
            raise AppException(
                "Kubernetes API暂时不可用，请稍后重试",
                status_code=503,
                code="k8s_circuit_open",
            )
        attempts = _K8S_READ_RETRY_ATTEMPTS if is_safe_read else 1
        request_params = {key: value for key, value in (params or {}).items() if value not in (None, "")}
        last_transport_error: httpx.TransportError | None = None
        last_response: httpx.Response | None = None
        for attempt in range(attempts):
            try:
                response = await self.client.request(
                    normalized_method,
                    f"{self.base_url}{path}",
                    params=request_params,
                    json=json_body,
                    headers=headers,
                )
            except httpx.TransportError as exc:
                last_transport_error = exc
            else:
                # Client errors are a reachable upstream response and must not
                # be retried. Only safe reads retry transient server failures.
                if response.status_code < 500:
                    if is_safe_read:
                        _kubernetes_read_circuit.success(self.base_url)
                    self._raise_for_status(response)
                    return response
                last_response = response
            if attempt + 1 < attempts:
                await asyncio.sleep(_K8S_READ_RETRY_DELAY_SECONDS * (attempt + 1))

        if is_safe_read:
            _kubernetes_read_circuit.failure(self.base_url)
        if last_response is not None:
            self._raise_for_status(last_response)
        if isinstance(last_transport_error, httpx.TimeoutException):
            raise AppException("Kubernetes API请求超时", status_code=504) from last_transport_error
        if isinstance(last_transport_error, httpx.ConnectError):
            raise AppException(f"无法连接Kubernetes API: {last_transport_error}", status_code=502) from last_transport_error
        assert last_transport_error is not None
        raise AppException("Kubernetes API连接异常", status_code=502) from last_transport_error

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.is_success:
            return
        try:
            upstream = response.json()
            message = upstream.get("message") or response.reason_phrase
        except (ValueError, AttributeError):
            message = response.reason_phrase
        status = response.status_code
        if status == 401:
            raise AppException(
                "Kubernetes集群凭据无效或已过期，请更新集群Token",
                status_code=502,
                code="k8s_credential_invalid",
                details={"upstream_status": 401},
            )
        if status == 403:
            raise AppException(
                f"Kubernetes RBAC权限不足: {message}",
                status_code=403,
                code="k8s_forbidden",
            )
        mapped = {404: 404, 409: 409, 410: 409, 422: 422, 429: 503}.get(status, 502)
        raise AppException(
            f"Kubernetes API请求失败: {message}",
            status_code=mapped,
            code="k8s_upstream_error",
            details={"upstream_status": status},
        )

    async def version(self) -> str | None:
        payload = (await self.request("GET", "/version")).json()
        return payload.get("gitVersion") or payload.get("major")

    async def list_resources(
        self,
        resource_key: str,
        *,
        namespace: str | None = None,
        limit: int = 100,
        continue_token: str | None = None,
        label_selector: str | None = None,
        field_selector: str | None = None,
        keyword: str | None = None,
        status: str | None = None,
        sort_by: str | None = None,
        sort_order: str = "asc",
    ) -> dict[str, Any]:
        definition = self.definition(resource_key)
        normalized_keyword = (keyword or "").strip()
        normalized_status = (status or "").strip()
        if normalized_keyword or normalized_status or sort_by:
            return await self._search_resources(
                definition,
                namespace=namespace,
                limit=limit,
                continue_token=continue_token,
                keyword=normalized_keyword,
                status=normalized_status,
                sort_by=sort_by,
                sort_order=sort_order,
                label_selector=label_selector,
                field_selector=field_selector,
            )
        if continue_token and continue_token.startswith(self.SEARCH_CURSOR_PREFIX):
            raise AppException("搜索游标不能用于普通资源列表", status_code=422)
        response = await self.request(
            "GET",
            definition.collection(namespace),
            params={
                "limit": limit,
                "continue": continue_token,
                "labelSelector": label_selector,
                "fieldSelector": field_selector,
            },
        )
        payload = response.json()
        items = [summarize_resource(resource_key, item) for item in payload.get("items") or []]
        metadata = payload.get("metadata") or {}
        return {
            "items": items,
            "continue_token": metadata.get("continue") or None,
            "resource_version": metadata.get("resourceVersion"),
            "remaining_item_count": metadata.get("remainingItemCount"),
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "source": "live",
            "stale": False,
        }

    @classmethod
    def _search_cursor_scope(
        cls,
        definition: KubernetesResourceDefinition,
        namespace: str | None,
        keyword: str,
        label_selector: str | None,
        field_selector: str | None,
        status: str | None = None,
        sort_by: str | None = None,
        sort_order: str = "asc",
    ) -> str:
        value = "\0".join((
            definition.key,
            namespace or "",
            keyword.casefold(),
            label_selector or "",
            field_selector or "",
            (status or "").casefold(),
            sort_by or "",
            sort_order,
        ))
        return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]

    @classmethod
    def _encode_search_cursor(cls, offset: int, scope: str) -> str:
        payload = json.dumps({"offset": offset, "scope": scope}, separators=(",", ":")).encode()
        encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
        return f"{cls.SEARCH_CURSOR_PREFIX}{encoded}"

    @classmethod
    def _decode_search_cursor(cls, value: str | None, scope: str) -> int:
        if not value:
            return 0
        if not value.startswith(cls.SEARCH_CURSOR_PREFIX):
            raise AppException("关键字搜索必须使用搜索结果游标", status_code=422)
        encoded = value.removeprefix(cls.SEARCH_CURSOR_PREFIX)
        try:
            payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
            offset = int(payload["offset"])
        except (ValueError, TypeError, KeyError, AttributeError, json.JSONDecodeError) as exc:
            raise AppException("搜索游标无效", status_code=422) from exc
        if payload.get("scope") != scope or offset < 0 or offset > cls.MAX_GLOBAL_SEARCH_ITEMS:
            raise AppException("搜索游标与当前查询条件不匹配", status_code=422)
        return offset

    async def _search_resources(
        self,
        definition: KubernetesResourceDefinition,
        *,
        namespace: str | None,
        limit: int,
        continue_token: str | None,
        keyword: str,
        status: str,
        sort_by: str | None,
        sort_order: str,
        label_selector: str | None,
        field_selector: str | None,
    ) -> dict[str, Any]:
        """Filter and sort summaries across every upstream page, then paginate."""
        scope = self._search_cursor_scope(
            definition,
            namespace,
            keyword,
            label_selector,
            field_selector,
            status,
            sort_by,
            sort_order,
        )
        offset = self._decode_search_cursor(continue_token, scope)
        normalized = keyword.casefold()
        normalized_status = status.casefold()
        matches: list[dict[str, Any]] = []
        upstream_cursor: str | None = None
        resource_version: str | None = None
        pages = 0
        scanned = 0
        while True:
            response = await self.request(
                "GET",
                definition.collection(namespace),
                params={
                    "limit": 500,
                    "continue": upstream_cursor,
                    "labelSelector": label_selector,
                    "fieldSelector": field_selector,
                },
            )
            payload = response.json()
            metadata = payload.get("metadata") or {}
            resource_version = metadata.get("resourceVersion") or resource_version
            raw_items = payload.get("items") or []
            scanned += len(raw_items)
            if scanned > self.MAX_GLOBAL_SEARCH_ITEMS:
                raise AppException(
                    "全局搜索扫描资源超过50000项，请增加Namespace、Label或Field筛选条件",
                    status_code=413,
                    code="k8s_search_scope_too_large",
                )
            for raw in raw_items:
                item = summarize_resource(definition.key, raw)
                keyword_matches = not normalized or (
                    normalized in (item.get("name") or "").casefold()
                    or normalized in (item.get("namespace") or "").casefold()
                )
                status_matches = (
                    not normalized_status
                    or normalized_status == str(item.get("status") or "").casefold()
                )
                if keyword_matches and status_matches:
                    matches.append(item)
            upstream_cursor = metadata.get("continue") or None
            pages += 1
            if not upstream_cursor:
                break
            if pages >= self.MAX_GLOBAL_SEARCH_PAGES:
                raise AppException(
                    "全局搜索分页超过100页，请增加筛选条件",
                    status_code=413,
                    code="k8s_search_scope_too_large",
                )

        if sort_by:
            populated = [item for item in matches if item.get(sort_by) is not None]
            missing = [item for item in matches if item.get(sort_by) is None]

            def sort_value(item: dict[str, Any]):
                value = item.get(sort_by)
                if isinstance(value, (int, float, bool)):
                    return (0, float(value))
                return (1, str(value).casefold())

            populated.sort(key=sort_value, reverse=sort_order == "desc")
            matches = populated + missing

        page = matches[offset: offset + limit]
        next_offset = offset + len(page)
        return {
            "items": page,
            "continue_token": (
                self._encode_search_cursor(next_offset, scope)
                if next_offset < len(matches) else None
            ),
            "resource_version": resource_version,
            "remaining_item_count": max(0, len(matches) - next_offset),
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "source": "live",
            "stale": False,
            "search": {
                "global": True,
                "scanned_items": scanned,
                "matched_items": len(matches),
                "pages": pages,
            },
        }

    async def iter_resource_pages(
        self,
        resource_key: str,
        *,
        namespace: str | None = None,
        keyword: str | None = None,
        label_selector: str | None = None,
        field_selector: str | None = None,
        page_size: int = 500,
        max_items: int = 200_000,
        max_pages: int = 1000,
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield every matching live resource page with bounded traversal.

        This is intended for background exports and avoids repeatedly scanning
        all upstream pages for each application-level search cursor.
        """
        definition = self.definition(resource_key)
        normalized = (keyword or "").strip().casefold()
        cursor: str | None = None
        scanned = 0
        matched = 0
        pages = 0
        while True:
            response = await self.request(
                "GET",
                definition.collection(namespace),
                params={
                    "limit": max(1, min(page_size, 500)),
                    "continue": cursor,
                    "labelSelector": label_selector,
                    "fieldSelector": field_selector,
                },
            )
            payload = response.json()
            metadata = payload.get("metadata") or {}
            raw_items = payload.get("items") or []
            scanned += len(raw_items)
            pages += 1
            if scanned > max_items or pages > max_pages:
                raise AppException(
                    "导出扫描范围超过安全上限，请增加Namespace、Label或Field筛选条件",
                    status_code=413,
                    code="k8s_export_scope_too_large",
                )
            items = [summarize_resource(resource_key, item) for item in raw_items]
            if normalized:
                items = [
                    item for item in items
                    if normalized in (item.get("name") or "").casefold()
                    or normalized in (item.get("namespace") or "").casefold()
                ]
            matched += len(items)
            yield {
                "items": items,
                "page": pages,
                "scanned_items": scanned,
                "matched_items": matched,
                "resource_version": metadata.get("resourceVersion"),
            }
            cursor = metadata.get("continue") or None
            if not cursor:
                break

    async def watch_resources(
        self,
        resource_key: str,
        *,
        namespace: str | None = None,
        resource_version: str | None = None,
        label_selector: str | None = None,
        field_selector: str | None = None,
        timeout_seconds: int = 290,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream sanitized Kubernetes Watch events from a known list version."""
        definition = self.definition(resource_key)
        params = {
            "watch": "true",
            "allowWatchBookmarks": "true",
            "resourceVersion": resource_version or "0",
            "timeoutSeconds": max(30, min(timeout_seconds, 300)),
            "labelSelector": label_selector,
            "fieldSelector": field_selector,
        }
        try:
            async with self.client.stream(
                "GET",
                f"{self.base_url}{definition.collection(namespace)}",
                params={key: value for key, value in params.items() if value not in (None, "")},
                timeout=httpx.Timeout(timeout_seconds + 15, connect=10.0),
            ) as response:
                # Streaming responses are not buffered by httpx. Error bodies
                # must be consumed before the shared status mapper can parse
                # the Kubernetes Status object.
                if not response.is_success:
                    await response.aread()
                self._raise_for_status(response)
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except (ValueError, TypeError):
                        continue
                    event_type = str(event.get("type") or "ERROR").upper()
                    resource = event.get("object") or {}
                    metadata = resource.get("metadata") or {}
                    if event_type == "BOOKMARK":
                        yield {"type": "BOOKMARK", "resource_version": metadata.get("resourceVersion")}
                    elif event_type == "ERROR":
                        yield {
                            "type": "ERROR",
                            "code": resource.get("code"),
                            "message": resource.get("message") or "Kubernetes Watch错误",
                            "resource_version": metadata.get("resourceVersion"),
                        }
                    else:
                        yield {
                            "type": event_type,
                            "resource": summarize_resource(resource_key, resource),
                            "resource_version": metadata.get("resourceVersion"),
                        }
        except httpx.TimeoutException:
            return

    async def get_resource(
        self,
        resource_key: str,
        name: str,
        *,
        namespace: str | None = None,
        reveal_secret: bool = False,
    ) -> dict[str, Any]:
        definition = self.definition(resource_key)
        resource = (await self.request("GET", definition.item(name, namespace))).json()
        safe_resource = sanitize_manifest(resource, reveal_secret=reveal_secret)
        return {
            "summary": summarize_resource(resource_key, resource),
            "manifest": safe_resource,
            "yaml": yaml.safe_dump(safe_resource, allow_unicode=True, sort_keys=False),
            "source": "live",
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }

    async def related_resources(
        self,
        resource_key: str,
        name: str,
        *,
        namespace: str | None = None,
    ) -> dict[str, Any]:
        """Resolve live Kubernetes relationships without a local object cache."""
        definition = self.definition(resource_key)
        resource = (await self.request("GET", definition.item(name, namespace))).json()
        metadata = resource.get("metadata") or {}
        spec = resource.get("spec") or {}
        uid = metadata.get("uid")
        groups: dict[str, list[dict[str, Any]]] = {}
        history: list[dict[str, Any]] = []

        if resource_key == "deployments":
            selector = _selector_expression(spec.get("selector"))
            replicasets_page, pods_page = await asyncio.gather(
                self.list_resources("replicasets", namespace=namespace, limit=500, label_selector=selector),
                self.list_resources("pods", namespace=namespace, limit=500, label_selector=selector),
            )
            replicasets = [item for item in replicasets_page["items"] if _owned_by(item, {uid})]
            replica_uids = {item.get("uid") for item in replicasets if item.get("uid")}
            pods = [item for item in pods_page["items"] if _owned_by(item, replica_uids)]
            groups["replicasets"] = replicasets
            groups["pods"] = pods
            for item in replicasets:
                raw_revision = (item.get("annotations") or {}).get("deployment.kubernetes.io/revision")
                try:
                    revision = int(raw_revision)
                except (TypeError, ValueError):
                    revision = 0
                history.append({
                    "revision": revision,
                    "name": item.get("name"),
                    "created_at": item.get("created_at"),
                    "replicas": item.get("replicas"),
                    "ready_replicas": item.get("ready_replicas"),
                    "images": item.get("images") or [],
                    "status": item.get("status"),
                })
            history.sort(key=lambda item: item["revision"], reverse=True)

        elif resource_key in {"statefulsets", "daemonsets", "replicasets", "jobs"}:
            selector = _selector_expression(spec.get("selector"))
            pods_page = await self.list_resources("pods", namespace=namespace, limit=500, label_selector=selector)
            groups["pods"] = [item for item in pods_page["items"] if _owned_by(item, {uid})]

        elif resource_key == "cronjobs":
            jobs_page = await self.list_resources("jobs", namespace=namespace, limit=500)
            groups["jobs"] = [item for item in jobs_page["items"] if _owned_by(item, {uid})]

        elif resource_key == "services":
            selector = _selector_expression(spec.get("selector"))
            slices_page, pods_page = await asyncio.gather(
                self.list_resources(
                    "endpointslices", namespace=namespace, limit=500,
                    label_selector=f"kubernetes.io/service-name={name}",
                ),
                self.list_resources("pods", namespace=namespace, limit=500, label_selector=selector),
            )
            groups["endpointslices"] = slices_page["items"]
            groups["pods"] = pods_page["items"] if selector else []
            try:
                endpoint = await self.get_resource("endpoints", name, namespace=namespace)
                groups["endpoints"] = [endpoint["summary"]]
            except AppException as exc:
                if exc.status_code != 404:
                    raise
                groups["endpoints"] = []

        elif resource_key == "nodes":
            pods_page = await self.list_resources("pods", limit=500, field_selector=f"spec.nodeName={name}")
            groups["pods"] = pods_page["items"]

        elif resource_key == "ingresses":
            service_names: set[str] = set()
            default_backend = spec.get("defaultBackend") or {}
            if (default_backend.get("service") or {}).get("name"):
                service_names.add(default_backend["service"]["name"])
            for rule in spec.get("rules") or []:
                for path in ((rule.get("http") or {}).get("paths") or []):
                    service_name = (((path.get("backend") or {}).get("service") or {}).get("name"))
                    if service_name:
                        service_names.add(service_name)
            services = await asyncio.gather(*(
                self.get_resource("services", service_name, namespace=namespace)
                for service_name in sorted(service_names)
            )) if service_names else []
            groups["services"] = [item["summary"] for item in services]

        elif resource_key == "persistentvolumeclaims":
            volume_name = spec.get("volumeName")
            if volume_name:
                volume = await self.get_resource("persistentvolumes", volume_name)
                groups["persistentvolumes"] = [volume["summary"]]

        elif resource_key == "persistentvolumes":
            claim = spec.get("claimRef") or {}
            if claim.get("name") and claim.get("namespace"):
                pvc = await self.get_resource("persistentvolumeclaims", claim["name"], namespace=claim["namespace"])
                groups["persistentvolumeclaims"] = [pvc["summary"]]

        elif resource_key == "namespaces":
            related_keys = (
                "pods", "deployments", "statefulsets", "daemonsets",
                "services", "jobs", "cronjobs", "persistentvolumeclaims",
            )
            pages = await asyncio.gather(*(
                self.list_resources(key, namespace=name, limit=500) for key in related_keys
            ))
            groups = {
                key: page["items"] for key, page in zip(related_keys, pages, strict=True)
                if page["items"]
            }

        elif resource_key == "networkpolicies":
            selector = _selector_expression(spec.get("podSelector"))
            pods_page = await self.list_resources(
                "pods", namespace=namespace, limit=500, label_selector=selector
            )
            groups["pods"] = pods_page["items"]

        elif resource_key == "storageclasses":
            pvs_page, pvcs_page = await asyncio.gather(
                self.list_resources("persistentvolumes", limit=500),
                self.list_resources("persistentvolumeclaims", limit=500),
            )
            groups["persistentvolumes"] = [
                item for item in pvs_page["items"] if item.get("storage_class") == name
            ]
            groups["persistentvolumeclaims"] = [
                item for item in pvcs_page["items"] if item.get("storage_class") == name
            ]

        elif resource_key in {"configmaps", "secrets"}:
            pods_payload = (await self.request(
                "GET", RESOURCE_DEFINITIONS["pods"].collection(namespace), params={"limit": 500}
            )).json()
            groups["pods"] = [
                summarize_resource("pods", pod)
                for pod in pods_payload.get("items") or []
                if _pod_references_config(pod, resource_key, name)
            ]

        elif resource_key == "endpoints":
            try:
                service = await self.get_resource("services", name, namespace=namespace)
                groups["services"] = [service["summary"]]
            except AppException as exc:
                if exc.status_code != 404:
                    raise

        elif resource_key == "endpointslices":
            service_name = (metadata.get("labels") or {}).get("kubernetes.io/service-name")
            if service_name:
                service = await self.get_resource("services", service_name, namespace=namespace)
                groups["services"] = [service["summary"]]

        return {
            "groups": groups,
            "history": history,
            "source": "live",
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }

    async def create_resource(
        self,
        resource_key: str,
        manifest: dict[str, Any],
        *,
        namespace: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        definition = self.definition(resource_key)
        if manifest.get("kind") != definition.kind:
            raise AppException(f"manifest.kind必须为{definition.kind}", status_code=422)
        metadata = manifest.setdefault("metadata", {})
        if definition.namespaced:
            target_namespace = namespace or metadata.get("namespace")
            if not target_namespace:
                raise AppException("namespace参数不能为空", status_code=422)
            metadata["namespace"] = target_namespace
            namespace = target_namespace
        response = await self.request(
            "POST",
            definition.collection(namespace),
            params={"dryRun": "All" if dry_run else None},
            json_body=manifest,
        )
        resource = response.json()
        return {"summary": summarize_resource(resource_key, resource), "dry_run": dry_run}

    async def patch_resource(
        self,
        resource_key: str,
        name: str,
        patch: dict[str, Any],
        *,
        namespace: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        definition = self.definition(resource_key)
        response = await self.request(
            "PATCH",
            definition.item(name, namespace),
            params={"dryRun": "All" if dry_run else None},
            json_body=patch,
            headers={"Content-Type": "application/merge-patch+json"},
        )
        resource = response.json()
        return {"summary": summarize_resource(resource_key, resource), "dry_run": dry_run}

    async def delete_resource(
        self,
        resource_key: str,
        name: str,
        *,
        namespace: str | None = None,
        uid: str | None = None,
        propagation_policy: str = "Background",
        grace_period_seconds: int | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        definition = self.definition(resource_key)
        body: dict[str, Any] = {
            "apiVersion": "v1",
            "kind": "DeleteOptions",
            "propagationPolicy": propagation_policy,
        }
        if uid:
            body["preconditions"] = {"uid": uid}
        if grace_period_seconds is not None:
            body["gracePeriodSeconds"] = grace_period_seconds
        response = await self.request(
            "DELETE",
            definition.item(name, namespace),
            params={"dryRun": "All" if dry_run else None},
            json_body=body,
        )
        return {"status": response.json(), "dry_run": dry_run}

    async def scale_workload(
        self,
        resource_key: str,
        namespace: str,
        name: str,
        replicas: int,
    ) -> dict[str, Any]:
        if resource_key not in {"deployments", "statefulsets", "replicasets"}:
            raise AppException("该资源不支持扩缩容", status_code=422)
        definition = self.definition(resource_key)
        response = await self.request(
            "PATCH",
            f"{definition.item(name, namespace)}/scale",
            json_body={"spec": {"replicas": replicas}},
            headers={"Content-Type": "application/merge-patch+json"},
        )
        return response.json()

    async def restart_workload(self, resource_key: str, namespace: str, name: str) -> dict[str, Any]:
        if resource_key not in {"deployments", "statefulsets", "daemonsets"}:
            raise AppException("该资源不支持滚动重启", status_code=422)
        restarted_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        return await self.patch_resource(
            resource_key,
            name,
            namespace=namespace,
            patch={
                "spec": {
                    "template": {
                        "metadata": {
                            "annotations": {"kubectl.kubernetes.io/restartedAt": restarted_at}
                        }
                    }
                }
            },
        )

    async def pod_logs(
        self,
        namespace: str,
        pod: str,
        *,
        container: str | None = None,
        tail_lines: int = 500,
        since_seconds: int | None = None,
        previous: bool = False,
        timestamps: bool = True,
        max_bytes: int = 2 * 1024 * 1024,
    ) -> str:
        response = await self.request(
            "GET",
            f"/api/v1/namespaces/{_segment(namespace)}/pods/{_segment(pod)}/log",
            params={
                "container": container,
                "tailLines": tail_lines,
                "sinceSeconds": since_seconds,
                "previous": str(previous).lower(),
                "timestamps": str(timestamps).lower(),
            },
        )
        if len(response.content) > max_bytes:
            raise AppException(
                f"Pod日志超过{max_bytes // (1024 * 1024)}MiB限制，请缩小查询范围",
                status_code=413,
            )
        return response.text

    async def pod_log_stream(
        self,
        namespace: str,
        pod: str,
        *,
        container: str | None = None,
        tail_lines: int = 500,
        since_seconds: int | None = None,
        since_time: str | None = None,
        timeout_seconds: int = 1700,
    ) -> AsyncIterator[str | None]:
        """Follow Pod logs and emit ``None`` heartbeats while the Pod is quiet.

        Kubernetes timestamps every line. ``since_time`` is therefore a stable
        reconnect cursor and is passed through at its original precision.
        """
        cursor = _validated_log_since_time(since_time)
        params = {
            "container": container,
            "follow": "true",
            "timestamps": "true",
            "tailLines": None if cursor else tail_lines,
            "sinceSeconds": None if cursor else since_seconds,
            "sinceTime": cursor,
        }
        stream_timeout = max(30, min(timeout_seconds, 1800))
        try:
            async with self.client.stream(
                "GET",
                f"{self.base_url}/api/v1/namespaces/{_segment(namespace)}/pods/{_segment(pod)}/log",
                params={key: value for key, value in params.items() if value not in (None, "")},
                timeout=httpx.Timeout(stream_timeout + 15, connect=10.0),
            ) as response:
                if not response.is_success:
                    await response.aread()
                self._raise_for_status(response)

                chunks = response.aiter_bytes().__aiter__()
                pending: asyncio.Task[bytes] | None = None
                buffer = b""
                try:
                    while True:
                        if pending is None:
                            pending = asyncio.create_task(anext(chunks))
                        done, _ = await asyncio.wait({pending}, timeout=15)
                        if not done:
                            yield None
                            continue
                        try:
                            chunk = pending.result()
                        except StopAsyncIteration:
                            break
                        finally:
                            pending = None
                        buffer += chunk
                        if len(buffer) > 1024 * 1024 and b"\n" not in buffer:
                            raise AppException("Pod单行日志超过1MiB安全限制", status_code=413)
                        while b"\n" in buffer:
                            raw_line, buffer = buffer.split(b"\n", 1)
                            if len(raw_line) > 1024 * 1024:
                                raise AppException("Pod单行日志超过1MiB安全限制", status_code=413)
                            yield raw_line.rstrip(b"\r").decode("utf-8", errors="replace")
                    if buffer:
                        if len(buffer) > 1024 * 1024:
                            raise AppException("Pod单行日志超过1MiB安全限制", status_code=413)
                        yield buffer.rstrip(b"\r").decode("utf-8", errors="replace")
                finally:
                    if pending and not pending.done():
                        pending.cancel()
                        await asyncio.gather(pending, return_exceptions=True)
        except httpx.TimeoutException:
            return

    async def resource_metrics(
        self,
        resource_key: str,
        *,
        namespace: str | None = None,
    ) -> dict[str, Any]:
        if resource_key not in {"nodes", "pods"}:
            raise AppException("仅Node和Pod支持Metrics API", status_code=422)
        path = f"/apis/metrics.k8s.io/v1beta1/{resource_key}"
        if resource_key == "pods" and namespace:
            path = f"/apis/metrics.k8s.io/v1beta1/namespaces/{_segment(namespace)}/pods"
        try:
            response = await self.request("GET", path)
        except AppException as exc:
            if exc.code == "k8s_credential_invalid":
                raise
            reason = {
                404: "metrics_api_not_installed",
                403: "metrics_api_forbidden",
                502: "metrics_api_unavailable",
                503: "metrics_api_unavailable",
                504: "metrics_api_timeout",
            }.get(exc.status_code, "metrics_api_error")
            messages = {
                "metrics_api_not_installed": "集群未安装或未注册 Metrics Server",
                "metrics_api_forbidden": "当前集群凭据无权读取 metrics.k8s.io",
                "metrics_api_unavailable": "Metrics API 当前不可用",
                "metrics_api_timeout": "Metrics API 请求超时",
                "metrics_api_error": "Metrics API 查询失败",
            }
            return {
                "available": False,
                "reason": reason,
                "message": messages[reason],
                "items": {},
                "observed_at": datetime.now(timezone.utc).isoformat(),
            }

        result: dict[str, dict[str, Any]] = {}
        for item in response.json().get("items") or []:
            metadata = item.get("metadata") or {}
            name = metadata.get("name")
            if not name:
                continue
            if resource_key == "nodes":
                usage = item.get("usage") or {}
                cpu_millicores = _quantity_to_cpu_millicores(usage.get("cpu"))
                memory_bytes = _quantity_to_bytes(usage.get("memory"))
                key = name
            else:
                cpu_values = [
                    _quantity_to_cpu_millicores((container.get("usage") or {}).get("cpu"))
                    for container in item.get("containers") or []
                ]
                memory_values = [
                    _quantity_to_bytes((container.get("usage") or {}).get("memory"))
                    for container in item.get("containers") or []
                ]
                cpu_millicores = sum(value for value in cpu_values if value is not None)
                memory_bytes = sum(value for value in memory_values if value is not None)
                key = f"{metadata.get('namespace') or 'default'}/{name}"
            result[key] = {
                "cpu_millicores": round(cpu_millicores, 3) if cpu_millicores is not None else None,
                "memory_bytes": memory_bytes,
                "timestamp": item.get("timestamp"),
                "window": item.get("window"),
            }
        return {
            "available": True,
            "reason": None,
            "message": "Metrics API实时数据",
            "items": result,
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }

    async def helm_releases(
        self,
        *,
        namespace: str | None = None,
        release_name: str | None = None,
        limit: int = 500,
    ) -> dict[str, Any]:
        """Discover Helm 3 releases from its authoritative in-cluster Secret driver.

        This intentionally returns metadata only; release payloads can contain
        rendered Secrets and must not be decoded by a list endpoint.
        """
        selector = "owner=helm"
        if release_name:
            selector += f",name={release_name}"
        path = RESOURCE_DEFINITIONS["secrets"].collection(namespace)
        payload = (await self.request("GET", path, params={"labelSelector": selector, "limit": limit})).json()
        revisions: list[dict[str, Any]] = []
        for secret in payload.get("items") or []:
            metadata = secret.get("metadata") or {}
            labels = metadata.get("labels") or {}
            name = labels.get("name")
            if not name:
                continue
            try:
                revision = int(labels.get("version") or 0)
            except ValueError:
                revision = 0
            revisions.append({
                "name": name,
                "namespace": metadata.get("namespace"),
                "revision": revision,
                "status": labels.get("status") or "unknown",
                "storage_name": metadata.get("name"),
                "created_at": metadata.get("creationTimestamp"),
                "age_seconds": _age_seconds(metadata.get("creationTimestamp")),
                "source": "kubernetes-secret",
            })
        revisions.sort(key=lambda item: (item["namespace"] or "", item["name"], -item["revision"]))
        if release_name:
            items = revisions
        else:
            latest: dict[tuple[str | None, str], dict[str, Any]] = {}
            for item in revisions:
                latest.setdefault((item["namespace"], item["name"]), item)
            items = list(latest.values())
        return {
            "items": items,
            "continue_token": (payload.get("metadata") or {}).get("continue") or None,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "source": "live",
            "driver": "secret",
            "management_available": False,
            "management_reason": "本机未安装受控Helm Runner，当前提供真实Release发现与历史查询",
        }
