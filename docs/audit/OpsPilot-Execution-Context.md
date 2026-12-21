# OpsPilot Execution Context

Updated: 2026-09-22 (Asia/Shanghai).

## Latest continuation — 2026-09-22

The legacy Kubernetes credential-audit helper now delegates to the shared
trusted-proxy IP resolver. Directly exposed backends ignore forgeable forwarded
headers, while configured trusted proxy hops retain the right-most untrusted
client address; the legacy route is covered by the same resolver regression as
Kubernetes Center HTTP and WebSocket paths. CI/CD read paths now derive the
caller's FinOps/Application Center application scope before pipeline or release
SQL count/pagination, detail lookup and release statistics. Scoped users cannot
read unbound CI records; global CI platform metadata is limited to administrators
and operators. Focused application, FinOps, audit, Kubernetes, client-IP and
CI/CD regression passed **226 tests** with **10 warnings** in 6.16s under
`APP_ENV=test`; `git diff --check` passed. This is local fixture evidence only;
production proxy topology, role assignments and CI-provider behavior still
require environment acceptance.

Application Center mutation audit coverage now includes application lifecycle,
environments, pipeline attachment, monitoring integrations and environment
resource bindings. Each successful local commit appends a unified, allowlisted
before/after snapshot. Repository and access URLs, tags, descriptions,
monitoring endpoints, tokens and integration configuration are excluded; a
binding records only relationship IDs, type/relation and a Namespace-presence
marker. Application-release snapshots likewise exclude version, branch, build
number, notes and deployment configuration. Reassigning an already attached pipeline now additionally requires the
caller's application scope for its current application, so an editor of one
application cannot detach a pipeline from another application by attaching it
to their own. Monitoring-integration connection probes now likewise audit the
committed safe connection state on both success and failure; network targets
and transport details remain excluded. Focused application, FinOps-name-mapping and operation-audit
regression passed **140 tests** with **10 warnings** in 5.45s under
`APP_ENV=test`; `git diff --check` passed. This is local fixture evidence;
production role assignments, audit delivery and CI-provider behavior remain
environment acceptance work.

The Kubernetes Secret reveal route now appends a minimal audit fact after a
successful, authorized reveal. It retains the cluster ID, resource type and
action outcome only; the Secret name, Namespace, keys and values are excluded.
Manual Kubernetes discovery and event-history collection now also append
committed action facts. Discovery retains only run/cluster IDs, trigger,
status, duration and aggregate count/error-type totals; event collection
retains only cluster ID and aggregate counters. Neither path copies resource
names, Namespaces, Event bodies or remote error detail. Focused
Kubernetes/application/FinOps/operation-audit regression passed **146 tests**
with **10 warnings** in 5.30s under `APP_ENV=test`; `git diff --check` passed.
This is local fake-gateway evidence and does not constitute production
Kubernetes or audit-delivery acceptance.

Monitoring and application-local audit now obey the same post-revocation
boundary. Monitoring summary and Prometheus metric generation receive the
caller's cloud/Kubernetes target scope, so their resource counts, health items
and query selectors do not reveal an associated target after its grant is
withdrawn. Bind/unbind audit records retain only relationship IDs, type,
relation and a Namespace-presence marker; target names, IPs, account metadata
and Namespace text are excluded, so historical audit cannot bypass the live
resource scope. Focused application, FinOps-name-mapping and operation-audit
regression passed **137 tests** with **10 warnings** in 11.26s under
`APP_ENV=test`; `git diff --check` passed. This is local fixture evidence;
production identities, grants and external monitoring behavior remain subject
to environment acceptance.

The same target-resource boundary now covers existing relationships, not just
candidate selection and creation. Environment binding lists and application
topology pass cloud-resource and Kubernetes scopes into their binding queries,
so an application reader cannot obtain an already-associated resource's IP or
runtime metadata after that target grant has been removed. Unbinding resolves
the live relationship inside the application/environment first and requires
the corresponding cloud resource or Kubernetes cluster/Namespace scope before
it can change the relationship. Focused application, FinOps-name-mapping and
operation-audit regression passed **137 tests** with **10 warnings** in 11.40s
under `APP_ENV=test`; `git diff --check` passed. This remains code and local
fixture evidence; production grants and real control-plane behavior require
separate acceptance.

Application resource selection and binding now enforce the target platform's
scope as well as the application's scope. The candidate endpoint requires
`app:update`; cloud candidates are filtered by the caller's resource `view`
grants before count/pagination, while Kubernetes cluster and namespaced
candidates use the shared cluster/Namespace SQL scope. It no longer returns a
cluster API server as candidate display metadata. Before a binding is created,
the target is normalized from its persisted record and checked against the
same resource or Kubernetes scope, so forged cluster/Namespace values cannot
bypass the boundary. Focused application, FinOps-name-mapping and
operation-audit regression passed **136 tests** with **10 warnings** in 5.74s
under `APP_ENV=test`; `git diff --check` passed. This is local fixture
evidence only; production role, resource-grant and Kubernetes-access data
remain external acceptance items.

Application Center's remaining primary read paths are now protected at both
the route and query boundary. Application and cross-application environment
lists require `app:read`, derive the caller's FinOps application scope, and
apply it to the base SQL query before count, ordering and pagination. An
explicit environment application filter is checked before querying. Application
detail, pipeline, release, environment, binding and topology reads now also
require `app:read` and verify the target application scope, closing the
login-only BOLA paths left after the previous write-route repair. Regression
locks the SQL scope/count behavior and every affected read-route guard:
focused application, FinOps-name-mapping and operation-audit tests passed
**134 tests** with **10 warnings** in 11.59s under `APP_ENV=test`; `git diff
--check` passed. This verifies local authorization logic and fixture data only;
production role/grant configuration remains acceptance work.

Application Center configuration and monitoring paths had a high-impact
authorization and SSRF boundary gap. Authenticated users could mutate an
application's environments, pipeline association, release records, resource
bindings and monitoring integrations without `app:update` or application data
scope; monitoring reads similarly lacked `app:read` and scope. Those write
routes now require `app:update` and call the shared application-scope check;
monitoring summary, metric and integration reads require `app:read` and the
same check. The integration connection test and Prometheus query path now
validate targets, use the shared fixed-address external transport and return
only a generic failure while persisting `connection_failed`, not transport
details. The separately queryable application-local audit table had also
retained monitoring URLs, Token changes and arbitrary config; it now records
only configuration-presence markers. Non-global application-audit readers must
name an application in their own data scope, preventing an unscoped audit-feed
enumeration. Focused application, FinOps-name-mapping and operation-audit
regression passed **132 tests** with **10 warnings** in 8.25s under
`APP_ENV=test`; `git diff --check` passed. This is local fixture evidence; no
real monitoring endpoint was contacted and production authorization/egress
configuration remains an external acceptance item.

The high-risk resource-grant batch audit gap is now closed at the API boundary.
Previously a successful matrix larger than 50 grants stored only its first 50
snapshots. `POST /api/ops/permissions/batch-grant` now accepts at most **45**
deduplicated subject × resource × permission combinations, a size chosen to
fit the complete allowlisted detail below the operation-log 8 KiB cap. Larger
requests return 422 before resource lookup or database mutation; every accepted
grant is retained with `grants_truncated: false`. Regression covers both the
rejected 46-item matrix (no grant and no audit change) and complete 45-item
retention through the real middleware size limit. Resource-access, operation
audit and durable-delivery regression passed **170 tests** with **29 warnings**
in 16.23s under `APP_ENV=test`; `git diff --check` passed. This closes only the
code-side silent-truncation gap, not production audit-delivery acceptance.

The next code-side high-risk review prioritized privileged remote file transfer
over another mechanical audit-route sweep. The SFTP upload and download paths
previously materialized an unbounded file as a Python byte string: a permitted
operator could exhaust an API worker with a very large upload or remote file.
`SFTP_MAX_TRANSFER_BYTES` now defaults to 100 MiB (bounded between 1 MiB and
1 GiB) for every SFTP download caller. Upload rejects an oversized body with
413 before decrypting credentials or opening SSH; download checks remote
metadata and enforces the limit again while chunking, so a file that grows
after `stat` is still rejected. Successful
downloads now append a safe external-action audit fact containing only resource
ID, action and byte count—not the path, name, content or credential selector.
Focused operation-audit and durable-delivery regression passed **122 tests**
with **10 warnings** in 13.84s under `APP_ENV=test`, and `git diff --check`
passed. This is local simulated-transfer evidence only; real SFTP capacity,
production audit delivery and Phase 0 external gates remain open.

The legacy `/api/ops` compatibility list endpoints were additionally checked
against the newer per-resource authorization model. The credential list had
only a coarse permission guard and could enumerate metadata for resources
outside a caller's grants; the resource/server lists and aggregate statistics
had the same unscoped compatibility behavior. All now obtain the caller's
`view` scope and apply it in SQL before count/pagination or aggregation;
explicit credential-resource filtering also requires object access. The
scoped statistic now restricts online-session counts as well. Direct route
regression covers allowed and denied resources, count totals and session
aggregate; `test_ops_resource_access.py` passed **28 tests**, and the
operations/FinOps/CMDB audit regression set passed **184 tests**. This is a
code-level BOLA correction only; it does not prove production grants or
deployment behavior. The full backend suite then passed **1021 passed, 3
skipped, 24 warnings** in 34.17s under `APP_ENV=test`; skips still require
PostgreSQL row locks or a real Redis reconnect.

The older terminal compatibility routes were then brought under the same
object-level model. Terminal-session list/detail/close/terminate now require
the session resource's `terminal` scope; command-audit list and its count now
apply `audit` scope before pagination, and terminal statistics exclude
ungranted active sessions. The checks cover attempted interruption and audit
lookup of a denied host as well as safe totals: **161 passed** across the
ops-resource, live-terminal and operation-audit regression suites. No live
SSH session, resource grant or external connection was used. The complete
backend suite subsequently passed **1024 passed, 3 skipped, 26 warnings** in
26.35s under `APP_ENV=test`; the skipped checks still require PostgreSQL row
locking or a real Redis reconnect.

Session replay and recording compatibility endpoints now also enforce the
resource `audit` scope for listing, detail, playback and downloads; recording
lifecycle mutations require the resource `terminal` scope. The legacy and v2
command-audit lists, details, aggregate statistics and risk markers likewise
resolve an `audit` scope before query, count, aggregate or mutation. The
underlying command-audit service accepts that SQL scope so both compatibility
routes share the pre-pagination boundary. Focused resource-access, terminal
and audit regression passed **164 tests**. This validates only synthetic local
grants and records, not production identities or terminal transport.
The complete backend suite subsequently passed **1027 passed, 3 skipped, 27
warnings** in 26.22s under `APP_ENV=test`; skipped checks still require
PostgreSQL row locking or a real Redis reconnect.

The legacy login-audit list, anomaly scan and login statistics now also apply
the caller's resource `audit` scope to their page, count and aggregate queries.
This prevents a coarse audit permission from exposing other hosts' login
identities, source IPs, failed-login patterns or totals; administrators retain
the global view. Cross-resource regression was added for list, anomaly and
statistics behavior. The combined resource-access, live-terminal and
operation-audit regression passed **165 tests**. This update is code and
synthetic-fixture evidence only.

The old `/ops/statistics` dashboard and trend/ranking queries now separately
apply `view` scope to CMDB resource facts, `terminal` scope to active sessions,
and `audit` scope to login/command evidence. This retains an administrator's
global operational view while preventing ordinary users from inferring other
resources through aggregate counters, trends, top-user/resource rankings or
risky-command values. A dashboard regression covers all seven aggregate
categories with one allowed and one denied resource. The combined
resource-access, live-terminal and operation-audit regression passed **166
tests**; no real infrastructure data was accessed. The complete backend suite
then passed **1029 passed, 3 skipped, 30 warnings** in 26.26s under
`APP_ENV=test`; skipped checks still require PostgreSQL row locking or a real
Redis reconnect.

CMDB's legacy `/resources` and Cloud Resource Center `/resources` compatibility
lists now pass a caller's `view` grant set into the shared resource query before
both `COUNT` and pagination; their detail routes require the same object grant.
The direct regression creates one allowed and one denied CMDB resource and
asserts both list contracts, totals and detail denial. Focused ops-resource plus
CMDB sync regression passed **65 tests**. Account-wide refresh/lifecycle
authorization remains a separate follow-up because a resource grant is not an
account-level delegation.

Cloud Resource Center lifecycle task creation and retry now require the target
resource's `admin` grant. Batch lifecycle checks every distinct target before
creating any task, preventing an unauthorized ID later in the batch from
leaving a partial task set. The focused CMDB/resource-access regression passed
**66 tests**. Account-wide refresh is still separate: it invokes a whole
cloud-account synchronization and has no account-delegation model to map from
a single resource grant.

Cloud lifecycle task list results and totals now apply resource `admin` scope
before pagination; Cloud Resource Center operation records apply `view` scope
the same way. The new task-list regression verifies that a caller granted one
resource cannot enumerate a task for another resource; focused CMDB/resource
access regression passed **68 tests**. The dedicated operation-list regression
also confirms that its result and total exclude a denied resource before
pagination. The complete backend suite then passed **1033 passed, 3 skipped,
30 warnings** in 26.34s under `APP_ENV=test`; skipped checks still require
PostgreSQL row locking or a real Redis reconnect.

Cloud Resource Center history and drift queries now apply `view` scope before
their resource selection, with an explicit target checked directly. Manual
resource reconciliation now requires the target's `admin` grant before it can
instantiate a provider collector or update CMDB facts. Focused CMDB/resource
access regression passed **69 tests**, including a denied reconcile attempt
that proves no cloud-side path is entered by an unauthorized caller.

The unified operational event and audit-view feeds now receive `view` scope.
For scoped callers, aggregation fails closed for events without a resource
identity and retains only events anchored to an authorized resource; an
administrator retains the global view. The focused CMDB/resource-access
regression passed **70 tests** and asserts an allowed resource-change event is
returned while a denied one is omitted.

Cloud Resource Center overview and tag aggregation now apply resource `view`
scope consistently to inventory totals, account counts, health/drift counters,
groupings and tag keys. The focused CMDB/resource-access regression passed
**71 tests** with allowed and denied resources carrying distinct tags. Cost
endpoints remain intentionally outside this resource-scope patch: they are
FinOps account/cost facts and require their own account-to-cost-governance
authorization mapping rather than a lossy resource filter.
The complete backend suite then passed **1036 passed, 3 skipped, 30 warnings**
in 27.96s under `APP_ENV=test`; skipped checks still require PostgreSQL row
locking or a real Redis reconnect.

The legacy resource-filter metadata endpoint now derives dynamic cloud types
and regions from the caller's visible CMDB resources only. Static supported
provider/type options remain, but an account-only provider that has not
produced an accessible resource is no longer disclosed. Focused CMDB/resource
access regression passed **72 tests**.

Cloud Resource Center topology now starts from the caller's visible resource
set, includes only valid bindings to those resources, and retains only the
connected environments/applications and edges. Unbound or denied resource,
application and environment nodes therefore do not appear in a scoped graph.
Focused CMDB/resource-access regression passed **73 tests**. The login-anomaly
scope regression was also made time-zone independent: it now asserts that a
denied resource's log never appears, rather than assuming an allowed login is
not anomalous at the current UTC hour.
The complete backend suite then passed **1038 passed, 3 skipped, 30 warnings**
in 26.53s under `APP_ENV=test`; skipped checks still require PostgreSQL row
locking or a real Redis reconnect.

Manual `/resources/{id}/refresh` is account-wide in effect: it starts a cloud
account sync rather than a resource-local action. Until an explicit account
delegation model exists, its existing `resource:sync` guard now also has an
administrator role floor, preventing a scoped operator from initiating a
whole-account collection. CMDB sync regression passed **28 tests**. This is a
safe interim boundary, not a replacement for account-level authorization.
The complete backend suite was rerun after this guard change: **1038 passed, 3
skipped, 30 warnings** in 26.55s under `APP_ENV=test`; skipped checks still
require PostgreSQL row locking or a real Redis reconnect.

The deprecated Cloud Resource Center cost list, summary and bill-sync routes
are account/cost-fact operations. Until FinOps account/cost-center/owner scope
is wired into those legacy routes, their existing `cloud_resource:cost` guard
now also requires the administrator role. Focused CMDB/FinOps regression passed
**71 tests**. This intentionally does not treat cost as an ordinary CMDB
resource attribute or claim a completed fine-grained FinOps authorization model.

Cloud Provider registry/statistics, health checks, region-directory listing and
global region refresh are cross-account control-plane paths. Their existing
`cloud_provider:manage` guards now carry the administrator role floor; focused
CMDB/provider regression passed **74 tests** without contacting a real cloud
provider. Production provider credentials, calls and rollout acceptance remain
outside local evidence.
The complete backend suite was rerun after the cost and Provider guard changes:
**1038 passed, 3 skipped, 30 warnings** in 26.55s under `APP_ENV=test`; skipped
checks still require PostgreSQL row locking or a real Redis reconnect.

Cloud account list/configuration, connection test and account-wide sync now
retain their existing permissions but require an administrator role; sync-task
logs, which expose account-wide collection history, have the same role floor.
Focused CMDB sync regression passed **28 tests**. This is an interim control
until a dedicated account delegation model is available, not evidence that a
resource grant covers an account.
The complete backend suite was rerun after the account and sync-log guard
changes: **1038 passed, 3 skipped, 30 warnings** in 26.49s under
`APP_ENV=test`; skipped checks still require PostgreSQL row locking or a real
Redis reconnect.

Manual cloud-account sync, deprecated cloud-billing sync and global
region-directory refresh now attach unified operation-audit changes after their
local task/action outcome is accepted. Account sync retains only account/task
identifiers, task status and trigger; billing sync retains cycle plus aggregate
account/support counts; region refresh retains only that it was requested and
the provider count. Account configuration and credentials, cost amounts,
currencies, account names, Provider replies and diagnostic text are excluded.
The direct CMDB-sync regression passed **31 tests**; `git diff --check` also
passed. This does not prove external cloud execution, production audit delivery
or fine-grained account/cost delegation.

CI platform and pipeline create/update/delete routes now attach committed,
allowlisted before/after snapshots. Platform snapshots retain only identity,
type, status and configuration-presence markers; pipeline snapshots retain
local application/environment/platform linkage, identity, status and
presence markers. External addresses, API/Webhook credentials, remarks,
remote project/pipeline selectors and branch values are excluded. The generic
operation-audit middleware now fully redacts CI/CD request payloads before both
successful and rejected requests are persisted. Focused CI plus operation-audit
regression passed **104 tests** with **10 warnings** in 5.28s; `git diff
--check` passed.

Release create/update/approve/reject routes now carry the same committed
snapshot coverage. They retain release/application/environment/strategy/pipeline
identity plus status and configuration-presence markers, while release notes,
version, branch, build number and deployment configuration remain excluded.
The expanded focused CI plus operation-audit regression passed **105 tests**
with **10 warnings** in 4.94s; `git diff --check` passed. Provider invocation,
release execution and production audit delivery remain outside this local
evidence.
The full backend suite was then rerun under `APP_ENV=test`: **1045 passed, 3
skipped, 30 warnings** in 26.46s. The skips still require PostgreSQL row locks
or a real Redis reconnect; this is not production CI/CD or audit-delivery
acceptance.

Pipeline trigger, build-status sync/latest-sync, cancellation and release
execution now record lifecycle snapshots after a local state change or observed
Provider outcome. Build snapshots retain IDs, status and boolean presence/time
markers only; release execution retains the existing release-state snapshot on
both successful dispatch and locally-recorded dispatch failure. Build numbers,
branches, request parameters, commit data, logs, Provider replies and failure
details remain excluded. Focused CI plus operation-audit regression passed
**106 tests** with **10 warnings** in 5.32s; `git diff --check` passed. This
uses simulated Providers only and does not establish real Provider dispatch,
rollback, deployment or audit-delivery acceptance.

CI platform connection testing and authenticated inbound Webhook build updates
now also attach safe before/after lifecycle snapshots. The connection action
records only the platform's allowlisted configuration-presence/status state;
the Webhook path records only build linkage/status/presence/time markers after
signature validation and persistence. Webhook credentials, project selectors,
build/branch/commit values, messages, log URLs and raw payloads stay excluded.
Focused CI plus operation-audit regression passed **107 tests** with **10
warnings** in 5.33s; `git diff --check` passed. This uses simulated local data,
not a real CI callback, Provider or deployment.
The full backend suite was rerun after the accumulated CI/CD changes:
**1047 passed, 3 skipped, 30 warnings** in 26.70s under `APP_ENV=test`. Skips
remain PostgreSQL row-lock or real Redis-reconnect checks, not production CI/CD
or external audit-delivery acceptance.

Release rollback-request creation now audits the coupled source-release state
change and new rollback release as one allowlisted relation. It retains only
release IDs, rollback/status state and configuration-presence markers; source/
target versions and the rollback reason remain excluded. Focused CI plus
operation-audit regression passed **108 tests** with **10 warnings** in 5.29s;
`git diff --check` passed. This is local state evidence only, not a real
rollback or deployment validation.
The full backend suite was rerun after the rollback-audit change: **1048
passed, 3 skipped, 30 warnings** in 26.66s under `APP_ENV=test`. Skips still
require PostgreSQL row locks or a real Redis reconnect and do not represent
production release or audit-delivery validation.

The legacy Kubernetes cluster-management routes now attach committed snapshots
for create, kubeconfig import, update, delete, status/discovery sync and
connection testing. They retain cluster identity, local ownership/health and
discovery configuration markers only; API server, kubeconfig/context, token,
certificates, CA data, namespace filters, discovery errors and remote version
data are excluded. The audit middleware's Kubernetes redaction scope now also
covers legacy `/api/k8s-clusters`, Helm and ArgoCD compatibility prefixes,
instead of only `/api/kubernetes`. Focused Kubernetes plus operation-audit
regression passed **110 tests** with **10 warnings** in 4.87s; `git diff
--check` passed. No real cluster, kubeconfig, discovery or connection was used.
The full backend suite was rerun after the Kubernetes compatibility change:
**1050 passed, 3 skipped, 30 warnings** in 26.92s under `APP_ENV=test`. The
skips remain PostgreSQL row-lock or real Redis-reconnect checks and do not prove
production cluster or audit-delivery behavior.

Legacy Kubernetes namespace, Service, Ingress and Deployment create/update/
delete paths now attach committed lifecycle snapshots. They preserve local
identity, relationship, status and bounded counts/flags; label/selector values,
ports, hosts, paths, addresses, TLS material, images and raw resource data are
not retained. Focused Kubernetes plus operation-audit regression passed **111
tests** with **10 warnings** in 4.95s; `git diff --check` passed. This covers
local persistence only, not a remote Kubernetes mutation.
The full backend suite was rerun after the resource-lifecycle audit change:
**1051 passed, 3 skipped, 30 warnings** in 26.71s under `APP_ENV=test`. Skips
remain PostgreSQL row-lock or real Redis-reconnect checks and are not production
Kubernetes or audit-delivery acceptance.

Legacy Helm release create/delete/rollback and ArgoCD application create/sync/
rollback/delete routes now have committed lifecycle snapshots. They retain only
local IDs, namespace/name, state and configuration-presence markers; chart and
version values, Helm values, repository URLs, revisions, sync policies and raw
payloads are excluded. Focused Kubernetes plus operation-audit regression passed
**112 tests** with **10 warnings** in 4.86s; `git diff --check` passed. No Helm
or ArgoCD control-plane action was issued.
The full backend suite was rerun after the Helm/ArgoCD compatibility changes:
**1052 passed, 3 skipped, 30 warnings** in 26.83s under `APP_ENV=test`. Skips
remain PostgreSQL row-lock or real Redis-reconnect checks and do not constitute
production Kubernetes or audit-delivery acceptance.

Large legacy resource-permission batch grants now retain at most 50 individual
grant snapshots and explicitly record `created_count` and `grants_truncated`.
This prevents an unbounded batch from inflating an audit record or being
silently shortened by the middleware; it is a bounded-summary policy, not
complete per-item retention. Focused ops-resource plus operation-audit
regression passed **135 tests** with **29 warnings** in 5.99s; `git diff
--check` passed.
The full backend suite was rerun after the batch-audit boundary change:
**1053 passed, 3 skipped, 30 warnings** in 26.64s under `APP_ENV=test`. Skips
remain PostgreSQL row-lock or real Redis-reconnect checks and do not close the
large-batch retention or production audit-delivery gates.

P1-05 continued for the FinOps governance routes. Business-system creation and
updates, allocation-rule creation and updates, budget creation and updates,
and recommendation approval/execution/automatic execution/rollback/savings
verification now attach committed, allowlisted before/after snapshots to the
unified operation audit. Cost/metric sync, allocation recalculation, budget
notification, recommendation generation and task retry now likewise retain the
accepted/retried FinOps task's safe lifecycle metadata. Snapshots retain entity
identity, governance scope, status and financial figures while excluding
free-form descriptions, tags, rule definitions, task payloads/results/errors,
evidence, notes, execution references and rollback plans.

Application components, resource requirements and application-resource
bindings (including automatic matching, confirmation and closure) now have the
same unified before/after coverage. Their snapshots retain only CMDB/application
fact relationships, lifecycle state and allocation ratio; specifications,
capacity baselines, tags, descriptions, notes and matching rules are reduced to
presence flags or excluded.

Business-metric upserts now retain their business-system/cycle/metric/value
before and after states, while excluding the free-form explanatory note.

The CMDB manual resource-refresh action now records its committed resource and
account identifiers plus the resulting sync-task identifier/status/trigger,
without retaining cloud-account configuration or task payload. Resource-sync
plus operation-audit regression: **117 passed, 10 warnings** in 11.52s.

The new direct-route regression found and fixed an unrelated creation-path
failure: `BusinessSystemCreate.model_dump()` included `owner_id` while the
service also supplied its actor fallback, causing a duplicate keyword
`TypeError` on every create request. The service now excludes that field before
applying the explicit owner selection. The application-component create path
had the same duplicate-keyword defect and also called `refresh` before the
object had been added/flushed; it now flushes before audit persistence and
commit. FinOps service regression: **39 passed**. FinOps plus operation-audit
integration regression: **128 passed, 10 warnings** in 11.73s. Tests used
`APP_ENV=test`; no production migration, cloud action,
notification, credential operation or deployment occurred. P1-05 remains
partial: other write/action route inventories, large-batch retention policy and
production audit-delivery acceptance remain open. The complete backend suite
then passed **1020 passed, 3 skipped, 22 warnings** in 33.14s. The skipped
checks require PostgreSQL row locking or a real Redis reconnect and are not
used as production acceptance evidence.

## Latest continuation — 2026-09-18

This entry takes precedence over the historical milestones below. Current scope
and remaining items are tracked in
[the remaining-fixes ledger](OpsPilot-Remaining-Fixes-2026-09-11.md).

Completed regression coverage for the existing Dashboard/Widget CRUD and
notification dispatch audit changes (including dispatch triggered by alert
ack/recover/close). Fixed committed Dashboard/Widget mutations losing their audit
snapshot when the subsequent response refresh fails: capture before commit,
attach immediately after successful commit, then refresh. Failed commits attach
no mutation snapshot; observed external sends remain audited even if their later
database commit fails. No downstream delivery guarantee is implied.

Added 43 tests. Focused audit suite: **207 passed**, 9.82s. Full backend suite:
**933 passed, 3 skipped, 22 warnings**, 24.41s. Commands from `backend/`:

```sh
APP_ENV=test .venv/bin/python -m pytest tests/test_dashboard_delivery_audit.py \
  tests/test_integration_config_audit.py tests/test_operation_audit_log.py \
  -q --tb=short --disable-warnings \
  --junitxml=/tmp/opspilot-dashboard-delivery-audit-20260918.xml
APP_ENV=test .venv/bin/python -m pytest tests -q --tb=short --disable-warnings \
  --junitxml=/tmp/opspilot-audit-continuation-20260918.xml
```

Used temporary SQLite/FakeRedis fixtures. The sandbox attempt timed out at 45s
without progress; approved execution outside the sandbox completed verification.
Skips require PostgreSQL row locks (two) and real Redis reconnect (one). No new
services, production migration, deployment or real notification delivery occurred.
P1-05 remains partial: other write/action routes, complete large-batch retention
and production audit delivery acceptance remain open. External deployment and
sign-off gates remain separate; this is not a closure of the full V4.0 backlog.

### Monitoring action-audit continuation — 2026-09-18

The monitoring datasource connection check and three synchronization routes now
attach a safe, committed runtime outcome; alert-rule evaluation, notification
channel test and SLA computation likewise attach allowlisted results. No
response body, query, configuration, labels, error text or target URL is stored
in those changes. Connection failure text is now generic in the HTTP response
and persisted runtime state for monitoring and Log Center Provider checks.

Focused audit suites: **143 passed**, 9.87s. Full backend suite: **950 passed,
3 skipped, 22 warnings**, 24.95s, via `APP_ENV=test .venv/bin/python -m pytest
tests -q --tb=short --disable-warnings --junitxml=/tmp/opspilot-audit-continuation-20260918-monitoring.xml`.
Temporary SQLite/FakeRedis fixtures only; no external integration or deployment
occurred. Open P1-05 work is described in the remaining-fixes ledger.

### Log retention audit continuation — 2026-09-18

Log archive task and saved-query creation now append safe committed audit
snapshots. The retained data scope, storage path, query and description are
excluded from both request capture and snapshots. A response refresh failure
after commit no longer loses the mutation record. Targeted suites passed **23**
tests; the full backend suite passed **956**, with 3 skipped and 22 warnings in
24.87s. See the remaining-fixes ledger for the still-open P1-05 route inventory
and deployment validation.

### Log Provider and source audit continuation — 2026-09-18

Provider connection tests now emit a committed runtime result without retaining
external output, exception text, URL or credentials. Provider and source
creation/update snapshots are now prepared before commit and attached before a
response refresh, preserving committed change evidence if that response lookup
fails. Configuration audit regressions passed **99** tests; the full backend
suite passed **965**, with 3 skipped and 22 warnings in 24.91s. External
Provider calls and deployment remain outside this test-only continuation.

### Monitoring configuration audit continuation — 2026-09-18

Datasource, alert-rule and notification configuration writes now share the
committed-snapshot ordering used for Dashboard and Log Center paths. Datasource
service methods deliver their audit change before response refresh too. Ten
real-route refresh-failure cases confirm that committed mutations retain an
allowlisted record without exposing configuration content. The focused suite
passed **154** tests; the full backend suite passed **975**, with 3 skipped and
22 warnings in 24.98s. No external system was called or deployed.

### Query audit redaction continuation — 2026-09-18

POST-based PromQL and Log Center search/tail actions no longer retain query
text, keywords, time values or query-string values in operation audit records.
Only numeric datasource, Provider and pagination identifiers survive request
capture. External query exceptions now return generic messages as well. The
focused audit suite passed **102** tests; full backend regression passed **980**,
with 3 skipped and 22 warnings in 25.18s. No external query was made.

### Automation audit redaction continuation — 2026-09-18

Automation action request bodies and query strings are now entirely redacted.
The dedicated snapshots retain only allowlisted metadata and cryptographic
fingerprints; script descriptions and tags were removed from them. Template
creation now has the same committed audit behavior and records its configuration
only as a fingerprint. The focused suite passed **132** tests; full backend
regression passed **985**, with 3 skipped and 22 warnings in 25.09s. No target
execution or deployment occurred.

### Cloud account and Kubernetes audit continuation — 2026-09-18

Cloud account and Kubernetes action inputs are now entirely redacted before
operation auditing. Cloud account snapshots retain only configuration-presence
flags; Kubernetes keeps its existing identity/action and payload-fingerprint
evidence. The focused suite passed **162** tests; full backend regression passed
**989**, with 3 skipped and 22 warnings in 25.27s. No cloud account or cluster
connection was attempted.

### Application action audit continuation — 2026-09-18

Application write requests are now entirely redacted before operation auditing,
covering releases, rollback, monitoring integration and the other application
mutations. Existing release snapshots retain their allowlisted lifecycle fields.
The focused suite passed **143** tests; full backend regression passed **991**,
with 3 skipped and 22 warnings in 25.10s. No pipeline, integration or deployment
was triggered.

### Operations, terminal and RBAC audit continuation — 2026-09-18

Operations credentials, terminal inputs and RBAC mutation inputs are now fully
redacted before audit capture. The dedicated credentials/grants snapshots remain
allowlisted, while role descriptions are reduced to a presence marker. The
focused suite passed **152** tests; full backend regression passed **996**, with
3 skipped and 22 warnings in 25.09s. No live terminal was opened.

### Governance-domain audit continuation — 2026-09-18

FinOps, Cloud Resource Center, system dictionary, resource and Windows action
inputs are now fully redacted before audit capture. The focused suite passed
**102** tests; full backend regression passed **1002**, with 3 skipped and 22
warnings in 25.12s. No cost sync, resource action or deployment occurred.

Scope reassessment after rereading the source task specifications:
[2026-09-14 remaining-work review](../../../docs/audit/OpsPilotV4.0-Remaining-Tasks-Reassessment-2026-09-14.md).
P1-05 is partial (key-change before/after not fully covered); N-4 Pod log
stream/download paths are fixed and have 3 targeted ASGI tests passing. S4 now
emits one redacted threshold alert event per account/IP scope; 26 auth tests pass.
S3 administrator resets now generate a one-time server password; the targeted
service/HTTP regressions pass, but the migration boundary remains open. Production
alert routing remains open. N-6
FinOps scheduler identity and N-7 readiness/startup failure semantics remain
open. These findings do not undo the R1–R5 fixes.
Forced-password-change code now depends on a new column despite the original
Phase 0 no-new-column decision: record the changed release boundary before
rollout. No production migration was performed. Multi-tenancy is V5.0 scope.

## Latest continuation — read before historical milestones

R1–R5 code follow-up is implemented. R4 includes the restricted frontend/HTTP/
WebSocket password-change flow and migration file `0004`; R5 uses one pinned-IP
transport for notifications, Monitoring and Log Center. Production migration and
deployment are still open. Dashboard's existing aggregate cache now rebuilds bad
entries and has concurrency/authorization regression coverage; generated HTTP
request IDs are also persisted in audit metadata.

The per-Gate evidence and missing handoff details are recorded in the
[2026-09-14 Phase 0 Gate tracker](../security/phase-0/Phase-0-Gate-Tracker-2026-09-14.md).

Latest full test process: **681 passed, 0 skipped**, 277.95s, using the existing
dedicated PostgreSQL/Redis containers (no new services). Shared fixtures use PG/
Redis; legacy SQLite-local fixtures remain. Frontend build passed. Details and
evidence: [2026-09-14 continuation](../security/phase-0/Continuation-2026-09-14.md).

Subsequent focused changes are not included in that full-run count: S4 threshold
alerts passed 26 authentication tests; S3 strict RBAC request schemas passed 7
HTTP checks (six new cases and an existing anonymous 401 case). JUnit evidence
and the sandbox TestClient limitation are recorded in the continuation report.

The earlier descriptions of R4/R5 as unimplemented and Dashboard cache as absent
are historical. External credential/TLS/schema/live-terminal/sign-off gates remain
open. Later performance, scheduler, observability and product work is not closed
by this continuation. Phase 0 remains No-Go.

## Scope and Baseline

- Continue Phase 0 security hardening only. Do not start Phase 1-14.
- Repository: `/work/my_cmdb/cloudcmdb`, branch `audit-fixes`, HEAD `71ca470`.
- Existing uncommitted security, schema, FinOps, Dashboard and Application changes belong to earlier work. Preserve them; do not restore HEAD or run production migrations.
- Source requirements: `/work/my_cmdb/docs/audit/`, particularly the hardening specification revised on 2026-08-24.
- The 2026-08-27 reconciliation is a historical snapshot, not current closure evidence. It contains stale/conflicting statements about schema work and overstates some security closures.
- Pre-change source snapshot: `/tmp/opspilot-phase0-baseline-20260908.tar.gz`; tracked worktree diff: `/tmp/opspilot-working-tree-20260908.patch`. These are local recovery artifacts, not release artifacts.

## Milestones

| Node | Status | Work / Evidence |
|---|---|---|
| N0 Baseline reconciliation | Complete | Read current security code and existing reports. Confirmed the gaps below. Dedicated PostgreSQL 16 and Redis 7 test containers created, with no production volumes. |
| N1 Authentication and user permissions | Complete (targeted tests) | 167 tests passed on PostgreSQL 16 + Redis 7, 19.80s. JWT capped at 60m, required claims, atomic refresh consumption, fail-closed auth, trusted proxy IPs, 1/2/5/10/30s backoff, 12-72 byte passwords, independent user action permissions and permission-change revocation. Evidence: `/tmp/opspilot-phase0-node1.xml`. Frontend build/full regression remain N3. |
| N2 Automation / WebSocket boundaries | Complete (targeted tests) | Initial targeted suite: 119 passed; final permission/approval/private-event regression: 116 passed in 16.87s on PostgreSQL/Redis. Evidence: `/tmp/opspilot-phase0-node2.xml` and `/tmp/opspilot-phase0-n2-final.xml`. Added frozen approval hashes, no admin fallback, all-or-nothing targets, both audit logs on failure, release ownership/K8s namespace checks and typed subscriptions. |
| N3 Verification and delivery | Complete (verification package; Phase 0 still No-Go) | Full backend regression 558 passed; frontend build passed; local nginx HTTP/TLS templates passed `nginx -t`; native nginx login limiter returned 429 on the 12th rapid request; native nginx viewer/operator/admin permission checks passed with synthetic API fixtures; six Phase 0 delivery reports written under `docs/security/phase-0/`. External credential, HTTPS/WSS and sign-off gates remain open. |

## Confirmed Gaps at Start

- Access tokens default to 120 minutes; password minimum is 10 characters, below the task specification.
- Redis outage defaults to fail-open; some failed security-state writes are swallowed.
- Client-IP headers are trusted without checking the socket peer against configured proxy networks.
- Password reset and role assignment still share `user:update`; permission removal does not revoke existing tokens.
- Automation schedules without `created_by` fall back to an arbitrary active admin.
- Approval re-resolves mutable scripts/targets without comparing an immutable submission snapshot.
- Existing PostgreSQL tests previously used FakeRedis; this continuation added a real Redis DB 15 path for the Phase 0 suites. Remaining legacy tests are not all Redis-integration tests.

## External Gates

- Credential rotation, old-credential invalidity, cloud-side investigation and remote Git cleanup require authorized operators and evidence. Do not expose dump contents or rewrite history here.
- User decision recorded 2026-09-14: defer HTTPS/TLS configuration until formal production launch preparation. Preserve this schedule; it does not close the TLS gate or permit launch before HTTPS/WSS staging validation. Details: `docs/security/phase-0/TLS-Deployment-Record.md`.
- No production schema changes or migrations in this continuation. Existing migration files are not evidence of production acceptance.
- Phase 0 is NOT signed off. Never describe unverified or externally blocked work as closed.

## Test Isolation

- PostgreSQL container: `opspilot-phase0-pg-20260908`, loopback port `55432`, database `opspilot_phase0_test`.
- Redis container: `opspilot-phase0-redis-20260908`, loopback port `56379`.
- Use test-only credentials and explicit `TEST_DATABASE_URL`; never use the application `.env` database for tests.
- Update this document after each completed node with exact commands/results and remaining work.

## N1 Verification

Command (test-only database/Redis URLs supplied through environment):

```sh
APP_ENV=test JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60 AUTH_SECURITY_FAIL_OPEN=false \
  .venv/bin/python -m pytest tests/test_phase0_auth_completion.py \
  tests/test_auth_hardening.py tests/test_client_ip_resolution.py \
  tests/test_user_privilege_escalation.py tests/test_api_authorization_matrix.py \
  tests/test_ws_auth_revocation.py -q --junitxml=/tmp/opspilot-phase0-node1.xml
```

`TEST_DATABASE_URL` selected the dedicated `opspilot_phase0_test` database;
`TEST_REDIS_URL` selected the dedicated Redis DB 15. Redis keys use a random
test namespace, cleaned individually, never `FLUSHDB`. Socket access required
approved execution outside the sandbox. The earlier sandbox run was interrupted
because local socket creation was prohibited, not counted as verification.

Compatibility: `/auth/change-password` remains; `/users/me/change-password` is
the new alias. Account status has `/users/{id}/status` with `user:disable`;
legacy profile updates carrying a changed status now require both permissions.
Long-lived/claim-incomplete JWTs from earlier deployments require a new login.
Production Redis outages now deny authentication. Configure exact trusted proxy
networks before rollout; missing headers fall back to the proxy peer and may
throttle shared traffic. Repository-managed local nginx was reloaded after its
login limiter was added; no production configuration was edited.

## N2 Compatibility / Findings

- Approval fingerprints are stored as `approval_guard` rows in the existing automation log table. No columns/tables were added. Pending requests without a snapshot must be rejected and resubmitted, not auto-approved after upgrade.
- Both explicit IDs and tag scopes fail the entire execution when any target is unauthorized. Script/target/parameter changes after submission require new approval. Approval uses a PostgreSQL row lock.
- Release channels require `release:read` plus creator/approver/application-owner membership (or admin). Deployment channel IDs refer to existing `K8sDeployment` records and require `k8s:read` plus cluster/namespace scope. Automation approval uses the existing `automation_approval:manage` seed permission. No new runtime data source was introduced.
- Event subscriptions now use `{type: subscribe, resource_type: release|deployment|user_events, resource_id: ID}`. Arbitrary channel strings and unused pipeline channels are refused with close code 1008.
- Fixed an additional private-event leak: `broadcast_to_user` previously published to shared channels and therefore other users. It now sends only to the user's own connections.
- Broadcast authorization is rechecked before sending, and idle general event sockets are rechecked within 30 seconds. Existing SSH/Pod Exec session teardown requires separate validation; handshake revocation tests alone do not prove immediate termination of already-open shells.

## N3 Verification

- Full backend regression: **558 passed**, 10 existing Pydantic deprecation
  warnings, 4m18s. Evidence is copied to
  `docs/security/phase-0/evidence/opspilot-phase0-full-regression-final.xml`.
- `npm run build` passed after the final frontend changes. The native system
  nginx serves `frontend/dist`; Vite was used only for build checking and was
  stopped before final browser verification.
- Native nginx is the actual local entry at `http://127.0.0.1/`, proxying
  `/api/` and `/ws/` to the native backend. Its managed source is
  `deploy/nginx/cloudcmdb.conf`; `nginx -t` passed before reload.
- Twelve rapid invalid JSON requests to `/api/auth/login` produced eleven
  `422` responses followed by `429`, confirming the second nginx limiter.
- Native nginx browser checks used synthetic API fixtures only: viewer saw no
  create/edit controls; operator saw create and only same-or-lower-level edit
  actions; admin saw expected controls. The 390px viewport had no horizontal
  overflow. Screenshots are in `output/playwright/phase0/`.
- The local native backend cannot pass `APP_ENV=production` until its existing
  administrator password is replaced with a password satisfying the 12-byte /
  three-class policy. It is currently run with `APP_ENV=dev` only for local
  verification; no production secret was changed.

## Phase 0 Exit

Implementation and verification for this continuation are complete, but Phase 0
remains **No-Go / unsigned** until credential incident closure, production
HTTPS/WSS deployment and the required four-party sign-off are complete. See
`docs/security/phase-0/Remaining-Risk.md`.


## 2026-09-11 continuation: live terminal authorization

User direction: update the existing project directly; do not start a new
environment. No environment or service was started, and no migration or
deployment was run during this continuation.

- SSH attachment now checks current ownership, account status, coarse permission,
  resource existence and the resource grant before opening a shell. Duplicate
  socket attachments are refused.
- SSH and Pod Exec recheck current token/account/permission/scope before each
  input and use a five-second idle monitor. Revocation, expiry and security-state
  outages terminate the session. All pumps are cancelled and awaited.
- SSH remote cleanup precedes audit writes; database failure cannot skip closing
  the remote channel. Pod Exec's final browser close survives audit-write failure.
- Added 41 tests using actual handlers/auth/grant queries and simulated SSH/Pod
  transports. Cases cover logout, user token revocation, disable, permission and
  scope removal, expiration, Redis/database failure, normal input, disconnect,
  cancellation and SSH audit failure. All 41 passed in the full regression.

Validation from `backend/`:

```sh
APP_ENV=test .venv/bin/python -m pytest tests/ -q \
  --junitxml=../docs/security/phase-0/evidence/opspilot-live-terminal-regression-20260911.xml
```

Result: **597 passed, 2 skipped, 11 warnings in 258.06s**. Used the existing
Python environment with the suite's temporary SQLite/FakeRedis fixtures. The
sandbox attempt stalled before producing results and was interrupted; the same
command passed after approved execution outside the sandbox. No new services
were used. The skips require PostgreSQL row locks and real Redis respectively;
this run does not replace earlier PostgreSQL/Redis evidence or validate the new
changes on those services. `git diff --check` passed.

Remaining: live SSH/Kubernetes/WSS verification; instantaneous cross-worker
revocation notification if required; external credential/TLS/sign-off gates.
Five-second polling is not an instantaneous termination guarantee, particularly
under a stalled event loop or slow upstream close. Phase 0 remains unsigned.

## 2026-09-11 remaining-work review

User requested a check of unresolved fixes. No business code was changed and no
new environment was started. See `OpsPilot-Remaining-Fixes-2026-09-11.md` for the
current code/evidence review; the 2026-08-27 totals are stale.

Two direct reproductions confirmed Kubernetes audit IP helpers trust supplied
forwarded headers and ordinary 400 responses lose `error_detail` in the audit
middleware. Static review also found audit batches have no retry after failed
persistence or shutdown draining. Suggested next code work: R1 audit IP parsing,
R2 error response capture, R3 audit delivery reliability. Forced password change,
DNS transport pinning and later performance/product work remain separately
tracked. Historical dump object remains locally reachable (metadata only checked)
and current bootstrap password config fails the existing policy (value not logged).


## 2026-09-11 audit R1–R3 completed

User authorized following the review recommendation. Completed Kubernetes audit
IP trust unification, bounded ASGI error capture/redaction, and durable audit
outbox delivery with retry/replay/shutdown drain. Updated the existing project
only; no environment/service startup or production migration. Container templates
now include a persistent local outbox volume and appuser-owned directory; actual
container/native service rollout remains separate.

Targeted verification: **104 passed**, 8.98s. Full verification: **647 passed,
2 skipped**, 236.45s. Both run with existing `.venv` and temporary test fixtures
outside the sandbox after approval; the sandbox threaded test attempt stalled
and was interrupted. Skips are PG row-lock and real Redis reconnect tests.
Commands, evidence and at-least-once/disk-failure limits are in
`../security/phase-0/Audit-Reliability-2026-09-11.md`.

Do not reopen R1–R3 based on the earlier review text. R4 forced-password-change
remains scheduled with Schema Baseline, R5 DNS transport pinning remains security
follow-up, and external credential/TLS/schema/live-terminal gates remain open.

## 2026-09-18 continuation: operations file and cloud task audit

The P1-05 continuation now covers the remaining high-impact operations file,
Windows-action and cloud-resource task routes. Operation audit records retain
only resource IDs, action names and bounded execution metadata; remote paths,
names, credential selectors, command/output content, task payloads and provider
error text are excluded. The
targeted temporary SQLite/FakeRedis regression set passed **181 tests**. This is
code evidence only: P1-05 still needs the residual write-route inventory review
and deployment-environment acceptance, while Phase 0 S1/S5/S7 remain open.

Both self-service password-change routes also attach committed state showing the
force-change flag was cleared and sessions were revoked. Passwords and hashes
remain excluded by the middleware's sensitive-field handling.

Recording start, stop and delete actions now attach allowlisted session lifecycle
state. Commands, playback records and terminal output remain excluded.

SSH terminal connection creation, close and termination now attach allowlisted
lifecycle state while excluding terminal input, remote addresses and reasons.

Host-credential connection tests now record only the resource reference and
outcome; host details, credential values and lower-level errors are excluded.
