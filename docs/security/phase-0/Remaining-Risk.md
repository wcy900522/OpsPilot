# Phase 0 Remaining Risk

Updated: 2026-09-14. Phase 0 remains **No-Go / unsigned** until the external
gates below are completed and signed by Product, Backend, Security and Ops/QA.

| Risk | Status | Compensating control | Owner / exit |
|---|---|---|---|
| Credential dump in Git history and exposed infrastructure inventory | Partial: GitHub main/tags cleaned; external evidence open | New clone verification confirms the identified blob is no longer reachable from GitHub main, v0.2.0 or v0.3.0 | Security + Repository Admin: rotate/verify, investigate cloud/CI access, clean forks/caches/backups and notify re-clone |
| Live HTTPS/WSS | Open, intentionally deferred until formal production launch preparation (decision recorded 2026-09-14); not a risk acceptance | Native nginx has CSP and HTTP security headers; TLS template is syntax-checked only | Before launch approval: Ops records certificate and trusted proxy chain, deploys HTTPS redirect/HSTS/TLS 1.2+/WSS, runs staging scan and retains rollback evidence |
| Native nginx login `limit_req` | Verified locally, production deployment open | Native loopback nginx returned `429` on the 12th rapid invalid login request; backend account/IP backoff is active in code | Ops: repeat on production/staging HTTPS entry |
| Login brute-force alert delivery | Code emits a redacted threshold event; production delivery open | `security.alert` emits once per account/IP threshold; auth hardening tests: 26 passed | Ops: route the event through the production log/alert collector and test receipt/escalation before launch |
| Production schema baseline | Deferred by task decision | No production migration run | Tech Lead/DBA: Phase 1 schema diff, manual approval, then migration |
| `must_change_password` persistence | Code and migration file complete; production deployment open | Admin reset generates a one-time temporary password, revokes sessions, returns `no-store`, and forces password change; restricted login can only view its profile, change its password or log out | DBA/Backend: resolve the Phase 0 no-new-column scope change, review schema diff, and deploy/validate migration `0004` before releasing code using the field |
| `token_version` persistence | Deferred by task decision | Redis per-user revocation epoch | DBA/Backend: add/validate field during Schema Baseline |
| Full legacy suite PostgreSQL conversion | Partial | 2026-09-14 full process: 681 passed, no skips, with PG/Redis configured; shared fixtures use those services, legacy local SQLite fixtures remain | QA: migrate remaining tests and keep PostgreSQL authoritative |
| Existing open WebSocket after revocation | Code updated; live-server validation open | SSH/Pod Exec recheck each input and poll idle sessions every 5 seconds; failed checks release the upstream and child tasks | Backend/Ops: verify against real SSH/Kubernetes and WSS; instantaneous cross-worker notification remains unimplemented |
| Native local admin password | Open, local-only | Local nginx/backend are loopback-only; the current local `.env` password fails the protected-environment password policy, so native verification uses `APP_ENV=dev` only | Local operator: replace `backend/.env` `ADMIN_PASSWORD` with a 12-byte/three-class password before production/staging start |
| SSRF DNS rebinding transport pinning | Code verified; actual external-path deployment open | Notification, Monitoring and Log Center use validated IP transport with original Host/SNI, certificate verification, no environment proxy or redirects | Security/Ops: validate allowed public destinations from deployment network; internal CI/K8s/ArgoCD paths retain their own policy |

No Critical/High release sign-off is claimed by this file.

Latest implementation and test evidence: [2026-09-14 continuation](Continuation-2026-09-14.md).
Per-risk Gate status, missing evidence, role assignments and schedule gaps are
tracked in the [2026-09-14 Gate tracker](Phase-0-Gate-Tracker-2026-09-14.md).
Named owners and due dates have not been supplied, so this report does not
present an invented schedule or risk acceptance.
