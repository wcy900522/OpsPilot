# TLS Deployment Record

Status: **Partially deployed; IP HTTP bypass corrected locally on 2026-11-02. Phase 0 remains No-Go.**

`www.ichctl.com` and `ichctl.com` now terminate TLS on the host nginx. The
installed certificate has subject `CN=www.ichctl.com`, includes both names in
its SAN, is issued by DigiCert, and is valid from 2026-09-16 through 2026-12-14.
Its private key matches the certificate. The certificate and key are read from
`/work/SSL/www.ichctl.com.pem` and `/work/SSL/www.ichctl.com.key` by
`deploy/nginx/cloudcmdb.conf`.

The active nginx configuration listens publicly on 80 and 443, redirects HTTP
to `https://www.ichctl.com`, accepts TLS 1.2 and TLS 1.3, and serves CSP,
HSTS (`max-age=300` during the rollout), clickjacking, MIME and referrer
protections. Browser-facing `/metrics`, `/docs`, `/redoc` and `/openapi.json`
remain unavailable. The upstream application continues to bind only to
`127.0.0.1:8000`.

On 2026-11-02, a fresh host check found that the installed numeric-IP HTTP
virtual host still proxied `/api/` and `/ws/` in cleartext; a local request with
that Host header returned 200. The reviewed repository site replaced that
virtual host with a 301 to the certificate-covered domain. The deployment
script backed up the original site, checked both configuration hashes, tested
nginx syntax, reloaded it, and verified the IP HTTP home, API, and WebSocket
paths. Independent local checks then returned 301 for IP and domain HTTP API
requests and 200 with valid certificate verification for the domain HTTPS API.
The active site's SHA-256 is
`cb6b6518eba3e148bcfb2858922074bfba29f28f9be454c3db2075bb34a00b1b`.
The prior site remains at
`/etc/nginx/sites-available/cloudcmdb.before-http-redirect-20261102T053113Z`
for rollback; it is outside nginx's enabled-site directory. Uvicorn still
listens only on `127.0.0.1:8000`. This was a host-local verification and does
not replace an external IP/port sweep or authenticated WSS/upload checks.

Evidence retained for this deployment:

- `nginx -t` succeeded, followed by an nginx restart; 80 and 443 are listening
  on all interfaces.
- Public HTTP returned the expected 301; public HTTPS returned 200 with CSP and
  HSTS headers.
- An unauthenticated `wss://www.ichctl.com/api/ws/releases/1` request completed
  a WebSocket upgrade (`101`), then the application correctly closed it with
  `1008 Unauthorized`. This proves the TLS and nginx upgrade path without
  granting access to a release stream.
- `deploy/nginx/check_tls_certificate.sh` passed for the installed certificate
  using its 21-day warning threshold.
- The `opspilot-tls-expiry-check.timer` systemd timer is installed and enabled
  on the host. Its immediate service run completed with exit status 0; the next
  scheduled run is 2026-09-17 00:01 CST.

The repository includes `deploy/systemd/opspilot-tls-expiry-check.service` and
`.timer` for the installed daily expiry check. The timer writes its result to
the system journal; it is an expiry detector, not an automatic renewal
mechanism.

Remaining S5 acceptance items are: name the certificate-renewal owner and
renewal procedure, configure an alert destination for timer failures, verify a
real authenticated WSS/terminal or Kubernetes session, complete API upload and
long-lived connection checks, perform an independent external TLS scan, and
increase HSTS only after the rollout window has passed. Record the actual
`Browser -> WAF/SLB/Reverse Proxy -> OpsPilot` chain and trusted proxy CIDRs if
an edge proxy is introduced.
