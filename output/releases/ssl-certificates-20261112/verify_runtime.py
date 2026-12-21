"""Post-deployment read-only verification and a real public TLS observation."""
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess
from sqlalchemy import text
from app.database.session import SessionLocal
from app.services.ssl_certificate_service import inspect_certificate

HERE = Path(__file__).resolve().parent
report = {'verified_at': datetime.now(timezone.utc).isoformat()}
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    report['migration_revision'] = db.scalar(text('SELECT version_num FROM alembic_version'))
    report['certificate_count'] = db.scalar(text('SELECT count(*) FROM ssl_certificates'))
    report['resource_count'] = db.scalar(text('SELECT count(*) FROM cloud_resources'))
    report['notification_channel_count'] = db.scalar(text('SELECT count(*) FROM monitor_notification WHERE enabled = true AND is_deleted = false'))
    assert report['migration_revision'] == '0010_ssl_certificates'
    assert report['certificate_count'] == 0 and report['resource_count'] == 154
    db.rollback()
logs = subprocess.run(['journalctl', '-u', 'infracontrolhub-scheduler', '--since', '2026-11-12 17:40:00',
                       '--no-pager', '-o', 'cat'], capture_output=True, text=True, check=True).stdout
successes = [line for line in logs.splitlines() if 'Inspect domain SSL certificates and send expiry reminders' in line and 'executed successfully' in line]
assert successes, 'Certificate scheduler has not executed successfully'
report['scheduled_checks_observed'] = len(successes)
(HERE / 'scheduler-verification.log').write_text('\n'.join(successes[-3:]) + '\n')
try:
    observed = inspect_certificate('www.baidu.com', 443)
    report['real_tls_check'] = {'domain': 'www.baidu.com', 'verified': observed['verified'],
                                'not_before': observed['not_before'].isoformat(), 'not_after': observed['not_after'].isoformat()}
except Exception as exc:
    report['real_tls_check'] = {'domain': 'www.baidu.com', 'error': type(exc).__name__, 'completed': False}
(HERE / 'runtime-verification.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report))
