#!/usr/bin/env bash
set -euo pipefail
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$repo/backend"
runtime_python=${KNOWLEDGE_RUNTIME_PYTHON:-$repo/backend/.venv/bin/python}
export APP_ENV=test POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55439 POSTGRES_USER=knowledge_test POSTGRES_DB=knowledge_phase1_test
export POSTGRES_PASSWORD="$(openssl rand -hex 18)"
export REDIS_HOST=127.0.0.1 REDIS_PORT=56389 REDIS_DB=15 REDIS_PASSWORD=''
export JWT_SECRET_KEY="$(openssl rand -hex 32)"
export ADMIN_ACCESS_CIDRS='' ADMIN_MFA_SECRETS_FILE='' AUTH_SECURITY_FAIL_OPEN=false SCHEDULER_ENABLED=false
export OPERATION_AUDIT_ENABLED=false DASHBOARD_CACHE_TTL_SECONDS=0 PYTHONPATH=.
export KNOWLEDGE_STORAGE_DIR=/tmp/knowledge-phase1-attachments
export KNOWLEDGE_BACKUP_DIR=/tmp/knowledge-phase1-backups
backend_pid='' frontend_pid=''
cleanup(){
 if [[ -n "$frontend_pid" ]];then kill "$frontend_pid" 2>/dev/null || true;fi
 if [[ -n "$backend_pid" ]];then kill "$backend_pid" 2>/dev/null || true;fi
 docker stop knowledge-phase1-pg knowledge-phase1-redis >/dev/null 2>&1 || true
}
trap cleanup EXIT
if docker inspect knowledge-phase1-pg >/dev/null 2>&1;then
 export POSTGRES_PASSWORD="$(docker inspect knowledge-phase1-pg --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^POSTGRES_PASSWORD=//p')"
 docker start knowledge-phase1-pg knowledge-phase1-redis >/dev/null
else
 docker run -d --name knowledge-phase1-pg --label purpose=knowledge-phase1-test --memory=160m --cpus=.5 -p 127.0.0.1:55439:5432 -e POSTGRES_USER -e POSTGRES_PASSWORD -e POSTGRES_DB postgres:16-alpine postgres -c shared_buffers=32MB -c max_connections=30 > "$repo/output/knowledge-center/test-pg-container.txt"
 docker run -d --name knowledge-phase1-redis --label purpose=knowledge-phase1-test --memory=48m --cpus=.25 -p 127.0.0.1:56389:6379 redis:7-alpine redis-server --save '' --appendonly no > "$repo/output/knowledge-center/test-redis-container.txt"
fi
# Refuse any different database/user/port before the synthetic fixture reset.
[[ "$POSTGRES_DB" == knowledge_phase1_test && "$POSTGRES_PORT" == 55439 && "$POSTGRES_USER" == knowledge_test ]]
for attempt in $(seq 1 30);do if docker exec knowledge-phase1-pg pg_isready -U knowledge_test -d knowledge_phase1_test >/dev/null;then break;fi;sleep 1;done
if [[ ${KNOWLEDGE_SUPPLEMENTAL:-0} != 1 ]];then
# Recreate only this task's synthetic test database between full E2E runs.
docker exec knowledge-phase1-pg dropdb --if-exists -U knowledge_test knowledge_phase1_test
docker exec knowledge-phase1-pg createdb -U knowledge_test knowledge_phase1_test
"$runtime_python" -m alembic upgrade head > "$repo/output/knowledge-center/migration-upgrade.log" 2>&1
"$runtime_python" -m scripts.knowledge_acceptance_setup > "$repo/output/knowledge-center/acceptance-setup.log" 2>&1
fi
"$runtime_python" -m uvicorn app.main:app --host 127.0.0.1 --port 8019 --lifespan off > "$repo/output/knowledge-center/acceptance-api.log" 2>&1 &
backend_pid=$!
for attempt in $(seq 1 90);do if curl -fsS http://127.0.0.1:8019/api/health/live >/dev/null 2>&1;then break;fi;kill -0 "$backend_pid" 2>/dev/null || exit 1;sleep 1;done
cd "$repo/frontend"
VITE_PROXY_TARGET=http://127.0.0.1:8019 node node_modules/vite/bin/vite.js preview --config tests/e2e/knowledge-vite.config.mjs --outDir "${KNOWLEDGE_FRONTEND_DIST:-$repo/frontend/dist}" --host 127.0.0.1 --port 5179 --strictPort > "$repo/output/knowledge-center/acceptance-vite.log" 2>&1 &
frontend_pid=$!
for attempt in $(seq 1 40);do if curl -fsS http://127.0.0.1:8019/api/health/live >/dev/null 2>&1 && curl -fsS http://127.0.0.1:5179 >/dev/null 2>&1;then break;fi;sleep 1;done
if [[ ${KNOWLEDGE_SUPPLEMENTAL:-0} == 1 ]];then
 node tests/e2e/knowledge-security.mjs > "$repo/output/knowledge-center/browser-security.log" 2>&1
else
 node tests/e2e/knowledge-phase1.mjs > "$repo/output/knowledge-center/browser-run.log" 2>&1
 "$runtime_python" -m scripts.knowledge_pg_validation > "$repo/output/knowledge-center/postgres-validation.log" 2>&1
 "$runtime_python" -m scripts.knowledge_backup_acceptance > "$repo/output/knowledge-center/backup-auto-acceptance.log" 2>&1
fi
