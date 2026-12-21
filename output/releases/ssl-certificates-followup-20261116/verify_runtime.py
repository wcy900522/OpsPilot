"""Read-only database counts and a public TLS check as the service user."""
from datetime import datetime, timezone
import json

from sqlalchemy import text

from app.database.session import SessionLocal
from app.services.ssl_certificate_service import inspect_certificate

report = {'verified_at': datetime.now(timezone.utc).isoformat()}
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    report['migration_revision'] = db.scalar(text('SELECT version_num FROM alembic_version'))
    report['certificate_count'] = db.scalar(text('SELECT count(*) FROM ssl_certificates'))
    report['resource_count'] = db.scalar(text('SELECT count(*) FROM cloud_resources'))
    report['notification_channel_count'] = db.scalar(text(
        'SELECT count(*) FROM monitor_notification WHERE enabled = true AND is_deleted = false'
    ))
    assert report['migration_revision'] == '0010_ssl_certificates'
    db.rollback()
observed = inspect_certificate('www.baidu.com', 443)
report['real_tls_check'] = {
    'domain': 'www.baidu.com', 'verified': observed['verified'],
    'not_before': observed['not_before'].isoformat(), 'not_after': observed['not_after'].isoformat(),
}
assert observed['verified']
print(json.dumps(report, indent=2))
