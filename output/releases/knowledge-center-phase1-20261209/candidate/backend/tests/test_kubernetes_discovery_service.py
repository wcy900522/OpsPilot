"""Unit tests for metadata-only Kubernetes discovery diagnostics."""
from app.core.exceptions import AppException
from app.services.kubernetes_discovery_service import (
    DISCOVERY_STAGES,
    classify_discovery_error,
    inventory_snapshot_hash,
)
from app.services.kubernetes_gateway import RESOURCE_DEFINITIONS


def test_inventory_hash_is_stable_and_changes_with_resource_version():
    first = {
        "uid-b": {"resource_version": "20"},
        "uid-a": {"resource_version": "10"},
    }
    reordered = {
        "uid-a": {"resource_version": "10"},
        "uid-b": {"resource_version": "20"},
    }
    changed = {
        "uid-a": {"resource_version": "11"},
        "uid-b": {"resource_version": "20"},
    }

    assert inventory_snapshot_hash(first) == inventory_snapshot_hash(reordered)
    assert inventory_snapshot_hash(first) != inventory_snapshot_hash(changed)


def test_discovery_stages_cover_every_resource_in_dependency_order():
    flattened = [resource for stage in DISCOVERY_STAGES for resource in stage]
    assert len(flattened) == len(set(flattened))
    assert set(flattened) == set(RESOURCE_DEFINITIONS)
    assert flattened.index("nodes") < flattened.index("namespaces")
    assert flattened.index("storageclasses") < flattened.index("persistentvolumes")
    assert flattened.index("persistentvolumes") < flattened.index("persistentvolumeclaims")
    assert flattened.index("deployments") < flattened.index("pods")
    assert flattened.index("pods") < flattened.index("services")


def test_discovery_errors_are_classified_without_exposing_upstream_text():
    category, message = classify_discovery_error(
        "pods",
        AppException("upstream sensitive detail", status_code=403, code="k8s_forbidden"),
    )
    assert category == "rbac_forbidden"
    assert message == "Kubernetes RBAC权限不足"
    assert "sensitive" not in message

    category, message = classify_discovery_error(
        "argocdapplications",
        AppException("not found", status_code=404),
    )
    assert category == "crd_not_installed"
    assert "ArgoCD" in message


def test_invalid_cluster_credentials_have_a_distinct_diagnostic():
    category, message = classify_discovery_error(
        "nodes",
        AppException("Unauthorized", status_code=502, code="k8s_credential_invalid"),
    )
    assert category == "credential_invalid"
    assert "凭据" in message
