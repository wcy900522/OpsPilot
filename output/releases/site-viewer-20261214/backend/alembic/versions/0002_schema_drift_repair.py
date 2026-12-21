"""Repair schema drift between the models and databases built by ``create_all``.

Revision ID: 0002_schema_drift_repair
Revises: 0001_baseline
Create Date: 2026-08-27

Background
----------
Before the squashed baseline, container deployments bootstrapped the schema with
``Base.metadata.create_all`` plus a hand-written ``ensure_columns()`` patch, and
never ran Alembic. ``create_all`` builds tables that match the models *at the
time it first runs* and never ALTERs an existing table afterwards, so long-lived
databases drifted from the models as those models evolved.

A column-level diff of the production database against the baseline found:

* 3 missing ``updated_at`` columns on the Windows audit-log tables. Those models
  use ``TimestampMixin``, so **every insert into them has been failing** — all
  three tables were empty, which is what that failure looks like from the
  outside.
* 1 type mismatch: ``ops_command_audit_unified.session_id`` was VARCHAR where the
  model declares INTEGER.
* 7 missing NOT NULL constraints on the unified session/audit tables.

Every statement here is guarded by an ``information_schema`` check, so this is a
no-op on a database created from the baseline and safe to re-run.
"""
from __future__ import annotations

from alembic import op

revision = "0002_schema_drift_repair"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


_MISSING_UPDATED_AT = (
    "ops_windows_command_logs",
    "ops_windows_file_audit_logs",
    "ops_windows_service_logs",
)

# (table, column, backfill expression used before SET NOT NULL)
_MISSING_NOT_NULL = (
    ("ops_command_audit_unified", "created_at", "now()"),
    ("ops_command_audit_unified", "updated_at", "now()"),
    ("ops_sessions_unified", "created_at", "now()"),
    ("ops_sessions_unified", "updated_at", "now()"),
    ("ops_sessions_unified", "duration_seconds", "0"),
    ("ops_sessions_unified", "protocol", "'unknown'"),
    ("ops_sessions_unified", "session_type", "'unknown'"),
)


def upgrade() -> None:
    # --- 1. Restore the missing TimestampMixin columns -------------------- #
    for table in _MISSING_UPDATED_AT:
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.tables
                           WHERE table_schema='public' AND table_name='{table}')
                   AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                                   WHERE table_schema='public' AND table_name='{table}'
                                     AND column_name='updated_at') THEN
                    ALTER TABLE {table}
                        ADD COLUMN updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
                END IF;
            END $$;
            """
        )

    # --- 2. Fix the session_id type + foreign-key target ------------------ #
    # This is not just a type change. The model declares
    # ``ops_command_audit_unified.session_id`` as an INTEGER FK onto
    # ``ops_sessions_unified.id`` (the surrogate PK), while drifted databases
    # have a VARCHAR column whose FK points at ``ops_sessions_unified.session_id``
    # (the business key). So the repair has to re-point the reference, not cast
    # it: existing values are looked up through the business key to find the
    # matching PK. A raw ``::INTEGER`` cast would either fail or, worse, produce
    # references to unrelated rows.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.columns
                       WHERE table_schema='public'
                         AND table_name='ops_command_audit_unified'
                         AND column_name='session_id'
                         AND data_type='character varying') THEN

                -- The old constraint targets the business key; it cannot
                -- survive the column becoming an integer.
                ALTER TABLE ops_command_audit_unified
                    DROP CONSTRAINT IF EXISTS ops_command_audit_unified_session_id_fkey;

                -- PostgreSQL forbids a subquery inside ALTER ... USING, so the
                -- translation goes through a temporary column: business key ->
                -- surrogate PK via a join. Rows whose session no longer exists
                -- become NULL, which the column allows; dropping the audit row
                -- instead would destroy evidence.
                ALTER TABLE ops_command_audit_unified
                    ADD COLUMN session_id__int INTEGER;

                UPDATE ops_command_audit_unified a
                    SET session_id__int = s.id
                    FROM ops_sessions_unified s
                    WHERE s.session_id = a.session_id;

                ALTER TABLE ops_command_audit_unified DROP COLUMN session_id;
                ALTER TABLE ops_command_audit_unified
                    RENAME COLUMN session_id__int TO session_id;

                ALTER TABLE ops_command_audit_unified
                    ADD CONSTRAINT ops_command_audit_unified_session_id_fkey
                    FOREIGN KEY (session_id)
                    REFERENCES ops_sessions_unified(id) ON DELETE CASCADE;
            END IF;
        END $$;
        """
    )

    # --- 3. Restore the NOT NULL constraints ------------------------------ #
    for table, column, fallback in _MISSING_NOT_NULL:
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_schema='public' AND table_name='{table}'
                             AND column_name='{column}' AND is_nullable='YES') THEN
                    UPDATE {table} SET {column} = {fallback} WHERE {column} IS NULL;
                    ALTER TABLE {table} ALTER COLUMN {column} SET NOT NULL;
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    """Relax the constraints again; the added columns are intentionally kept.

    Dropping ``updated_at`` would discard audit timestamps, and the tables were
    unusable without it — reverting that part is never the right recovery.
    """
    for table, column, _ in _MISSING_NOT_NULL:
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_schema='public' AND table_name='{table}'
                             AND column_name='{column}' AND is_nullable='NO') THEN
                    ALTER TABLE {table} ALTER COLUMN {column} DROP NOT NULL;
                END IF;
            END $$;
            """
        )
