# Phase 0 Code Change Report

Updated: 2026-09-14. Repository baseline remains `audit-fixes @ 71ca470`; this
report describes uncommitted workspace changes and is not a release approval.

Latest changes and verification: [2026-09-14 continuation](Continuation-2026-09-14.md) and [Phase 0 Gate tracker](Phase-0-Gate-Tracker-2026-09-14.md).
R4 forced password change and R5 pinned HTTP transport are implemented. Existing
Dashboard caching now validates/rebuilds entries and has fault/concurrency/access
tests; audit metadata carries the generated request ID. Full test process:
681 passed with PG/Redis configured; frontend build passed. Historical results
below retain their original dates and do not supersede the latest report.

## Implemented

- Authentication: required JWT claims, immutable `jti`, access-token issuance
  capped at 60 minutes, atomic refresh consumption, Redis token denylist and
  per-user revocation epochs.
- Redis failure behavior: protected environments fail closed; development/test
  may explicitly opt in to fail-open. Login failure handling uses account and
  trusted-client-IP state with 1/2/5/10/30-second progressive backoff.
- Login brute-force threshold crossing emits one structured `security.alert`
  log event per account/IP scope, without logging the account or IP value.
  This provides an event for the log collector; production collection and
  notification routing are still deployment work.
- Proxy trust: forwarded client IP headers are accepted only from configured
  `TRUSTED_PROXY_CIDRS`; otherwise the socket peer is used.
- Users/RBAC: 12-72 UTF-8-byte password policy; Pydantic request bodies;
  independent `user:disable`, `user:assign_role` and `user:reset_password`
  permissions; role hierarchy and last-admin protection; security changes
  revoke existing sessions.
- Administrative resets generate a 24-byte temporary password server-side,
  revoke the target's existing sessions, require password change on next login,
  and return the one-time value with `Cache-Control: no-store`. The UI reveals
  it in a separate one-time dialog; initial user creation still accepts an
  administrator-provided initial password.
- RBAC administration now uses strict Pydantic bodies for role create/update,
  role-permission replacement and permission creation. Unknown fields are
  rejected; role updates cannot mutate role code or built-in status, and
  permission IDs require JSON integers.
- Operation audit records now attach redacted, bounded `before/after` snapshots
  for user and role administration plus resource-grant mutations. Snapshots are
  attached only after commit. Password reset records only the rotation and
  forced-change state; neither temporary passwords nor hashes enter the audit
  record. Other write domains still need their own allowlisted snapshots.
- Cloud-account create/update/delete/connection-test now also attach allowlisted
  state snapshots. They include no plaintext or encrypted credential fields.
- Kubernetes access-grant create/delete now attach allowlisted cluster,
  namespace, subject, status and expiry snapshots. Free-text grant notes are
  excluded from the operation audit. ArgoCD Server create/update/disable and
  successful connection testing attach endpoint/TLS/cluster/state snapshots,
  excluding tokens, token fingerprints and CA content. Kubernetes resource,
  ArgoCD application and release mutations still need coverage. Helm lifecycle
  success now attaches its controlled operation result summary, keeping values
  only as SHA-256 and omitting commands, runner errors and kubeconfig.
- Generic Kubernetes resource create/patch/delete/scale/restart writes now
  attach stable target and action facts plus manifest/patch SHA-256 only. Raw
  resource responses, Secret/ConfigMap content, labels and annotations are not
  copied into unified operation audit.
- ArgoCD application refresh/sync/rollback attaches only controlled-operation
  identity and state. Application-release create/update/rollback attaches
  allowlisted release state; ArgoCD request/result/error content and release
  notes, reasons and arbitrary config are excluded.
- Kubernetes export task create/cancel/retry attaches allowlisted task state;
  free-form filters, server file details, errors and exported content are not
  copied into unified operation audit.
- System-dictionary create/update no longer accepts a raw dictionary. Strict
  schemas reject unknown/blank fields and update only explicit fields;
  dictionary audit snapshots omit free-form values and descriptions.
- Monitoring and log-provider external reads now use bounded retry plus a
  per-process circuit breaker. Retries are read-only by default; notification
  and other POST operations are not retried automatically.
- Cloud inventory collection retries bounded transport failures before it writes
  region catalogues or resources, so a successful retry cannot duplicate the
  persistence phase. Authentication and provider business errors remain fail-fast.
- Kubernetes Gateway retries only safe reads after transient upstream failures;
  mutating Kubernetes operations remain single-attempt to avoid duplicated state
  changes.
- Kubernetes safe reads now open a per-cluster, process-local circuit after
  repeated final failures. Writes do not participate in that circuit.
- Platform logs now use an allowlisted JSON formatter. HTTP completion records
  contain a generated request ID, authenticated numeric user ID when available,
  method, route template, status and latency;
  raw URLs, query strings and request bodies are not added. The private backend
  `GET /metrics` endpoint exports process-local Prometheus request counters and
  latency histograms with bounded labels, while the browser-facing nginx proxy
  returns 404 for `/metrics`.
- Automation-script create/update/delete snapshots retain metadata and a SHA-256
  content fingerprint only; command bodies are not copied into operation audit.
- Automation: explicit all-or-nothing resource authorization, non-empty scopes,
  server-side script risk evaluation, approval separation, immutable approval
  fingerprint, execution/approval-permission rechecks, and both execution audit
  records on failures. Due schedules are claimed as one locked batch before
  dispatch so another worker cannot pick stale due rows after an in-loop commit;
  schedules without a creator or with invalid cron are disabled and removed from
  the retry queue rather than repeatedly failing or borrowing an admin identity.
  Execution history and output are object-scoped: non-admin viewers only see
  executions they triggered, while administrators retain the full view.
- WebSocket: typed subscription messages, release ownership checks, Kubernetes
  cluster/namespace checks, token rechecks, close code 1008 on unauthorized
  subscriptions, complete disconnect cleanup and private-event delivery repair.
- nginx templates: login `limit_req`, security headers and TLS template checks.
- Sensitive Pod log GET auditing now covers `/logs`, `/logs/stream` and
  `/logs/download`; the actual ASGI middleware paths pass focused tests. This
  does not claim a live Kubernetes audit-table verification.
- Runtime health: database-bootstrap errors now abort lifespan startup;
  `/api/health/live` is process liveness and `/api/health/ready` checks the
  database off the event loop. The existing `/api/health` remains a readiness
  alias. Docker and Kubernetes deployment guidance use the separate endpoints.
- Scheduled FinOps work is fail-closed unless `FINOPS_SCHEDULER_ACTOR_ID`
  explicitly names an active administrator/service account. Its queued payload
  records that it was scheduler-initiated, preventing the former silent choice
  of an unrelated administrator as the audit actor.
- Compose now separates the singleton APScheduler process from API containers:
  API runs with `SCHEDULER_ENABLED=false`, while the new scheduler runner starts
  after API readiness and stops cleanly on process termination. The scheduler
  skips Alembic because the API is the sole migration gate.
- The backend image now starts `scripts.run_api`, which execs Uvicorn with the
  validated `WEB_CONCURRENCY` setting (Compose default 2). This changes only
  API worker count; it never starts APScheduler.
- Twenty-one pure synchronous API database handlers now use regular `def` so
  FastAPI executes them in its worker pool. An AST test prevents a routed
  no-`await` async handler from directly using the synchronous session again.
- Monitoring application and Kubernetes object lists now batch their related
  object counts with grouped queries, preserving response shapes while avoiding
  per-row count queries.
- FinOps bill reconciliation now batches per-account product/resource aggregates
  and candidate snapshots, so account count no longer multiplies SQL queries.
- Platform cloud-sync health now batches candidate sync-task reads for all cloud
  accounts and selects each latest run in memory, preserving status semantics
  without one query per account.
- Structured request-completion logs include a stable allowlisted `error_code`
  for handled application, validation, HTTP and unexpected failures, without
  recording exception text or request data.
- Cloud cost synchronization preloads existing monthly product rows by account
  and product name, removing its per-product lookup loop.
- Cloud Provider list statistics now use three provider-level grouped counts,
  avoiding one account/resource/region count query per supported provider.
- Resource inventory now declares case-expression indexes for the established
  case-insensitive cloud/type filters, with a separate `0005` migration.
- The unsupported credential key-rotation API now fails closed instead of
  returning a false-success empty result.
- CI platform base URLs now pass through the shared SSRF guard when created or
  updated.

## Compatibility / Rollback

- Existing `/auth/change-password` remains; `/users/me/change-password` aliases
  the same operation. Existing clients must obtain a new token after rollout.
- `POST /users/{id}/reset-password` no longer accepts a caller-selected
  password. Clients send an empty JSON object and must securely deliver the
  returned `temporary_password`; old clients sending `password` receive 422.
- Existing pending automation approvals created before the approval fingerprint
  change must be resubmitted.
- Production migrations, credential rotation and Git history rewriting were not
  performed. The subsequent R4 change adds a model field and migration `0004`;
  deploy the reviewed schema change before releasing code that requires it.
  Rollback must preserve unrelated dirty changes; do not drop the reset marker
  while restricted accounts still need it. Review schema rollback with the DBA.

## Verification

- Backend full regression: **558 passed**, 10 Pydantic deprecation warnings,
  4m18s. Report: `evidence/opspilot-phase0-full-regression-final.xml`.
- Authentication targeted suite: **167 passed**, 19.80s. Report:
  `evidence/opspilot-phase0-node1.xml`.
- Automation/WebSocket targeted suite: **119 passed**, 17.35s. Report:
  `evidence/opspilot-phase0-node2.xml`.
- Frontend `npm run build`: passed, 2540 modules transformed; existing Rollup
  PURE-comment warnings only.
- 2026-09-14 automation authorization/approval/risk/schedule regression after
  batch-claim hardening: **79 passed, 2 skipped** on isolated SQLite. The skipped
  tests require PostgreSQL row locks; a PG test URL was not configured in this
  run. Evidence: `evidence/opspilot-s2-scheduler-claim-20260914.xml`.
- 2026-09-14 execution-history/logs object-authorization API regression:
  **81 passed, 2 skipped, 10 existing Pydantic warnings** using test
  SQLite/FakeRedis. The two skipped row-lock tests require PostgreSQL. Evidence:
  `evidence/opspilot-s2-execution-visibility-20260914.xml`.
- 2026-09-14 P1-05 privilege-management audit regression: **39 passed, 10
  existing Pydantic warnings**. It includes a real RBAC route through the audit
  middleware and redaction coverage. Evidence:
  `evidence/opspilot-p1-05-audit-change-20260914.xml`.
- 2026-09-14 N-7 runtime-health regression: **5 passed, 10 existing Pydantic
  warnings**. It covers liveness, database readiness failure and refusing
  startup after bootstrap failure. Evidence:
  `evidence/opspilot-n7-runtime-health-20260914.xml`.
- 2026-09-14 N-6 FinOps scheduler-identity regression: **8 passed**. It covers
  absent/invalid actor configuration and explicit active-admin attribution.
  Evidence: `evidence/opspilot-n6-scheduler-identity-20260914.xml`.
- Repository nginx config and TLS template `nginx -t`: passed. TLS check used a
  one-day self-signed certificate in `/tmp`; this is not production TLS.
- Native nginx was reloaded from `deploy/nginx/cloudcmdb.conf` after `nginx -t`.
  The native site is deliberately loopback-only until HTTPS is deployed.

## 2026-09-11 continuation: live terminal revocation

Changes are applied directly to the existing project. No new environment,
service startup, migration or deployment was performed.

- SSH now rechecks current account status, `ops:terminal_connect`, resource
  existence, session ownership and the per-resource `terminal` grant when the
  WebSocket attaches. A second socket cannot replace an attached SSH socket.
- SSH and Pod Exec recheck token expiry/revocation and fresh database permissions
  before accepting each input message. Pod Exec includes cluster/namespace scope.
- Idle sessions have an independent five-second authorization monitor; output
  pumps share that check interval. Redis/database authorization failures stop
  the session (subject to the existing explicit development fail-open setting).
- A failed check closes the browser with code 1008, cancels and awaits both
  pumps, and releases the upstream connection. Normal disconnect and handler
  cancellation also clean up child tasks. Pod Exec records the revocation reason.
- SSH releases its remote channel before writing closure audit records, and
  closes its database session even when audit persistence fails. Pod Exec
  closes the browser even if its final audit update fails.

The five-second interval is polling, not instantaneous distributed revocation;
actual teardown also depends on event-loop scheduling and upstream close time.
Closing a transport does not guarantee termination of detached remote processes.
Live SSH/Kubernetes server behavior and production WSS remain unverified.


Continuation verification: **597 passed, 2 skipped in 258.06s**, including all
41 new live-terminal tests. This run used the existing Python environment with
SQLite/FakeRedis and simulated remote transports. PostgreSQL row-lock and real
Redis reconnect tests were skipped. See `Security-Test-Report.md` and
`evidence/opspilot-live-terminal-regression-20260911.xml`.


## 2026-09-11 audit R1–R3 implementation

- Kubernetes HTTP/Pod Exec audit IPs now use the shared trusted-proxy parser.
- Pure ASGI audit capture preserves responses and records bounded, sanitized
  JSON error details, including streamed JSON errors and validation responses.
- Durable private outbox files replace the dropping RAM queue. Failed batches
  retry, startup replays pending records, shutdown drains or retains them, and
  a file lock serializes local consumers. Deleted actors cannot permanently
  poison queued records via a stale user foreign key.
- Added outbox directory/timeout settings and persistent-volume/image-directory
  configuration. These files were updated only; deployment was not performed.
- Verification: **104 targeted passed; 647 full-suite passed, 2 skipped**.
  Details and limitations: `Audit-Reliability-2026-09-11.md`.
- SSH host-key setup now rejects unknown hosts by default and fails closed when
  the known-hosts store cannot be loaded.
