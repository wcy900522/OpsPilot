# Phase 0 Security Test Report

Updated: 2026-09-14.

Latest full process: **681 passed, 0 skipped, 11 warnings, 277.95s**, existing
PostgreSQL/Redis configured; frontend build passed. Shared fixtures use these
services, but legacy tests with local SQLite engines still do not. Full commands,
failure resolution and evidence: [2026-09-14 report](Continuation-2026-09-14.md).
The tables below are historical milestone evidence.

After that full run, the N-4 sensitive Pod log path matcher was changed and its
three actual ASGI middleware routes were tested separately: **3 passed**. This
focused run is recorded at [JUnit](evidence/opspilot-audit-n4-focused-20260914.xml);
it is not included in the 681-test total. See the [Gate tracker](Phase-0-Gate-Tracker-2026-09-14.md)
for remaining staging, operations and sign-off evidence.

S4 was then tightened so brute-force threshold crossings emit one redacted
`security.alert` log event per account/IP scope. The full authentication
hardening file passed: **26 passed** at
[JUnit](evidence/opspilot-auth-alert-targeted-20260914.xml). Production log
collection and notification delivery are not covered by this local test.
An additional combined run of `test_auth_hardening.py` and
`test_phase0_auth_completion.py` stalled before producing a pytest summary and
was interrupted; it is not counted as a passing run. The isolated auth suite
above completed successfully.

S3 RBAC request validation: **7 passed** (six new HTTP cases plus the existing
anonymous-route 401 baseline), 10 existing Pydantic deprecation warnings. The
sandboxed TestClient stalled on both the new request and the existing baseline;
the focused run completed outside the sandbox with test SQLite/FakeRedis after
approval. Evidence: [JUnit](evidence/opspilot-rbac-request-schemas-20260914.xml).

S3 generated temporary password: **4 service/policy tests passed** and **2
HTTP route tests passed** using test SQLite/FakeRedis. Coverage verifies policy
compliance, old-session revocation, the forced-change marker, no-store headers,
and rejection of caller-chosen passwords without mutation. JUnit evidence:
[service/policy](evidence/opspilot-s3-generated-temp-password-unit-20260914.xml),
[HTTP routes](evidence/opspilot-admin-temp-password-20260914.xml). Frontend
production build passed (2543 modules); no live browser reset flow was run.

S2 automation follow-up: due schedules are now claimed in one transaction before
dispatch; legacy schedules without a creator or with invalid cron are disabled
instead of being repeatedly retried. Authorization, approval integrity, risk
assessment and scheduler regression: **79 passed, 2 skipped** on isolated
SQLite ([JUnit](evidence/opspilot-s2-scheduler-claim-20260914.xml)). Both skips
are PostgreSQL row-lock concurrency tests; `TEST_DATABASE_URL` was unset for
this run. The newly added competing-worker schedule-claim test therefore still
needs the PostgreSQL test environment. No remote hosts were contacted.

S2 execution history/output access: a non-admin with
`automation_execution:view` now sees only its own `triggered_by` executions;
requests for another user's logs return 404, while administrators retain the
full incident-response view. API and service regression: **81 passed, 2
skipped, 10 existing Pydantic warnings** under test SQLite/FakeRedis
([JUnit](evidence/opspilot-s2-execution-visibility-20260914.xml)). The sandbox
TestClient stalled; the approved outside-sandbox run completed. The two skips
require PostgreSQL row locks. No remote host was contacted.

P1-05 privilege-management audit changes: the operation middleware now records
redacted, bounded before/after snapshots for user administration, RBAC role and
permission changes, and resource-grant changes. Reset-password snapshots record
only rotation/forced-change state. The focused regression including an actual
RBAC route through the middleware completed **39 passed, 10 existing Pydantic
warnings** under test SQLite/FakeRedis ([JUnit](evidence/opspilot-p1-05-audit-change-20260914.xml)).
Cloud account, automation, Kubernetes and other write domains are not covered
by this run, so it is not a complete P1-05 closure.

Cloud-account P1-05 extension: create/update/delete/connection-test snapshots
exclude AccessKey, Secret and ciphertext; focused regression **2 passed**
([JUnit](evidence/opspilot-p1-05-cloud-account-audit-20260914.xml)).

Automation-script P1-05 extension: script write snapshots contain a length and
SHA-256 fingerprint rather than command content; risk-update regression remains
green. Focused result: **2 passed, 10 existing Pydantic warnings**
([JUnit](evidence/opspilot-p1-05-automation-script-audit-20260914.xml)).

Automation job/schedule P1-05 extension: job target scopes and parameters are
audited by SHA-256 fingerprint only; job and schedule mutations retain
allowlisted state snapshots. Focused result: **6 passed**
([JUnit](evidence/opspilot-p1-05-automation-job-schedule-audit-20260914.xml)).

Automation execution/approval P1-05 extension: execution and approval changes
record metadata, status and SHA-256 input/target fingerprints only. Focused
result: **19 passed, 2 skipped**; skips are existing PostgreSQL row-lock cases
([JUnit](evidence/opspilot-p1-05-automation-execution-audit-20260914.xml)).

Kubernetes-access-grant P1-05 extension: access-grant create/delete changes
record allowlisted cluster, namespace, subject, status and expiry snapshots;
untrusted free-text notes are omitted. Focused regression **48 passed, 4.38
seconds** under temporary SQLite/FakeRedis
([JUnit](evidence/opspilot-p1-05-k8s-access-audit-20260914.xml)). Kubernetes
resource, Helm, ArgoCD and release write paths remain outside this coverage.

ArgoCD-server P1-05 extension: server create/update/disable and successful
connection-test changes record allowlisted endpoint, TLS, cluster and state
snapshots. Tokens, token fingerprints and CA certificate content are omitted.
Kubernetes access/ArgoCD/audit regression **56 passed, 4.80 seconds** under
temporary SQLite/FakeRedis
([JUnit](evidence/opspilot-p1-05-k8s-argocd-audit-20260914.xml)). Kubernetes
resource, Helm, ArgoCD application and release write paths remain open.

Helm-lifecycle P1-05 extension: successful install/upgrade/rollback/uninstall
changes attach the existing controlled operation's allowlisted result summary.
Values bodies, command text, runner errors and kubeconfig are omitted; only the
values SHA-256 fingerprint is retained. Kubernetes write/audit regression
**70 passed, 5.67 seconds** under temporary SQLite/FakeRedis
([JUnit](evidence/opspilot-p1-05-k8s-write-audit-20260914.xml)). Kubernetes
resource, ArgoCD application and release write paths remain open.

Generic-Kubernetes-resource P1-05 extension: create/patch/delete/scale/restart
changes retain stable target facts and manifest/patch SHA-256 fingerprints only.
Arbitrary resource responses, Secret/ConfigMap content, labels and annotations
are not copied. Kubernetes gateway/access/Helm/ArgoCD/audit regression **96
passed, 5.95 seconds** with MockTransport plus temporary SQLite/FakeRedis
([JUnit](evidence/opspilot-p1-05-k8s-resource-audit-20260914.xml)). ArgoCD
application and release write paths remain open.

ArgoCD-application and application-release P1-05 extension: refresh/sync/
rollback attach only operation identity, action, state and duration; application
release create/update/rollback attach allowlisted release-state snapshots.
ArgoCD request/result/error content and release notes, rollback reasons and
free-form config are omitted. Kubernetes export task create/cancel/retry snapshots
exclude free-form filters, server file details, errors and exported content.
Cross-domain audit regression **134 passed, 14.87 seconds** with temporary
SQLite/FakeRedis and MockTransport
([JUnit](evidence/opspilot-p1-05-cross-domain-audit-20260915.xml)). This is
code-level coverage, not an inventory of every remaining write route or a
deployed audit-table verification.

P2-06 system-dictionary extension: the remaining mounted raw-dict create/update
endpoints now use strict Pydantic models and preserve omitted update fields.
Dictionary audit snapshots exclude free-form values and descriptions. Combined
system/Kubernetes/release audit regression **138 passed, 10.62 seconds** under
temporary SQLite/FakeRedis and MockTransport
([JUnit](evidence/opspilot-p1-05-and-p2-06-audit-20260915.xml)).

P2-08 resource-filter extension: expression indexes now cover the existing
`lower(cloud_type)` and `upper(resource_type)` compatibility predicates, with a
new migration rather than a historical inventory rewrite. SQLite verification
passed **2 tests, 23 deselected, 16.72 seconds**
([JUnit](evidence/opspilot-p2-08-expression-indexes-20260915.xml)). PostgreSQL
migration execution and plan baselines remain outstanding.

P2-17 credential-rotation extension: the previously empty `rotate_key()` result
now fails closed with `NotImplementedError`, so callers cannot mistake it for a
successful rotation. The P2-08/P2-17 regression passed **3 tests, 46 deselected,
18.51 seconds** ([JUnit](evidence/opspilot-p2-08-p2-17-followup-20260915.xml)).
This is not a replacement for the required transactional rotation procedure.

P2-19 CI URL extension: CI platform create/update now invoke the existing
SSRF URL guard before storing a base URL. The focused create/update call-path
regression passed **1 test, 35 deselected, 1.25 seconds**
([JUnit](evidence/opspilot-p2-19-ci-url-guard-20260915.xml)). Kubernetes private
API endpoints require a separate allowlist design and are not covered.

P2-18 SSH host-key extension: unknown hosts are rejected by default and a
`known_hosts` read failure now aborts policy setup instead of falling through to
automatic trust. Focused result: **2 passed in 0.18 seconds**
([JUnit](evidence/opspilot-p2-18-ssh-host-key-20260915.xml)); no real SSH host
was contacted, and production enrollment/host-key-change approval remains open.

P2-20 local-target extension: automation target validation uses `ipaddress`,
including IPv4-mapped IPv6 normalization, and normalizes localhost spelling.
Focused result: **5 passed, 15 deselected, 0.28 seconds**
([JUnit](evidence/opspilot-p2-20-local-target-20260915.xml)); no SSH connection
was opened.

P1-17 external-read resilience extension: monitoring and log-provider reads
retry bounded transient transport/5xx failures and open a per-process circuit
after three final failures. Webhook/write POSTs are not automatically retried.
Focused result: **20 passed, 10 existing Pydantic warnings, 10.13 seconds**
([JUnit](evidence/opspilot-p1-17-external-resilience-20260915.xml)). This does
not provide a cross-replica breaker, provider-wide fallback or production outage
exercise.

P1-17 cloud-collection extension: region/inventory reads now retry only bounded
transport-style failures before any local region or resource write. Two retries
use 250ms and 500ms delays; provider authentication/response failures do not
retry. Narrow result: **2 passed, 22 deselected, 17.47 seconds**
([JUnit](evidence/opspilot-p1-17-cloud-sync-retry-20260915.xml)). SDK-specific
rate-limit classification, checkpoint/resume, cross-process breaker and live
provider outage validation remain open.

P1-17 Kubernetes extension: gateway GET/HEAD/OPTIONS requests retry 5xx and
transport failures at 200ms/400ms intervals, up to three attempts. Client errors
and all writes remain single-attempt. Gateway/external-dependency result: **46
passed, 10 existing Pydantic warnings, 10.30 seconds**
([JUnit](evidence/opspilot-p1-17-kubernetes-read-retry-20260915.xml)). This uses
MockTransport only; cluster-level circuit breaking, real API-server failures and
write recovery are not covered.

Kubernetes safe reads now also have a process-local circuit keyed by cluster API
address: three final failures open it for 30 seconds, while any reachable
response resets only that cluster's state. Gateway result: **47 passed, 10
existing Pydantic warnings, 10.08 seconds**
([JUnit](evidence/opspilot-p1-17-kubernetes-circuit-20260915.xml)). Circuit
state remains per worker; there is no shared half-open coordination or live
cluster outage test.

P1-18 observability extension: root handlers now produce JSON logs with a
generated request ID; completed HTTP requests add only method, route template,
status and latency. `GET /metrics` produces process-local Prometheus request
counter/histogram data without request IDs, users, query strings or raw paths.
The browser-facing nginx proxy returns 404 for that endpoint; a trusted private
collector must scrape the backend service directly. Focused result: **22
passed, 10 existing Pydantic warnings, 9.84 seconds**
([JUnit](evidence/opspilot-p1-18-structured-logging-20260915.xml)). This is not
cross-worker aggregation, log collection, OpenTelemetry tracing, dependency
telemetry, alerting or a production scrape exercise.

After successful authentication, the request-completion JSON event now includes
only the numeric `user_id`; unauthenticated events omit it. Usernames and
credentials are not added to logs. Auth/log regression: **60 passed, 10 existing
Pydantic warnings, 11.29 seconds**
([JUnit](evidence/opspilot-p1-18-authenticated-log-20260915.xml)). This does not
provide cross-service tracing, collection or production alert verification.

Controlled failures now add only a stable `error_code` to the request-completion
event: application exceptions keep their code, while validation, HTTP and
unexpected failures use fixed classifications. The formatter continues to omit
exception text and request data. Regression: **60 passed, 10 existing Pydantic
warnings, 11.16 seconds** ([JUnit](evidence/opspilot-p1-18-error-code-20260915.xml)).

P1-03 scheduler-process extension: Compose now runs one dedicated scheduler
service after the API health gate. API containers force `SCHEDULER_ENABLED=false`;
the scheduler forces it true and skips migrations so it cannot race the API
migration gate. Its runner handles termination by calling the existing scheduler
shutdown path. Focused result: **30 passed, 10 existing Pydantic warnings, 9.20
seconds** ([JUnit](evidence/opspilot-p1-03-and-p1-18-20260915.xml)); the Compose
structure was parsed locally. No containers, migrations, multi-worker competition
or production orchestration was exercised.

P1-02 API-worker extension: the backend image now starts a bounded Uvicorn
worker command from `WEB_CONCURRENCY` (1–16; Compose default 2). The command
only serves HTTP; the isolated scheduler service owns scheduled work. Combined
worker/scheduler/observability result: **31 passed, 10 existing Pydantic
warnings, 9.14 seconds**
([JUnit](evidence/opspilot-p1-02-p1-03-p1-18-20260915.xml)). No image build,
two-worker container run, load test, connection-pool sizing or production scale
exercise was performed.

P1-01 synchronous-route extension: 21 routed handlers with no `await` and
direct synchronous SQLAlchemy session calls now use normal `def`, allowing
FastAPI to run them in its thread pool. An AST regression gate rejects any new
routed async handler of that form. Focused result: **82 passed, 10 existing
Pydantic warnings, 15.49 seconds**
([JUnit](evidence/opspilot-p1-01-sync-api-routes-20260915.xml)). Mixed async
routes that still perform synchronous database calls, AsyncSession migration,
PostgreSQL slow-query and load testing remain outside this result.

P1-10 monitoring query extension: application environment counts are now one
grouped query per page, and Kubernetes namespace/deployment/service/ingress
counts are grouped by the page's cluster IDs rather than queried per row.
Focused result: **24 passed, 10 existing Pydantic warnings, 11.60 seconds**
([JUnit](evidence/opspilot-p1-10-monitoring-n-plus-one-20260915.xml)). The
regression asserts three SQL statements for a three-application page; it does
not cover other service loops, relationship preloading, PostgreSQL plans or load.

P1-10 FinOps reconciliation extension: product totals/counts and resource totals
are grouped by account, while all candidate snapshots are fetched once and the
latest row per account is selected in memory. This replaces four queries per
account with four queries total. FinOps/monitoring query result: **25 passed in
7.32 seconds** ([JUnit](evidence/opspilot-p1-10-batched-reconciliation-20260915.xml)).
The two-account regression asserts four SQL statements; PostgreSQL plans,
concurrency and unrelated service loops remain open.

P1-10 platform-health extension: cloud-sync health reads all accounts and their
candidate sync tasks in two statements, then selects each account's latest task
in memory using the existing ordering. The three-account SQL-listener regression
passed **6 tests, 10 existing Pydantic warnings, 7.32 seconds**
([JUnit](evidence/opspilot-p1-10-cloud-health-batch-20260915.xml)); it is SQLite
coverage and does not replace PostgreSQL plan or capacity validation.

P1-10 cloud-cost extension: monthly cost sync prefetches existing product rows
for the requested accounts and billing cycle, then updates or creates rows from
an in-memory `(account_id, product_name)` index. The focused regression passed
**3 tests in 3.40 seconds** ([JUnit](evidence/opspilot-p1-10-cloud-cost-batch-20260915.xml))
and asserts two SELECT statements for accounts and existing costs; it does not
exercise live provider billing APIs or PostgreSQL load.

P1-10 provider-list extension: account, active-resource and enabled-region
counts are grouped by provider instead of counted separately for every supported
cloud. The four-query SQL-listener regression passed **4 tests in 8.94 seconds**
([JUnit](evidence/opspilot-p1-10-provider-list-batch-20260915.xml)); it does not
replace PostgreSQL plan analysis or live provider validation.

N-7 runtime health: `/api/health/live` is dependency-free process liveness;
`/api/health/ready` (and compatibility path `/api/health`) verifies database
readiness and returns 503 without connection details when unavailable. Lifespan
bootstrap failure now aborts startup. Focused regression: **5 passed, 10
existing Pydantic warnings** ([JUnit](evidence/opspilot-n7-runtime-health-20260914.xml)).
This does not cover real container orchestration, dependency backoff/circuit
breaking or graceful shutdown.

N-6 FinOps scheduler identity: daily tasks now require an explicitly configured
active-admin/service-account ID and otherwise are not enqueued. Eight focused
tests passed, including absent, missing, inactive and non-admin configuration
plus successful explicit attribution ([JUnit](evidence/opspilot-n6-scheduler-identity-20260914.xml)).
This does not establish a platform-wide machine-account/scope model.

## Environment

- PostgreSQL 16 test container `opspilot-phase0-pg-20260908`, loopback port
  `55432`, database `opspilot_phase0_test`.
- Redis 7 test container `opspilot-phase0-redis-20260908`, loopback port
  `56379`, isolated Redis DB 15.
- Test commands set `APP_ENV=test`, `AUTH_SECURITY_FAIL_OPEN=false`,
  `JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60`, `TEST_DATABASE_URL` and
  `TEST_REDIS_URL`. No production database or volume was used.

## Results

| Suite | Result |
|---|---|
| Phase 0 auth/user/IP | 167 passed |
| Automation/WebSocket/K8s | 119 passed |
| Full backend regression | 558 passed |
| Frontend build | Passed |
| nginx config | HTTP and TLS templates passed `nginx -t` |
| Native nginx limiter | 11 invalid requests returned `422`, request 12 returned `429` |
| Native nginx UI | Synthetic viewer/operator/admin permission checks passed; no mobile horizontal overflow |

Coverage includes brute-force dimensions and backoff, malformed/forged proxy
headers, token expiry/claims/logout/refresh races, Redis failure policy,
password boundaries, role and resource grants, automation target scope/risk /
approval rechecks, WebSocket object authorization/subscription cleanup and K8s
namespace scope.

## Limitations

- Full legacy test suite still has a SQLite fast path in CI; the Phase 0 security
  suites and full regression above were run against PostgreSQL/Redis containers.
- This report's original HTTP-only observation is superseded by the 2026-09-16
  deployment record: nginx now serves public 80/443, redirects HTTP to HTTPS,
  and an unauthenticated WSS handshake reached `101` before the application
  correctly rejected it. Real authorized WSS/terminal/Kubernetes sessions still
  need runtime acceptance.
- No live cloud credential rotation, cloud-side incident investigation, Git
  history rewrite, external TLS scan or production staging WSS test was done.


## 2026-09-11 existing-project regression

- Command from `backend/`: `APP_ENV=test .venv/bin/python -m pytest tests/ -q --junitxml=../docs/security/phase-0/evidence/opspilot-live-terminal-regression-20260911.xml`.
- Result: **597 passed, 2 skipped, 11 warnings, 258.06 seconds**.
- Includes **41 new live-terminal regression tests**, all passed, with actual
  handlers/auth/grant checks and simulated SSH/Kubernetes transports.
- Existing Python environment, temporary SQLite fixtures and FakeRedis; no new
  environment/service was started. The sandbox attempt stalled and was stopped;
  approved execution outside the sandbox completed successfully.
- Skips: `test_concurrent_approvals_execute_exactly_once` (PostgreSQL row locks)
  and `test_real_redis_reconnect_keeps_revocations` (real Redis required).
- Evidence: `evidence/opspilot-live-terminal-regression-20260911.xml`.
- `git diff --check` passed. Frontend was unchanged in this continuation.

The new suite covers live-session logout/user revocation, account disable,
permission/scope removal, expiry, Redis/database failure, pending-session access
checks, normal input, disconnect/cancellation cleanup and audit-write failure.
Idle-monitor tests shorten the interval for deterministic, fast verification;
the implementation uses five seconds. These simulated-transport tests do not
constitute live SSH/Kubernetes/WSS deployment verification.


## 2026-09-11 audit R1–R3 continuation

- Targeted audit/IP suite: **104 passed**, 10 Pydantic warnings, 8.98s.
- Full backend suite: **647 passed, 2 skipped**, 11 warnings, 236.45s.
- Skips still require PostgreSQL row locks and real Redis respectively.
- Existing Python environment; temporary outbox files, SQLite/FakeRedis and
  in-process ASGI requests. No new services, production migration or restart.
- Evidence: `evidence/opspilot-audit-r1-r3-targeted-20260911.xml` and
  `evidence/opspilot-audit-r1-r3-full-20260911.xml`.
- Compose YAML/persistent outbox mapping and `git diff --check` passed.
- See `Audit-Reliability-2026-09-11.md` for capture limits, at-least-once replay,
  disk-failure limitations and deployment settings.
