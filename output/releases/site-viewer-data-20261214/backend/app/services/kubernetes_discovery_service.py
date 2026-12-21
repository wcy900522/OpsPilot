"""Kubernetes resource discovery orchestration and metadata-only audit history."""
from __future__ import annotations

import asyncio
import hashlib
from collections import defaultdict
from datetime import datetime, timezone
from time import perf_counter
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.k8s import K8sCluster
from app.models.kubernetes_discovery import (
    KubernetesDiscoveryChange,
    KubernetesDiscoveryResourceResult,
    KubernetesDiscoveryRun,
    KubernetesResourceInventoryState,
)
from app.services.kubernetes_gateway import KubernetesGateway, RESOURCE_DEFINITIONS


DISCOVERY_LOCK_NAMESPACE = 1261978436
MAX_DISCOVERY_PAGES_PER_RESOURCE = 1000
DISCOVERY_STAGES = (
    ("nodes",),
    ("namespaces",),
    ("storageclasses",),
    ("persistentvolumes",),
    ("persistentvolumeclaims",),
    ("deployments", "statefulsets", "daemonsets", "replicasets", "jobs", "cronjobs"),
    ("pods",),
    ("services", "endpoints", "endpointslices", "ingresses", "networkpolicies"),
    ("configmaps", "secrets"),
    ("events", "argocdapplications"),
)


def classify_discovery_error(resource_key: str, exc: AppException) -> tuple[str, str]:
    if exc.code in {"k8s_credential_invalid", "k8s_token_expired", "k8s_token_missing"}:
        return "credential_invalid", "集群凭据无效或已过期"
    if exc.status_code == 403 or exc.code == "k8s_forbidden":
        return "rbac_forbidden", "Kubernetes RBAC权限不足"
    if exc.status_code == 404:
        if resource_key == "argocdapplications":
            return "crd_not_installed", "集群未安装 ArgoCD Application CRD"
        return "api_not_supported", "集群不支持该资源API"
    if exc.status_code == 429:
        return "api_throttled", "Kubernetes API请求被限流"
    if exc.status_code == 504:
        return "api_timeout", "Kubernetes API请求超时"
    if exc.status_code in {502, 503}:
        return "api_unavailable", "Kubernetes API当前不可用"
    return "api_error", "Kubernetes API查询失败"


def inventory_snapshot_hash(items: dict[str, dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for uid in sorted(items):
        item = items[uid]
        digest.update(uid.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(item.get("resource_version") or "").encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


class KubernetesDiscoveryService:
    @staticmethod
    async def run(
        db: Session,
        cluster: K8sCluster,
        *,
        trigger: str = "manual",
        initiated_by: int | None = None,
        timeout_seconds: int = 300,
    ) -> KubernetesDiscoveryRun:
        # A transaction-scoped PostgreSQL advisory lock prevents manual,
        # scheduler and multi-worker discovery runs from reconciling the same
        # cluster baseline concurrently.
        locked = db.execute(
            text("SELECT pg_try_advisory_xact_lock(:namespace, :cluster_id)"),
            {"namespace": DISCOVERY_LOCK_NAMESPACE, "cluster_id": cluster.id},
        ).scalar()
        if not locked:
            raise AppException("该集群已有资源发现任务运行中", status_code=409, code="k8s_discovery_running")

        started_at = datetime.now(timezone.utc)
        run = KubernetesDiscoveryRun(
            cluster_id=cluster.id,
            trigger=trigger,
            status="running",
            started_at=started_at,
            initiated_by=initiated_by,
            resource_counts={},
            errors={},
        )
        db.add(run)
        db.flush()
        started = perf_counter()
        semaphore = asyncio.Semaphore(4)
        outcomes: dict[str, dict[str, Any]] = {}

        previous_rows = list(db.scalars(
            select(KubernetesResourceInventoryState).where(
                KubernetesResourceInventoryState.cluster_id == cluster.id
            )
        ).all())
        previous: dict[str, dict[str, KubernetesResourceInventoryState]] = defaultdict(dict)
        for state in previous_rows:
            previous[state.resource_key][state.resource_uid] = state

        async def inspect(gateway: KubernetesGateway, key: str) -> None:
            async with semaphore:
                resource_started = perf_counter()
                inventory: dict[str, dict[str, Any]] = {}
                cursor: str | None = None
                pages = 0
                try:
                    while True:
                        page = await gateway.list_resources(
                            key,
                            limit=500,
                            continue_token=cursor,
                        )
                        pages += 1
                        for item in page["items"]:
                            uid = item.get("uid")
                            if not uid:
                                continue
                            inventory[uid] = {
                                "uid": uid,
                                "namespace": item.get("namespace"),
                                "name": item.get("name"),
                                "resource_version": item.get("resource_version"),
                            }
                        cursor = page.get("continue_token")
                        if not cursor:
                            break
                        if pages >= MAX_DISCOVERY_PAGES_PER_RESOURCE:
                            raise AppException(
                                "资源分页超过安全上限",
                                status_code=503,
                                code="k8s_discovery_page_limit",
                            )
                    outcomes[key] = {
                        "status": "succeeded",
                        "items": inventory,
                        "count": len(inventory),
                        "pages": pages,
                        "latency_ms": int((perf_counter() - resource_started) * 1000),
                        "snapshot_hash": inventory_snapshot_hash(inventory),
                        "error_category": None,
                        "error_message": None,
                    }
                except AppException as exc:
                    category, safe_message = classify_discovery_error(key, exc)
                    outcomes[key] = {
                        "status": "unsupported" if exc.status_code == 404 else "failed",
                        "items": {},
                        "count": 0 if exc.status_code == 404 else None,
                        "pages": pages,
                        "latency_ms": int((perf_counter() - resource_started) * 1000),
                        "snapshot_hash": None,
                        "error_category": category,
                        "error_message": safe_message,
                    }
                except Exception:  # noqa: BLE001 - persist a safe classified result
                    outcomes[key] = {
                        "status": "failed",
                        "items": {},
                        "count": None,
                        "pages": pages,
                        "latency_ms": int((perf_counter() - resource_started) * 1000),
                        "snapshot_hash": None,
                        "error_category": "unexpected_error",
                        "error_message": "资源发现发生未预期错误",
                    }

        try:
            async with KubernetesGateway(cluster, timeout=45) as gateway:
                async def inspect_in_dependency_order() -> None:
                    for stage in DISCOVERY_STAGES:
                        await asyncio.gather(*(inspect(gateway, key) for key in stage))

                await asyncio.wait_for(
                    inspect_in_dependency_order(),
                    timeout=max(30, min(timeout_seconds, 1800)),
                )
        except asyncio.TimeoutError:
            for key in RESOURCE_DEFINITIONS:
                if key not in outcomes:
                    outcomes[key] = {
                        "status": "failed",
                        "items": {},
                        "count": None,
                        "pages": 0,
                        "latency_ms": timeout_seconds * 1000,
                        "snapshot_hash": None,
                        "error_category": "discovery_timeout",
                        "error_message": "资源发现超过集群配置的总超时时间",
                    }
        except AppException as exc:
            # Credential validation can fail before the gateway is opened. In
            # that case every type receives the same safe classified result.
            for key in RESOURCE_DEFINITIONS:
                category, safe_message = classify_discovery_error(key, exc)
                outcomes[key] = {
                    "status": "failed",
                    "items": {},
                    "count": None,
                    "pages": 0,
                    "latency_ms": 0,
                    "snapshot_hash": None,
                    "error_category": category,
                    "error_message": safe_message,
                }

        observed_at = datetime.now(timezone.utc)
        counts: dict[str, int | None] = {}
        errors: dict[str, dict[str, str]] = {}
        succeeded_types = 0

        for key in RESOURCE_DEFINITIONS:
            outcome = outcomes[key]
            counts[key] = outcome["count"]
            added = updated = removed = unchanged = failed = 0

            if outcome["status"] == "succeeded":
                succeeded_types += 1
                current = outcome["items"]
                prior = previous.get(key, {})
                current_uids = set(current)
                for uid, item in current.items():
                    state = prior.get(uid)
                    if state is None:
                        added += 1
                        db.add(KubernetesResourceInventoryState(
                            cluster_id=cluster.id,
                            resource_key=key,
                            resource_uid=uid,
                            namespace=item["namespace"],
                            name=item["name"] or uid,
                            resource_version=item["resource_version"],
                            first_seen_at=observed_at,
                            last_seen_at=observed_at,
                        ))
                        db.add(KubernetesDiscoveryChange(
                            run_id=run.id, cluster_id=cluster.id, resource_key=key,
                            change_type="added", resource_uid=uid,
                            namespace=item["namespace"], name=item["name"],
                            current_resource_version=item["resource_version"],
                        ))
                    else:
                        state.namespace = item["namespace"]
                        state.name = item["name"] or uid
                        state.last_seen_at = observed_at
                        if state.resource_version != item["resource_version"]:
                            updated += 1
                            db.add(KubernetesDiscoveryChange(
                                run_id=run.id, cluster_id=cluster.id, resource_key=key,
                                change_type="updated", resource_uid=uid,
                                namespace=item["namespace"], name=item["name"],
                                previous_resource_version=state.resource_version,
                                current_resource_version=item["resource_version"],
                            ))
                            state.resource_version = item["resource_version"]
                        else:
                            unchanged += 1
                for uid, state in prior.items():
                    if uid in current_uids:
                        continue
                    removed += 1
                    db.add(KubernetesDiscoveryChange(
                        run_id=run.id, cluster_id=cluster.id, resource_key=key,
                        change_type="removed", resource_uid=uid,
                        namespace=state.namespace, name=state.name,
                        previous_resource_version=state.resource_version,
                    ))
                    db.delete(state)
            else:
                failed = 1 if outcome["status"] == "failed" else 0
                errors[key] = {
                    "category": outcome["error_category"],
                    "message": outcome["error_message"],
                }
                db.add(KubernetesDiscoveryChange(
                    run_id=run.id,
                    cluster_id=cluster.id,
                    resource_key=key,
                    change_type="failed" if failed else "unsupported",
                    error_category=outcome["error_category"],
                    error_message=outcome["error_message"],
                ))

            db.add(KubernetesDiscoveryResourceResult(
                run_id=run.id,
                cluster_id=cluster.id,
                resource_key=key,
                status=outcome["status"],
                resource_count=outcome["count"],
                added_count=added,
                updated_count=updated,
                removed_count=removed,
                unchanged_count=unchanged,
                failed_count=failed,
                api_latency_ms=outcome["latency_ms"],
                pages=outcome["pages"],
                snapshot_hash=outcome["snapshot_hash"],
                error_category=outcome["error_category"],
                error_message=outcome["error_message"],
            ))

        run.resource_counts = counts
        run.errors = errors
        run.status = (
            "failed" if succeeded_types == 0
            else "partial" if succeeded_types != len(RESOURCE_DEFINITIONS)
            else "succeeded"
        )
        run.finished_at = datetime.now(timezone.utc)
        run.duration_ms = int((perf_counter() - started) * 1000)
        cluster.last_sync_at = run.finished_at
        cluster.status = "active" if succeeded_types else "error"
        db.commit()
        db.refresh(run)
        return run

    @staticmethod
    def list_runs(db: Session, cluster_id: int, limit: int = 50) -> list[KubernetesDiscoveryRun]:
        return list(
            db.scalars(
                select(KubernetesDiscoveryRun)
                .where(KubernetesDiscoveryRun.cluster_id == cluster_id)
                .order_by(KubernetesDiscoveryRun.started_at.desc(), KubernetesDiscoveryRun.id.desc())
                .limit(limit)
            ).all()
        )

    @staticmethod
    def resource_results(
        db: Session,
        run_ids: list[int],
    ) -> dict[int, list[KubernetesDiscoveryResourceResult]]:
        if not run_ids:
            return {}
        rows = db.scalars(
            select(KubernetesDiscoveryResourceResult)
            .where(KubernetesDiscoveryResourceResult.run_id.in_(run_ids))
            .order_by(KubernetesDiscoveryResourceResult.resource_key)
        ).all()
        grouped: dict[int, list[KubernetesDiscoveryResourceResult]] = defaultdict(list)
        for row in rows:
            grouped[row.run_id].append(row)
        return dict(grouped)

    @staticmethod
    def list_changes(
        db: Session,
        run_id: int,
        *,
        resource_key: str | None = None,
        change_type: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> tuple[list[KubernetesDiscoveryChange], int]:
        conditions = [KubernetesDiscoveryChange.run_id == run_id]
        if resource_key:
            conditions.append(KubernetesDiscoveryChange.resource_key == resource_key)
        if change_type:
            conditions.append(KubernetesDiscoveryChange.change_type == change_type)
        base = select(KubernetesDiscoveryChange).where(*conditions)
        rows = list(db.scalars(
            base.order_by(KubernetesDiscoveryChange.id).offset(offset).limit(limit)
        ).all())
        from sqlalchemy import func
        total = db.scalar(select(func.count()).select_from(KubernetesDiscoveryChange).where(*conditions)) or 0
        return rows, int(total)
