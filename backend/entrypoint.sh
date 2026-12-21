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

# ---------------------------------------------------------------------------
# Schema bootstrap (audit finding P0-04).
#
# This used to run `python -m app.database.init_db`, i.e. `create_all` plus a
# hand-written `ensure_columns()` patch, and never touched Alembic. Two problems:
#
#   1. `create_all` never ALTERs an existing table, so long-lived databases
#      drifted from the models as those models changed. A column diff against
#      production found 3 missing columns (making every insert into the Windows
#      audit-log tables fail), one column whose type and FK target were both
#      wrong, and 7 missing NOT NULL constraints.
#   2. `alembic_version` was never stamped, so the migration history and the
#      real schema had no relationship to each other.
#
# The audit's suggested fix — just run `alembic upgrade head` — would have broken
# every fresh deployment: the pre-baseline migration chain was only executable up
# to revision 0007 (26 of 128 tables) because later revisions ALTER tables no
# migration ever created. Those 49 revisions are archived under
# alembic/versions_archive_pre_baseline/ and replaced by a squashed
# `0001_baseline` generated from the models, verified column-for-column
# (1674 columns) against `create_all` output.
#
# Three cases, handled explicitly rather than guessed at:
#   * empty database           -> upgrade head (baseline creates everything)
#   * versioned database       -> upgrade head (normal incremental path)
#   * populated, but unstamped -> STOP. Auto-stamping could silently declare an
#     out-of-date schema current. An operator must confirm with an explicit
#     `alembic stamp`, after reviewing docs/database/schema-baseline.md.
# ---------------------------------------------------------------------------
echo "[entrypoint] Inspecting database state ..."
DB_STATE="$(python - <<'PY'
from sqlalchemy import inspect
from app.database.session import engine

inspector = inspect(engine)
tables = set(inspector.get_table_names())
if not tables:
    print("empty")
elif "alembic_version" in tables:
    with engine.connect() as conn:
        from sqlalchemy import text
        row = conn.execute(text("SELECT version_num FROM alembic_version")).first()
    print("versioned" if row else "unstamped")
else:
    print("unstamped")
PY
)"

case "${RUN_MIGRATIONS:-true}" in
  true|TRUE|1)
    ;;
  false|FALSE|0)
    echo "[entrypoint] RUN_MIGRATIONS=false; relying on the API migration gate."
    DB_STATE="skip"
    ;;
  *)
    echo "[entrypoint] FATAL: RUN_MIGRATIONS must be true or false." >&2
    exit 1
    ;;
esac

case "$DB_STATE" in
  empty|versioned)
    echo "[entrypoint] Database state: ${DB_STATE}. Running 'alembic upgrade head' ..."
    if ! alembic upgrade head; then
        echo "[entrypoint] FATAL: migrations failed; refusing to start." >&2
        exit 1
    fi
    ;;
  unstamped)
    cat >&2 <<'MSG'
[entrypoint] FATAL: the database contains tables but no Alembic revision.

This happens when the schema was bootstrapped by the old `create_all` path.
Refusing to guess: stamping a drifted schema as current would hide real
differences from the models, and upgrading would try to recreate existing
tables.

An operator must decide, once:

  1. Diff the live schema against the baseline:
         python -m scripts.schema_diff        # see docs/database/schema-baseline.md
  2. If it matches the baseline (modulo known leftovers):
         alembic stamp 0001_baseline && alembic upgrade head
  3. If it does not match, repair the differences first, then stamp.

MSG
    exit 1
    ;;
  skip)
    ;;
  *)
    echo "[entrypoint] FATAL: could not determine database state ('${DB_STATE}')." >&2
    exit 1
    ;;
esac

# Bootstrap *data* (admin user, default roles/permissions) is separate from
# schema and stays idempotent. `init_db --seed-only` skips create_all entirely.
echo "[entrypoint] Seeding bootstrap data ..."
if ! python -m app.database.init_db --seed-only; then
    echo "[entrypoint] FATAL: data seeding failed; refusing to start." >&2
    exit 1
fi

echo "[entrypoint] Starting application: $*"
exec "$@"
