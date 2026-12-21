"""Tests for the live Kubernetes API gateway contract."""
from __future__ import annotations

import asyncio

import httpx
import pytest

from app.core.crypto import encrypt
from app.core.exceptions import AppException
from app.models.k8s import K8sCluster
from app.services.kubernetes_gateway import (
    KubernetesGateway,
    RESOURCE_DEFINITIONS,
    _kubernetes_read_circuit,
    _validated_log_since_time,
    _pod_references_config,
    sanitize_manifest,
    summarize_resource,
    _selector_expression,
    _quantity_to_cpu_millicores,
)


def cluster() -> K8sCluster:
    return K8sCluster(
        id=7,
        name="integration",
        api_server="https://k8s.example.test",
        token=encrypt("header.payload.signature"),
        verify_tls=False,
        status="active",
    )


def test_namespaced_collection_paths_are_generated_safely():
    assert RESOURCE_DEFINITIONS["pods"].collection("monitoring") == "/api/v1/namespaces/monitoring/pods"
    assert (
        RESOURCE_DEFINITIONS["deployments"].collection("production")
        == "/apis/apps/v1/namespaces/production/deployments"
    )
    assert RESOURCE_DEFINITIONS["nodes"].collection("ignored") == "/api/v1/nodes"


def test_secret_manifest_is_redacted_by_default():
    source = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": "database", "managedFields": [{"manager": "kubectl"}]},
        "data": {"password": "c2VjcmV0", "username": "YWRtaW4="},
    }

    safe = sanitize_manifest(source)

    assert "data" not in safe
    assert safe["dataKeys"] == ["password", "username"]
    assert "managedFields" not in safe["metadata"]
    assert source["data"]["password"] == "c2VjcmV0"


def test_pod_config_relationships_detect_references_without_reading_values():
    pod = {
        "spec": {
            "volumes": [
                {"name": "settings", "configMap": {"name": "app-settings"}},
                {"name": "credentials", "secret": {"secretName": "database-secret"}},
            ],
            "containers": [{
                "name": "app",
                "env": [{"name": "TOKEN", "valueFrom": {"secretKeyRef": {"name": "api-token", "key": "token"}}}],
            }],
        }
    }
    assert _pod_references_config(pod, "configmaps", "app-settings") is True
    assert _pod_references_config(pod, "secrets", "database-secret") is True
    assert _pod_references_config(pod, "secrets", "api-token") is True
    assert _pod_references_config(pod, "secrets", "unrelated") is False


def test_pod_summary_contains_operational_fields():
    summary = summarize_resource(
        "pods",
        {
            "apiVersion": "v1",
            "kind": "Pod",
            "metadata": {"name": "api-1", "namespace": "prod", "uid": "pod-uid"},
            "spec": {"nodeName": "worker-1", "containers": [{"name": "api", "image": "api:v3"}]},
            "status": {
                "phase": "Running",
                "podIP": "10.0.0.8",
                "containerStatuses": [{"name": "api", "ready": True, "restartCount": 2}],
            },
        },
    )

    assert summary["status"] == "Running"
    assert summary["node"] == "worker-1"
    assert summary["ready"] == 1
    assert summary["restarts"] == 2
    assert summary["images"] == ["api:v3"]


def test_selector_expression_supports_labels_and_set_requirements():
    assert _selector_expression({"app": "api", "tier": "backend"}) == "app=api,tier=backend"
    assert _selector_expression({
        "matchLabels": {"app": "api"},
        "matchExpressions": [
            {"key": "environment", "operator": "In", "values": ["prod", "pre"]},
            {"key": "debug", "operator": "DoesNotExist"},
        ],
    }) == "app=api,environment in (prod,pre),!debug"


def test_cpu_quantities_are_normalized_to_millicores():
    assert _quantity_to_cpu_millicores("250m") == 250
    assert _quantity_to_cpu_millicores("125000000n") == 125
    assert _quantity_to_cpu_millicores("500000u") == 500
    assert _quantity_to_cpu_millicores("2") == 2000


def test_node_and_pod_metrics_are_aggregated_without_local_cache():
    async def run() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/nodes"):
                return httpx.Response(200, json={"items": [{
                    "metadata": {"name": "worker-1"},
                    "timestamp": "2026-07-21T01:00:00Z",
                    "window": "30s",
                    "usage": {"cpu": "125000000n", "memory": "512Mi"},
                }]})
            return httpx.Response(200, json={"items": [{
                "metadata": {"namespace": "prod", "name": "api-1"},
                "timestamp": "2026-07-21T01:00:00Z",
                "window": "30s",
                "containers": [
                    {"name": "api", "usage": {"cpu": "250m", "memory": "128Mi"}},
                    {"name": "sidecar", "usage": {"cpu": "50000000n", "memory": "32Mi"}},
                ],
            }]})

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://k8s.example.test",
        )
        try:
            nodes = await gateway.resource_metrics("nodes")
            pods = await gateway.resource_metrics("pods", namespace="prod")
        finally:
            await gateway.client.aclose()

        assert nodes["available"] is True
        assert nodes["items"]["worker-1"]["cpu_millicores"] == 125
        assert nodes["items"]["worker-1"]["memory_bytes"] == 512 * 1024**2
        assert pods["items"]["prod/api-1"]["cpu_millicores"] == 300
        assert pods["items"]["prod/api-1"]["memory_bytes"] == 160 * 1024**2

    asyncio.run(run())


def test_gateway_uses_configured_default_api_timeout(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "kubernetes_api_timeout_seconds", 77)
    gateway = KubernetesGateway(cluster())
    try:
        assert gateway.client.timeout.read == 77
        assert gateway.client.timeout.connect == 10
    finally:
        asyncio.run(gateway.client.aclose())


def test_gateway_retries_transient_safe_reads_but_not_writes(monkeypatch):
    async def run() -> None:
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request.method)
            if request.method == "GET" and calls.count("GET") == 3:
                return httpx.Response(200, json={"gitVersion": "v1.30.0"})
            return httpx.Response(503, json={"message": "temporarily unavailable"})

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        original_sleep = asyncio.sleep
        monkeypatch.setattr(asyncio, "sleep", lambda _delay: original_sleep(0))
        try:
            response = await gateway.request("GET", "/version")
            assert response.status_code == 200
            assert calls == ["GET", "GET", "GET"]
            with pytest.raises(AppException) as error:
                await gateway.request("POST", "/api/v1/namespaces", json_body={"kind": "Namespace"})
            assert error.value.status_code == 502
            assert calls == ["GET", "GET", "GET", "POST"]
        finally:
            await gateway.client.aclose()

    asyncio.run(run())


def test_gateway_read_circuit_isolated_to_its_cluster(monkeypatch):
    async def run() -> None:
        _kubernetes_read_circuit.reset()
        calls = []

        def down(request: httpx.Request) -> httpx.Response:
            calls.append(request.url.host)
            return httpx.Response(503, json={"message": "down"})

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(transport=httpx.MockTransport(down))
        original_sleep = asyncio.sleep
        monkeypatch.setattr(asyncio, "sleep", lambda _delay: original_sleep(0))
        try:
            for _ in range(3):
                with pytest.raises(AppException) as error:
                    await gateway.request("GET", "/version")
                assert error.value.status_code == 502
            calls_before_open_check = len(calls)
            with pytest.raises(AppException) as error:
                await gateway.request("GET", "/version")
            assert error.value.status_code == 503
            assert error.value.code == "k8s_circuit_open"
            assert len(calls) == calls_before_open_check
        finally:
            _kubernetes_read_circuit.reset()
            await gateway.client.aclose()

    asyncio.run(run())


def test_metrics_api_absence_is_an_explicit_degraded_state():
    async def run() -> None:
        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _: httpx.Response(
                404,
                json={"kind": "Status", "message": "the server could not find the requested resource"},
            )),
            base_url="https://k8s.example.test",
        )
        try:
            result = await gateway.resource_metrics("nodes")
        finally:
            await gateway.client.aclose()

        assert result["available"] is False
        assert result["reason"] == "metrics_api_not_installed"
        assert result["items"] == {}

    asyncio.run(run())


def test_deployment_related_resources_builds_revision_history():
    async def run() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/deployments/api"):
                return httpx.Response(200, json={
                    "apiVersion": "apps/v1", "kind": "Deployment",
                    "metadata": {"name": "api", "namespace": "prod", "uid": "deploy-uid"},
                    "spec": {"selector": {"matchLabels": {"app": "api"}}},
                })
            if request.url.path.endswith("/replicasets"):
                return httpx.Response(200, json={"items": [{
                    "apiVersion": "apps/v1", "kind": "ReplicaSet",
                    "metadata": {
                        "name": "api-abc", "namespace": "prod", "uid": "rs-uid",
                        "annotations": {"deployment.kubernetes.io/revision": "3"},
                        "ownerReferences": [{"uid": "deploy-uid", "kind": "Deployment"}],
                    },
                    "spec": {"replicas": 2, "template": {"spec": {"containers": [{"image": "api:v3"}]}}},
                    "status": {"readyReplicas": 2},
                }]})
            if request.url.path.endswith("/pods"):
                return httpx.Response(200, json={"items": [{
                    "apiVersion": "v1", "kind": "Pod",
                    "metadata": {
                        "name": "api-abc-1", "namespace": "prod", "uid": "pod-uid",
                        "ownerReferences": [{"uid": "rs-uid", "kind": "ReplicaSet"}],
                    },
                    "spec": {"containers": [{"name": "api", "image": "api:v3"}]},
                    "status": {"phase": "Running"},
                }]})
            return httpx.Response(404, json={"message": "not found"})

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://k8s.example.test")
        try:
            result = await gateway.related_resources("deployments", "api", namespace="prod")
        finally:
            await gateway.client.aclose()
        assert result["history"][0]["revision"] == 3
        assert result["history"][0]["images"] == ["api:v3"]
        assert [item["name"] for item in result["groups"]["replicasets"]] == ["api-abc"]
        assert [item["name"] for item in result["groups"]["pods"]] == ["api-abc-1"]

    asyncio.run(run())


def test_list_resources_uses_kubernetes_cursor_contract():
    async def run() -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["path"] = request.url.path
            captured["params"] = dict(request.url.params)
            return httpx.Response(
                200,
                json={
                    "metadata": {
                        "continue": "next-page",
                        "resourceVersion": "1042",
                        "remainingItemCount": 8,
                    },
                    "items": [
                        {
                            "apiVersion": "v1",
                            "kind": "Namespace",
                            "metadata": {"name": "monitoring", "uid": "ns-1"},
                            "status": {"phase": "Active"},
                        }
                    ],
                },
            )

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://k8s.example.test",
        )
        try:
            result = await gateway.list_resources(
                "namespaces",
                limit=1,
                continue_token="current-page",
                label_selector="team=platform",
            )
        finally:
            await gateway.client.aclose()

        assert captured["path"] == "/api/v1/namespaces"
        assert captured["params"]["continue"] == "current-page"
        assert captured["params"]["labelSelector"] == "team=platform"
        assert result["continue_token"] == "next-page"
        assert result["remaining_item_count"] == 8
        assert result["items"][0]["name"] == "monitoring"
        assert result["source"] == "live"
        assert result["stale"] is False

    asyncio.run(run())


def test_keyword_search_scans_all_upstream_pages_and_pages_matches():
    async def run() -> None:
        requests: list[dict[str, str]] = []

        def pod(name: str, namespace: str, uid: str) -> dict:
            return {
                "apiVersion": "v1",
                "kind": "Pod",
                "metadata": {"name": name, "namespace": namespace, "uid": uid},
                "spec": {"containers": []},
                "status": {"phase": "Running"},
            }

        def handler(request: httpx.Request) -> httpx.Response:
            params = dict(request.url.params)
            requests.append(params)
            if params.get("continue") == "second-page":
                return httpx.Response(200, json={
                    "metadata": {"resourceVersion": "52"},
                    "items": [pod("api-worker", "prod", "pod-3")],
                })
            return httpx.Response(200, json={
                "metadata": {"continue": "second-page", "resourceVersion": "51"},
                "items": [
                    pod("unrelated", "default", "pod-1"),
                    pod("api-server", "prod", "pod-2"),
                ],
            })

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://k8s.example.test",
        )
        try:
            first = await gateway.list_resources("pods", keyword="api", limit=1)
            second = await gateway.list_resources(
                "pods", keyword="api", limit=1, continue_token=first["continue_token"]
            )
        finally:
            await gateway.client.aclose()

        assert [item["name"] for item in first["items"]] == ["api-server"]
        assert first["remaining_item_count"] == 1
        assert first["search"] == {
            "global": True,
            "scanned_items": 3,
            "matched_items": 2,
            "pages": 2,
        }
        assert first["continue_token"].startswith("opspilot-search.")
        assert [item["name"] for item in second["items"]] == ["api-worker"]
        assert second["continue_token"] is None
        assert len(requests) == 4
        assert all(request.get("limit") == "500" for request in requests)

    asyncio.run(run())


def test_keyword_search_cursor_is_bound_to_query_scope():
    scope = KubernetesGateway._search_cursor_scope(
        RESOURCE_DEFINITIONS["pods"], "prod", "api", None, None
    )
    cursor = KubernetesGateway._encode_search_cursor(20, scope)
    different_scope = KubernetesGateway._search_cursor_scope(
        RESOURCE_DEFINITIONS["pods"], "prod", "worker", None, None
    )
    with pytest.raises(AppException) as raised:
        KubernetesGateway._decode_search_cursor(cursor, different_scope)
    assert raised.value.status_code == 422


def test_resource_page_iterator_filters_across_pages_without_rescanning():
    async def run() -> None:
        request_count = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal request_count
            request_count += 1
            cursor = request.url.params.get("continue")
            items = [{
                "apiVersion": "v1",
                "kind": "Pod",
                "metadata": {
                    "name": "api-second" if cursor else "unrelated",
                    "namespace": "prod",
                    "uid": "pod-2" if cursor else "pod-1",
                },
                "spec": {"containers": []},
                "status": {"phase": "Running"},
            }]
            return httpx.Response(200, json={
                "metadata": {"continue": "page-2" if not cursor else ""},
                "items": items,
            })

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="https://k8s.example.test"
        )
        try:
            pages = [page async for page in gateway.iter_resource_pages(
                "pods", namespace="prod", keyword="api"
            )]
        finally:
            await gateway.client.aclose()

        assert request_count == 2
        assert pages[0]["items"] == []
        assert [item["name"] for item in pages[1]["items"]] == ["api-second"]
        assert pages[1]["scanned_items"] == 2
        assert pages[1]["matched_items"] == 1

    asyncio.run(run())


def test_status_filter_and_sort_apply_across_all_kubernetes_pages():
    async def run() -> None:
        def pod(name: str, phase: str, uid: str) -> dict:
            return {
                "apiVersion": "v1",
                "kind": "Pod",
                "metadata": {"name": name, "namespace": "prod", "uid": uid},
                "spec": {"containers": []},
                "status": {"phase": phase},
            }

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.params.get("continue") == "page-2":
                return httpx.Response(200, json={
                    "metadata": {"resourceVersion": "12"},
                    "items": [pod("z-api", "Running", "pod-3")],
                })
            return httpx.Response(200, json={
                "metadata": {"continue": "page-2", "resourceVersion": "11"},
                "items": [pod("a-api", "Running", "pod-1"), pod("pending", "Pending", "pod-2")],
            })

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="https://k8s.example.test"
        )
        try:
            first = await gateway.list_resources(
                "pods", status="Running", sort_by="name", sort_order="desc", limit=1
            )
            second = await gateway.list_resources(
                "pods",
                status="Running",
                sort_by="name",
                sort_order="desc",
                limit=1,
                continue_token=first["continue_token"],
            )
        finally:
            await gateway.client.aclose()

        assert [item["name"] for item in first["items"]] == ["z-api"]
        assert [item["name"] for item in second["items"]] == ["a-api"]
        assert first["remaining_item_count"] == 1
        assert first["search"]["scanned_items"] == 3
        assert first["search"]["matched_items"] == 2

    asyncio.run(run())


@pytest.mark.parametrize(
    ("limits", "expected_requests"),
    [({"max_items": 1, "max_pages": 10}, 2), ({"max_items": 10, "max_pages": 1}, 2)],
)
def test_resource_page_iterator_enforces_scan_and_page_bounds(limits, expected_requests):
    async def run() -> None:
        request_count = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal request_count
            request_count += 1
            return httpx.Response(200, json={
                "metadata": {"continue": f"page-{request_count + 1}"},
                "items": [{
                    "apiVersion": "v1",
                    "kind": "Pod",
                    "metadata": {"name": f"pod-{request_count}", "namespace": "prod"},
                    "spec": {"containers": []},
                    "status": {"phase": "Running"},
                }],
            })

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="https://k8s.example.test"
        )
        try:
            with pytest.raises(AppException) as raised:
                _ = [page async for page in gateway.iter_resource_pages("pods", **limits)]
        finally:
            await gateway.client.aclose()

        assert raised.value.status_code == 413
        assert raised.value.code == "k8s_export_scope_too_large"
        assert request_count == expected_requests

    asyncio.run(run())


def test_watch_resources_streams_changes_bookmarks_and_errors():
    async def run() -> None:
        captured: dict = {}
        payload = b"\n".join([
            b'{"type":"ADDED","object":{"apiVersion":"v1","kind":"Pod","metadata":{"name":"api-1","namespace":"prod","uid":"pod-1","resourceVersion":"1043"},"spec":{"nodeName":"worker-1","containers":[{"name":"api","image":"api:v3"}]},"status":{"phase":"Running"}}}',
            b'{"type":"BOOKMARK","object":{"metadata":{"resourceVersion":"1044"}}}',
            b'{"type":"ERROR","object":{"kind":"Status","code":410,"message":"too old resource version"}}',
            b"",
        ])

        def handler(request: httpx.Request) -> httpx.Response:
            captured["path"] = request.url.path
            captured["params"] = dict(request.url.params)
            return httpx.Response(200, content=payload)

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://k8s.example.test",
        )
        try:
            events = [event async for event in gateway.watch_resources(
                "pods",
                namespace="prod",
                resource_version="1042",
                label_selector="app=api",
                field_selector="status.phase=Running",
            )]
        finally:
            await gateway.client.aclose()

        assert captured["path"] == "/api/v1/namespaces/prod/pods"
        assert captured["params"]["watch"] == "true"
        assert captured["params"]["allowWatchBookmarks"] == "true"
        assert captured["params"]["resourceVersion"] == "1042"
        assert "resourceVersionMatch" not in captured["params"]
        assert captured["params"]["labelSelector"] == "app=api"
        assert captured["params"]["fieldSelector"] == "status.phase=Running"
        assert events[0]["type"] == "ADDED"
        assert events[0]["resource"]["name"] == "api-1"
        assert events[0]["resource"]["status"] == "Running"
        assert events[0]["resource_version"] == "1043"
        assert events[1] == {"type": "BOOKMARK", "resource_version": "1044"}
        assert events[2]["type"] == "ERROR"
        assert events[2]["code"] == 410
        assert events[2]["message"] == "too old resource version"

    asyncio.run(run())


def test_pod_log_stream_uses_resume_cursor_and_preserves_log_lines():
    async def run() -> None:
        captured: dict = {}
        payload = (
            b"2026-07-21T04:30:01.123456789Z first line\n"
            b"2026-07-21T04:30:02.000000000Z second line\n"
        )

        def handler(request: httpx.Request) -> httpx.Response:
            captured["path"] = request.url.path
            captured["params"] = dict(request.url.params)
            return httpx.Response(200, content=payload)

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://k8s.example.test",
        )
        try:
            lines = [line async for line in gateway.pod_log_stream(
                "prod",
                "api-1",
                container="api",
                tail_lines=1000,
                since_time="2026-07-21T04:30:00.999999999Z",
            )]
        finally:
            await gateway.client.aclose()

        assert captured["path"] == "/api/v1/namespaces/prod/pods/api-1/log"
        assert captured["params"]["container"] == "api"
        assert captured["params"]["follow"] == "true"
        assert captured["params"]["timestamps"] == "true"
        assert captured["params"]["sinceTime"] == "2026-07-21T04:30:00.999999999Z"
        assert "tailLines" not in captured["params"]
        assert lines == [
            "2026-07-21T04:30:01.123456789Z first line",
            "2026-07-21T04:30:02.000000000Z second line",
        ]

    asyncio.run(run())


def test_pod_log_resume_cursor_requires_timezone_and_rfc3339():
    assert _validated_log_since_time("2026-07-21T04:30:00.123456789Z") == "2026-07-21T04:30:00.123456789Z"
    assert _validated_log_since_time("2026-07-21T12:30:00+08:00") == "2026-07-21T12:30:00+08:00"
    with pytest.raises(AppException) as raised:
        _validated_log_since_time("2026-07-21 04:30:00")
    assert raised.value.status_code == 422


def test_watch_resources_maps_streaming_kubernetes_error_body():
    async def run() -> None:
        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _: httpx.Response(
                401,
                json={"kind": "Status", "message": "Unauthorized"},
            )),
            base_url="https://k8s.example.test",
        )
        try:
            with pytest.raises(AppException) as raised:
                _ = [event async for event in gateway.watch_resources("pods", namespace="prod")]
        finally:
            await gateway.client.aclose()

        assert raised.value.code == "k8s_credential_invalid"
        assert raised.value.details == {"upstream_status": 401}

    asyncio.run(run())


def test_secret_watch_never_exposes_secret_values():
    async def run() -> None:
        payload = (
            b'{"type":"MODIFIED","object":{"apiVersion":"v1","kind":"Secret",'
            b'"metadata":{"name":"registry","namespace":"prod","uid":"secret-1",'
            b'"resourceVersion":"205"},"type":"kubernetes.io/dockerconfigjson",'
            b'"data":{".dockerconfigjson":"c2Vuc2l0aXZl"}}}\n'
        )

        gateway = KubernetesGateway(cluster())
        await gateway.client.aclose()
        gateway.client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, content=payload)),
            base_url="https://k8s.example.test",
        )
        try:
            events = [event async for event in gateway.watch_resources("secrets", namespace="prod")]
        finally:
            await gateway.client.aclose()

        assert len(events) == 1
        assert events[0]["type"] == "MODIFIED"
        assert events[0]["resource"]["name"] == "registry"
        serialized = str(events[0])
        assert "c2Vuc2l0aXZl" not in serialized
        assert "data" not in events[0]["resource"]
        assert events[0]["resource"]["data_keys"] == [".dockerconfigjson"]

    asyncio.run(run())
