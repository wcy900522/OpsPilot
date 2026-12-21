#!/bin/bash
set -euo pipefail
cd /work/my_cmdb/cloudcmdb/backend
PYTHONPATH=. venv/release-20261102/bin/python /tmp/opspilot-build-69f03af-dIwmlYgN/check_queues.py
systemctl is-active --quiet infracontrolhub-scheduler.service
trap 'systemctl start infracontrolhub-scheduler.service' EXIT
systemctl stop infracontrolhub-scheduler.service
bash /work/my_cmdb/ops-diagnostics/run-guarded.sh bash /tmp/unreported-resource-exclusion-20261209/verify-browser.sh
