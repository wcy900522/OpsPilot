#!/usr/bin/env bash
# Exit non-zero when the configured certificate expires within the threshold.
set -euo pipefail

certificate_path="${1:-/work/SSL/www.ichctl.com.pem}"
threshold_days="${TLS_EXPIRY_WARN_DAYS:-21}"

if [[ ! -r "$certificate_path" ]]; then
  echo "TLS certificate is unreadable: $certificate_path" >&2
  exit 2
fi

if ! openssl x509 -checkend "$((threshold_days * 86400))" -noout -in "$certificate_path"; then
  echo "TLS certificate expires within ${threshold_days} days: $certificate_path" >&2
  exit 1
fi

openssl x509 -enddate -noout -in "$certificate_path"
