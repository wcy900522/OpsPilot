#!/bin/bash
set -euo pipefail
cd /work/my_cmdb/cloudcmdb
pw=/root/.npm/_npx/31e32ef8478fbf80/node_modules/.bin/playwright-cli
mkdir -p output/playwright/unreported-resource-exclusion-20261209
trap '"$pw" -s=unreported-exclusion-20261209 close' EXIT
"$pw" -s=unreported-exclusion-20261209 open http://129.211.221.190/login --config=/tmp/system-icon-cli-20261207.json
"$pw" -s=unreported-exclusion-20261209 run-code "$(cat /tmp/unreported-resource-exclusion-20261209/verify-ui.js)"
