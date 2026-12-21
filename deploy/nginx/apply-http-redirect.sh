#!/usr/bin/env bash
# Apply the reviewed IP-HTTP redirect with an automatic rollback on failure.
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Run as root to update the live nginx site" >&2
    exit 1
fi

site="/etc/nginx/sites-available/cloudcmdb"
candidate="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/cloudcmdb.conf"
expected_sha="73ad1534f2b6a36a4ab1321f6ec4a03351c662aa73f0c00c308e9ca7e4ea73f1"
expected_candidate_sha="cb6b6518eba3e148bcfb2858922074bfba29f28f9be454c3db2075bb34a00b1b"
current_sha="$(sha256sum "${site}" | cut -d' ' -f1)"
candidate_sha="$(sha256sum "${candidate}" | cut -d' ' -f1)"
if [[ "${current_sha}" != "${expected_sha}" || "${candidate_sha}" != "${expected_candidate_sha}" ]]; then
    echo "Live or candidate nginx site changed since review; refusing to overwrite it" >&2
    exit 1
fi

backup="${site}.before-http-redirect-$(date -u +%Y%m%dT%H%M%SZ)"
cp --preserve=mode,ownership,timestamps "${site}" "${backup}"

rollback() {
    cp --preserve=mode,ownership,timestamps "${backup}" "${site}"
    nginx -t
    systemctl reload nginx
    echo "Restored ${backup}" >&2
}

install -o root -g root -m 0644 "${candidate}" "${site}"
if ! nginx -t || ! systemctl reload nginx; then
    rollback
    exit 1
fi

for path in / /api/health/live /ws/security-check; do
    # systemctl reload returns before the old workers have all stopped.
    verified=false
    for attempt in {1..10}; do
        if result="$(curl -sS -o /dev/null -w '%{http_code}|%{redirect_url}' \
            --max-time 5 -H 'Host: 129.211.221.190' "http://127.0.0.1${path}")" \
            && [[ "${result}" == "301|https://www.ichctl.com${path}" ]]; then
            verified=true
            break
        fi
        sleep 1
    done
    if [[ "${verified}" != true ]]; then
        echo "Unexpected IP HTTP response for ${path}: ${result:-request failed}" >&2
        rollback
        exit 1
    fi
done

echo "IP HTTP entry now redirects to HTTPS; backup: ${backup}"
