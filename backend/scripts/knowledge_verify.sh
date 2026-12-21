#!/usr/bin/env bash
# Run via ops-diagnostics/run-guarded.sh; all stages are serial.
set -euo pipefail
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$repo/backend"
python_bin=${KNOWLEDGE_RUNTIME_PYTHON:-$repo/backend/.venv/bin/python}
export APP_ENV=test ADMIN_ACCESS_CIDRS='' ADMIN_MFA_SECRETS_FILE='' AUTH_SECURITY_FAIL_OPEN=false PYTHONPATH=.
case ${1:-backend} in
  backend)
    "$python_bin" -m pytest tests/test_knowledge_center.py tests/test_knowledge_backup.py tests/test_api_authorization_matrix.py tests/test_application_service.py tests/test_resource_visibility.py tests/test_audit_delivery.py -q --tb=short > "$repo/output/knowledge-center/backend-integration.log" 2>&1
    ;;
  components)
    cd "$repo/frontend"
    node tests/components/knowledge-components.cjs > "$repo/output/knowledge-center/vue-components.log" 2>&1
    node tests/components/knowledge-document-state.cjs > "$repo/output/knowledge-center/frontend-state.log" 2>&1
    node --check tests/e2e/knowledge-phase1.mjs
    ;;
  build)
    cd "$repo/frontend"
    NODE_OPTIONS=--max-old-space-size=1024 npm run build -- --outDir /tmp/knowledge-center-dist > "$repo/output/knowledge-center/frontend-build.log" 2>&1
    ;;
  regression)
    "$python_bin" -m pytest tests/ -q --tb=short > "$repo/output/knowledge-center/full-backend-regression.log" 2>&1
    ;;
  *) printf 'Usage: knowledge_verify.sh backend|components|build|regression\n' >&2; exit 64 ;;
esac
