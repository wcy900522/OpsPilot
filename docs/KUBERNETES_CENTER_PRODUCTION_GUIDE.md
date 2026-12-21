# OpsPilot V3.0 Kubernetes Center — Production Guide

Current implementation and acceptance checkpoint: [KUBERNETES_CENTER_IMPLEMENTATION_STATUS_20260722.md](KUBERNETES_CENTER_IMPLEMENTATION_STATUS_20260722.md).

## Source of truth

- Kubernetes objects are read and changed through the target Kubernetes API Server.
- PostgreSQL stores cluster connection configuration, access grants, discovery metadata, Events history and operation audit records only.
- Discovery inventory stores `UID`, name, namespace and `ResourceVersion`; it does not store Kubernetes manifests or Secret values.
- The legacy `/api/k8s-clusters/{id}/sync` endpoint delegates to metadata discovery and no longer writes Kubernetes objects into legacy cache tables.

## Runtime topology

```text
Browser
  -> host Nginx (/api, SSE and WebSocket proxy)
  -> local FastAPI/Uvicorn
       -> PostgreSQL container (configuration and audit)
       -> Kubernetes API Servers (live resources, Watch, Metrics, Logs, Exec)
       -> Helm CLI (ephemeral 0600 kubeconfig)
       -> Argo CD Server REST API (when configured)
```

The host Nginx must preserve `X-Accel-Buffering: no` and long read timeouts for Watch SSE, and WebSocket upgrade headers for Pod Exec.

### High-latency API Servers

Live Kubernetes requests use `KUBERNETES_API_TIMEOUT_SECONDS` (default `60`, allowed range `5-300`). Watch, streaming logs and Exec use their own long-running limits. Raise the default only after measuring the API Server path; repeated `/version`, object GET and PATCH latency above the configured value indicates a network or control-plane problem that must also be corrected.

### Argo CD local tunnel

When the OpsPilot host cannot reach an Argo CD Service through NodePort, LoadBalancer or Ingress, install the supplied host systemd unit:

```bash
sudo bash deploy/systemd/prepare-opspilot-user.sh
sudo cp deploy/systemd/opspilot-argocd-tunnel.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now opspilot-argocd-tunnel.service
systemctl status opspilot-argocd-tunnel.service
```

The unit binds only `127.0.0.1`, reads the encrypted cluster credential through `backend/scripts/kubernetes_port_forward.py`, writes a temporary `0600` kubeconfig and removes it on exit. Configure the OpsPilot Argo CD Server URL as `https://127.0.0.1:18080`. This tunnel is a controlled fallback; a production Ingress or internal LoadBalancer with a trusted certificate remains the preferred topology.

### API Server certificate SAN

`verify_tls=true` is permitted only when the API Server certificate validates for the hostname or IP configured in `api_server`. A CA-valid certificate that omits that endpoint from its Subject Alternative Names is still invalid. Correct the control-plane certificate/SAN or use a matching DNS name; do not suppress hostname validation while claiming TLS verification is enabled.

### Container image mirror fallback in mainland China

When a Docker Hub pull fails because the registry is unreachable or times out, use the [DaoCloud public image mirror](https://github.com/DaoCloud/public-image-mirror) as a fallback and keep the original repository path, tag and preferably digest:

```text
docker.io/library/busybox:stable
  -> docker.m.daocloud.io/library/busybox:stable
```

Other supported upstream registries use their corresponding DaoCloud mirror domains, for example `registry.k8s.io -> k8s.m.daocloud.io`, `quay.io -> quay.m.daocloud.io`, `ghcr.io -> ghcr.m.daocloud.io`, and `gcr.io -> gcr.m.daocloud.io`. Apply rewriting only after the original pull fails, verify the mirror mapping against the upstream project, pin production workloads by digest, and record the resolved digest in deployment evidence. Never substitute an unrelated image merely because it is locally cached.

## Authentication and authorization

- Supported Kubernetes credentials: encrypted Bearer Token and encrypted client certificate/private key.
- Kubeconfig import accepts embedded Token or client certificate data only.
- Kubeconfig `exec`, `auth-provider`, `tokenFile`, certificate file and key file references are rejected.
- API Server and Argo CD endpoints must be HTTPS URLs without embedded credentials, query parameters or fragments.
- Token/certificate fingerprints and expiry diagnostics are non-secret; credential material is never returned by an API.
- Action permissions: `k8s:read`, `k8s:manage`, `k8s:logs`, `k8s:exec`, `k8s:secret_reveal`, `k8s:sync`, `k8s:scope_manage`, `k8s:exec_audit`.
- Cluster and Namespace grants are enforced server-side. Non-admin users without a grant are denied by default.

## Resource behavior

- Lists use Kubernetes pagination and expose `continue` and `ResourceVersion`.
- Watch reconnects with the latest `ResourceVersion`; HTTP 410 triggers a fresh list before reconnecting.
- Secret lists and Watch events contain metadata and key names only. Revealed content requires `k8s:secret_reveal` and responses are marked `no-store`.
- Mutations support dry-run, `ResourceVersion` optimistic concurrency and UID deletion preconditions.
- Node and Pod metrics come from `metrics.k8s.io`. Missing Metrics Server or RBAC is displayed as an explicit degraded state, never as zero usage.

## Auditing and reliability

- Pod Exec stores session and command audit records; no terminal output or Secret value is persisted.
- Helm stores command metadata and a Values SHA-256 only; Values content is not persisted.
- Remote Helm Chart downloads are denied unless their exact HTTPS or OCI origin appears in `HELM_ALLOWED_REPOSITORY_ORIGINS` (for example `https://charts.example.test,oci://registry.example.test`). Plain HTTP and ambient proxy settings are rejected. Configure the approved origins in the backend environment before enabling install or upgrade. Helm can follow redirects and resolve DNS independently, so the deployment network must also restrict outbound traffic to the approved chart repositories and Kubernetes API endpoints; the application allowlist alone does not close DNS rebinding or redirect paths.
- Helm OpenAPI validation stays enabled by default. The explicit `disable_openapi_validation` recovery flag is allowed only after the same Chart and Values pass Dry Run and the control plane fails specifically while downloading OpenAPI; use of the flag is visible in operation audit metadata and does not bypass Kubernetes authentication or authorization.
- Helm hooks stay enabled by default. `skip_hooks` is upgrade-only and reserved for a reviewed recovery where the blocking hook's side effect is already satisfied (for example, an existing initialized Redis Secret) and the identical Chart/Values passed Dry Run. The flag is recorded in operation audit metadata; never use it as a routine latency workaround.
- Argo CD Sync, Refresh and Rollback use the real Argo CD API and write immutable operation outcomes.
- Full CSV exports use a persistent PostgreSQL queue and scan live Kubernetes pagination once. Files are private (`0600`), SHA-256 verified, formula-safe, size/item bounded and removed after retention expiry.
- Export admission is protected by per-user active-task and global queued-task limits. Identical active requests are deduplicated before quota evaluation.
- Queued exports cancel immediately; running exports use cooperative page-boundary cancellation and never publish a partial file. Retried exports create a new task linked to the terminal source task.
- Discovery uses a PostgreSQL transaction advisory lock per cluster.
- Helm and Argo CD use partial unique indexes to prevent concurrent operations against the same release/application.
- Stale running operations are marked failed before a new operation is admitted.
- Argo CD Server deletion is a soft disable so operation audit remains retained.

## Database migrations

The Kubernetes production sequence is `0031` through `0043`. Verify before deployment:

```bash
cd backend
.venv/bin/alembic upgrade head
.venv/bin/alembic current
```

Expected head: `0043_k8s_export_queue_control`.

CSV export queue limits are configurable without code changes:

```text
KUBERNETES_EXPORT_MAX_ITEMS=200000
KUBERNETES_EXPORT_MAX_BYTES=104857600
KUBERNETES_EXPORT_MAX_ACTIVE_PER_USER=3
KUBERNETES_EXPORT_MAX_QUEUED_GLOBAL=100
KUBERNETES_EXPORT_WORKER_BATCH_SIZE=2
```

## Verification

```bash
cd backend
PYTHONPATH=. .venv/bin/pytest -q

cd ../frontend
npm run build
OPSPILOT_E2E_USERNAME=... OPSPILOT_E2E_PASSWORD=... npm run test:e2e
```

E2E expects the local Nginx URL at `http://127.0.0.1` by default. Override with `OPSPILOT_E2E_BASE_URL`.

## External acceptance gates

- A dedicated disposable Helm release is required for destructive install/upgrade/rollback/uninstall acceptance. Existing production releases must not be used.
- Argo CD Sync and Rollback acceptance requires a real non-production Argo CD Server and disposable Application. When none is configured, the UI intentionally reports the truthful unavailable state.
- OIDC refresh and cloud-provider temporary credential exchange require provider-specific adapters and real issuer/cloud test tenants; static Tokens are not represented as those capabilities.
