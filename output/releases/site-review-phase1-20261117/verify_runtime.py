"""Read-only checks using the production service user and current schema."""
from datetime import datetime, timezone
import json

from sqlalchemy import text
from app.database.session import SessionLocal
from app.schemas.dashboard import ServiceHealthOut
from app.services.dashboard_service import get_service_health

report = {'verified_at': datetime.now(timezone.utc).isoformat()}
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    db.execute(text("SET LOCAL statement_timeout='10s'"))
    report['migration_revision'] = db.scalar(text('SELECT version_num FROM alembic_version'))
    report['resource_count'] = db.scalar(text('SELECT count(*) FROM cloud_resources'))
    health = ServiceHealthOut.model_validate(get_service_health(db))
    report['services'] = [{'key': row.key, 'status': row.status, 'freshness': row.freshness,
                           'observed_at': row.observed_at,
                           'checks': [check.model_dump() for check in row.checks]} for row in health.items]
    finops = next(row for row in health.items if row.key == 'finops')
    report['finops_snapshot_ready'] = finops.freshness == 'fresh' and bool(finops.checks)
    report['schedule_dispatch_record_count'] = db.scalar(text(
        "SELECT count(*) FROM platform_health_snapshots WHERE service_key='finops_daily_dispatch'"
    ))
    db.rollback()
assert report['migration_revision'] == '0010_ssl_certificates'
print(json.dumps(report, ensure_ascii=False, indent=2))
