#!/usr/bin/env bash
set -e

echo "[entrypoint] Waiting for PostgreSQL at ${POSTGRES_HOST:-postgres}:${POSTGRES_PORT:-5432} ..."
python - <<'PY'
import os, time, sys
import socket

host = os.getenv("POSTGRES_HOST", "postgres")
port = int(os.getenv("POSTGRES_PORT", "5432"))
deadline = time.time() + 60
while time.time() < deadline:
    try:
        with socket.create_connection((host, port), timeout=3):
            print("[entrypoint] PostgreSQL is reachable.")
            sys.exit(0)
    except OSError:
        time.sleep(2)
print("[entrypoint] FATAL: PostgreSQL not reachable after 60s.", file=sys.stderr)
sys.exit(1)
PY

echo "[entrypoint] Running database migrations / bootstrap ..."
if ! python -m app.database.init_db; then
    echo "[entrypoint] FATAL: database bootstrap failed; refusing to start." >&2
    exit 1
fi

echo "[entrypoint] Starting application: $*"
exec "$@"
