"""Diff a live database's schema against the Alembic baseline.

Used before stamping an unstamped database (see ``entrypoint.sh``): it answers
"is this schema actually equivalent to the baseline, or has it drifted?" without
touching either database.

    python -m scripts.schema_diff                       # live DB vs baseline
    python -m scripts.schema_diff --baseline-url URL    # explicit baseline

Building the baseline reference requires an empty database to apply
``alembic upgrade head`` into. Pass ``--baseline-url`` pointing at a scratch
database, or set ``SCHEMA_DIFF_BASELINE_URL``.

Exit code is 0 when the schemas match (ignoring ``--ignore-table`` entries) and
1 when they differ, so this is usable as a deployment gate.
"""
from __future__ import annotations

import argparse
import os
import sys

from sqlalchemy import create_engine, text

_COLUMN_QUERY = text(
    """
    SELECT table_name, column_name, data_type, is_nullable
    FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name <> 'alembic_version'
    ORDER BY table_name, column_name
    """
)


def _snapshot(url: str) -> dict[str, tuple[str, str]]:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            return {
                f"{row.table_name}.{row.column_name}": (row.data_type, row.is_nullable)
                for row in conn.execute(_COLUMN_QUERY)
            }
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live-url",
        default=None,
        help="database to inspect (default: the app's configured database)",
    )
    parser.add_argument(
        "--baseline-url",
        default=os.environ.get("SCHEMA_DIFF_BASELINE_URL"),
        help="database holding a freshly applied baseline",
    )
    parser.add_argument(
        "--ignore-table",
        action="append",
        default=[],
        help="table to exclude (repeatable); use for known pre-baseline leftovers",
    )
    args = parser.parse_args()

    if not args.baseline_url:
        parser.error(
            "--baseline-url (or SCHEMA_DIFF_BASELINE_URL) is required: point it at a "
            "scratch database with 'alembic upgrade head' already applied."
        )

    live_url = args.live_url
    if not live_url:
        from app.core.config import settings

        live_url = settings.database_url

    ignored = set(args.ignore_table)

    def _keep(key: str) -> bool:
        return key.split(".", 1)[0] not in ignored

    live = {k: v for k, v in _snapshot(live_url).items() if _keep(k)}
    base = {k: v for k, v in _snapshot(args.baseline_url).items() if _keep(k)}

    missing = sorted(set(base) - set(live))
    extra = sorted(set(live) - set(base))
    shared = set(base) & set(live)
    type_diff = sorted(k for k in shared if base[k][0] != live[k][0])
    null_diff = sorted(k for k in shared if base[k][1] != live[k][1])

    print(f"live     : {live_url.rsplit('@', 1)[-1]}  ({len(live)} columns)")
    print(f"baseline : {args.baseline_url.rsplit('@', 1)[-1]}  ({len(base)} columns)")
    if ignored:
        print(f"ignored  : {', '.join(sorted(ignored))}")
    print()

    if missing:
        print(f"MISSING in live ({len(missing)}) — inserts touching these will fail:")
        for key in missing:
            print(f"  - {key}  {base[key][0]}")
    if type_diff:
        print(f"\nTYPE MISMATCH ({len(type_diff)}) — highest risk:")
        for key in type_diff:
            print(f"  ! {key}: baseline={base[key][0]} live={live[key][0]}")
    if null_diff:
        print(f"\nNULLABILITY MISMATCH ({len(null_diff)}):")
        for key in null_diff:
            print(f"  ~ {key}: baseline nullable={base[key][1]} live={live[key][1]}")
    if extra:
        print(f"\nEXTRA in live ({len(extra)}) — usually harmless leftovers:")
        for key in extra:
            print(f"  + {key}  {live[key][0]}")

    drifted = bool(missing or extra or type_diff or null_diff)
    print("\nRESULT:", "DRIFT DETECTED" if drifted else "schemas match")
    return 1 if drifted else 0


if __name__ == "__main__":
    sys.exit(main())
