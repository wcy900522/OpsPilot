# OpsPilot V3.0 Kubernetes Center — Implementation Status

> Checkpoint date: 2026-07-22 (Asia/Shanghai)
>
> This document is the hand-off checkpoint for the current Kubernetes Center implementation. It contains no Kubernetes Token, Secret value, Argo CD Token, Helm Values or administrator password.

## Current conclusion

Strictly evaluated against the Kubernetes Center redesign requirements:

| Dimension | Completion | Conclusion |
|---|---:|---|
| Functional implementation | 94% | All principal live-resource, Helm, Argo CD, Events and discovery paths are implemented |
| Real-environment verification | 90% | WEB-TEST, Metrics Server, Helm and Argo CD have returned real data and completed real operations |
| Enterprise production readiness | 88% | Application controls are in place; API Server TLS and control-plane latency remain environment blockers |
| Weighted overall checkpoint | 92% | Suitable for the current test environment, not yet a final 100% production sign-off |

Loki and Alertmanager are intentionally deferred by the project owner and are not counted as regressions in this checkpoint.

## Deployment topology at this checkpoint

```text
Browser
  -> host Nginx
  -> local Vue production build
  -> local FastAPI/Uvicorn (127.0.0.1:8000)
       -> PostgreSQL container
       -> Kubernetes API Server
       -> controlled Helm CLI
       -> Argo CD through a host systemd kubectl tunnel
```

- Frontend and backend are not containerized in the current environment.
- PostgreSQL remains containerized.
- `opspilot-argocd-tunnel.service` is enabled and binds only `127.0.0.1:18080`.
- Playwright Chromium is retained at `/root/.cache/ms-playwright/chromium_headless_shell-1228` and must not be removed during normal cleanup.

## Verified live environment

### Kubernetes

| Item | Verified value |
|---|---|
| Active cluster | `WEB-TEST` (cluster ID 4) |
| Cluster type | `self` |
| Kubernetes version | `v1.33.13` |
| Node count | 1 |
| Namespace count | 7 |
| Pod count | 20 |
| Metrics API | Available, returns real Node and Pod usage |
| Discovery | Enabled |
| Last verified discovery | `succeeded`, 21 resource types, no classified errors |

The previous `测试集群-dev` record is disabled and retained only for history/audit.

### Prometheus

- Prometheus is deployed and connected to OpsPilot.
- The configured data source returns real time series and real Targets.
- Loki and Alertmanager are deferred until their test environments are provided.

### Argo CD and Helm

| Item | Verified value |
|---|---|
| Argo CD version | `v3.4.5` |
| Argo CD Server state | `active` |
| Helm release | `opspilot-argocd` in `argocd` |
| Chart | `argo-cd-10.1.4` |
| Current Helm revision | 10 |
| Current Helm state | `deployed` (`Upgrade complete`) |
| Server/Repo Server | Ready, zero restarts after the final rollout |

The following real delivery chain was completed with an isolated disposable Application:

```text
Hard Refresh
  -> Sync Dry Run
  -> Sync v1 and verify target data=v1
  -> Sync v2 and verify target data=v2
  -> Rollback to v1 history
  -> verify target data=v1
  -> verify immutable OpsPilot operation audit
```

The disposable Application, Namespace, Git service and local temporary repository files were removed. The persistent Argo CD release, server configuration and Headlamp were not removed.

Argo CD Server and Repo Server probe settings are persisted in Helm Values:

- Readiness/Liveness timeout: 5 seconds.
- Readiness/Liveness failure threshold: 6.
- Startup Probe: enabled, timeout 5 seconds, failure threshold 24.

## Implemented requirement coverage

### Live resource management

The shared Kubernetes Gateway supports these 21 live resource types:

- Node, Namespace, Pod, Service, Endpoints, EndpointSlice, ConfigMap and Secret.
- Deployment, StatefulSet, DaemonSet and ReplicaSet.
- Job and CronJob.
- Ingress and NetworkPolicy.
- PV, PVC and StorageClass.
- Event and Argo CD Application CRD.

The Kubernetes API is the source of truth. PostgreSQL stores cluster configuration, grants, discovery metadata, Events history, export tasks and operation audits; it does not replace live Kubernetes objects.

Implemented shared behavior includes:

- Kubernetes pagination and `continue` cursors.
- Server-side keyword/status filtering and global sorting.
- Label Selector and Field Selector.
- Watch with `ResourceVersion` reconnect and HTTP 410 recovery.
- Timed automatic refresh.
- Persistent full CSV export queue, download, cancellation and retry.
- Create and edit YAML with Dry Run.
- `ResourceVersion` optimistic concurrency and UID deletion preconditions.
- Cluster and Namespace server-side authorization.

### Resource details and operations

- Unified Basic, YAML, Labels, Annotations, Events and Related Resources tabs.
- Conditions for Node and workload resources.
- Node Capacity, Allocatable, live Metrics, Pods and Events.
- Deployment ReplicaSets, Pods and revision history.
- Deployment/StatefulSet/ReplicaSet scale and Deployment/StatefulSet/DaemonSet restart.
- Service to Endpoints, EndpointSlices and Pods relationships.
- PV/PVC/StorageClass relationships.
- ConfigMap/Secret to consuming Pods relationships.
- Pod current/previous logs, streaming logs, log download and audited Exec.
- Secret content is redacted by default; controlled reveal requires a separate permission and uses `no-store` responses.

### Helm, Argo CD, discovery and audit

- Helm CLI list, install, upgrade, rollback, uninstall, History, controlled Values and operation audit.
- OpenAPI validation and Chart hooks remain enabled by default.
- `disable_openapi_validation` and upgrade-only `skip_hooks` are explicit audited recovery flags, not normal deployment defaults.
- Argo CD Server configuration, connection test, Applications, Projects, Repositories, Refresh, Sync, Rollback and operation audit.
- Dependency-ordered discovery, automatic scheduling, PostgreSQL advisory locking, per-resource diagnostics and change details.
- Pod Exec session/command audit and scoped access grants.

## Verification baseline

The final verification baseline for this checkpoint is:

```text
Backend pytest:        198 passed
Frontend build:        passed
Playwright E2E:        5 passed
git diff --check:      passed
Alembic expected head: 0043_k8s_export_queue_control
```

The five browser checks cover live Pod rendering and Watch through Nginx, real Node Metrics, persistent full CSV export, export cancellation/retry controls, discovery history and truthful configured/unconfigured Argo CD states.

## Known blockers and remaining work

### P0 — environment blockers before production sign-off

1. Kubernetes API Server certificate

   - The presented certificate is valid for `10.96.0.1` and `172.16.0.3`, not for public endpoint `117.72.70.150`.
   - Cluster ID 4 therefore currently uses `verify_tls=false`.
   - Reissue the API Server certificate with the configured DNS name/IP in SAN, configure the correct CA, enable `verify_tls=true`, then repeat the full acceptance chain.

2. Kubernetes control-plane latency

   - Intermittent TLS handshake, OpenAPI download and admission request timeouts were observed.
   - The test environment currently uses `KUBERNETES_API_TIMEOUT_SECONDS=120`.
   - The application has bounded retries and audited Helm recovery controls, but the underlying network/control-plane latency must still be corrected.

3. Loki and Alertmanager test environments

   - Deploy and connect Loki, then verify labels, time ranges, query limits, permissions and degraded behavior.
   - Deploy and connect Alertmanager, then verify alert ingestion, silence, notification delivery and audit behavior.

### P1 — remaining product completion

- Add a dedicated `kubectl describe`-style computed Pod view; the current UI provides structured Basic/Conditions/Events/YAML instead.
- Add one-click Deployment rollback to a selected ReplicaSet revision; revision history is currently read-only.
- Endpoints, Node and Events remain intentionally read-only despite the original blanket create/delete wording.
- Add managed-cloud short-lived identity adapters/OIDC for ACK, TKE and CCE; current connections use encrypted static Token or client certificate credentials.
- Expand automated destructive acceptance from five browser scenarios to a disposable CRUD/RBAC/concurrency matrix for all supported resource types.
- Replace the host Argo CD tunnel with a trusted internal LoadBalancer or Ingress for the final HA production topology when infrastructure is available.

## Resume checklist

After Loki, Alertmanager and the API Server certificate are ready:

1. Confirm the database migration head is `0043_k8s_export_queue_control`.
2. Update cluster ID 4 with the corrected endpoint/CA and enable `verify_tls=true`.
3. Re-run connection test, overview, 21-type discovery, Watch, Metrics, logs and Exec.
4. Run a disposable Helm install/upgrade/rollback/uninstall chain.
5. Run a disposable Argo CD v1/v2/rollback chain and verify operation audit.
6. Verify Loki queries and Alertmanager lifecycle operations with real data.
7. Run the full verification commands below.

```bash
cd backend
PYTHONPATH=. .venv/bin/alembic current
PYTHONPATH=. .venv/bin/pytest -q

cd ../frontend
npm run build
OPSPILOT_E2E_USERNAME=... OPSPILOT_E2E_PASSWORD=... npm run test:e2e
```

Do not place credentials in acceptance documents, screenshots, shell history or test fixtures. Do not remove Headlamp, the persistent Argo CD release, the systemd tunnel definition or the retained Playwright Chromium cache while this checkpoint is active.

## Supporting documents

- [Kubernetes Center Production Guide](KUBERNETES_CENTER_PRODUCTION_GUIDE.md)
- [DaoCloud public image mirror](https://github.com/DaoCloud/public-image-mirror)

