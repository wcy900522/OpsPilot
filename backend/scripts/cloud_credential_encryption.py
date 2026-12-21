"""Check or re-encrypt stored cloud credentials without calling any cloud API."""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.cloud_credentials import (
    BOUND_PREFIX,
    FIELDS,
    LEGACY_PREFIX,
    CloudCredentialError,
    load_cloud_credential_key,
    read_cloud_credential,
    seal_cloud_credential,
)
from app.core.config import settings
from app.models.cloud_account import CloudAccount


def process_credentials(db: Session, target: str | None = None) -> dict[str, int]:
    query = select(CloudAccount).order_by(CloudAccount.id)
    if target is not None:
        query = query.with_for_update()
    counts = {"accounts": 0, "bound": 0, "legacy_encrypted": 0, "legacy_plaintext": 0, "converted": 0}

    for account in db.scalars(query):
        counts["accounts"] += 1
        for field in FIELDS:
            value = getattr(account, field)
            current = "bound" if value.startswith(BOUND_PREFIX) else (
                "legacy_encrypted" if value.startswith(LEGACY_PREFIX) else "legacy_plaintext"
            )
            try:
                plaintext = read_cloud_credential(value, account.id, account.cloud_type, field)
                if not plaintext:
                    raise CloudCredentialError("Stored cloud credential is empty")
                if target is not None and current != target:
                    sealed = seal_cloud_credential(plaintext, account.id, account.cloud_type, field, bound=target == "bound")
                    if read_cloud_credential(sealed, account.id, account.cloud_type, field) != plaintext:
                        raise CloudCredentialError("Cloud credential verification failed")
                    setattr(account, field, sealed)
                    counts["converted"] += 1
                    current = target
            except CloudCredentialError:
                raise CloudCredentialError(f"Credential verification failed for account {account.id} field {field}") from None
            counts[current] += 1
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_const", const="bound", dest="target", help="re-seal existing values with the dedicated key")
    modes.add_argument("--restore-legacy", action="store_const", const="legacy_encrypted", dest="target", help="re-seal for an older application version")
    args = parser.parse_args()

    engine = create_engine(settings.database_url, hide_parameters=True)
    try:
        if args.target == "bound":
            load_cloud_credential_key(settings.cloud_account_key_file)
        with Session(engine) as db, db.begin():
            if engine.dialect.name == "postgresql":
                if args.target is None:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                db.execute(text("SET LOCAL lock_timeout = '5s'"))
                db.execute(text("SET LOCAL statement_timeout = '30s'"))
            counts = process_credentials(db, args.target)
        print(json.dumps(counts))
    except CloudCredentialError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Database check failed. No credential changes were committed.", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
