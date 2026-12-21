"""Read-only checks of persisted operational status, without active cloud probes."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time

from sqlalchemy import text
from app.core.config import settings
from app.core.redis_client import get_redis
from app.database.session import SessionLocal


def safe(value):
    if isinstance(value, dict):
        return {key: safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        value = re.sub(r'(?i)(password|secret(?:_key)?|access_key(?:_id)?|token)([\s\"\x27:=]+)[^\s,;\}\]]+', r'\1\2[redacted]', value)
        value = re.sub(r'(https?://)[^\s/@]+:[^\s/@]+@', r'\1[redacted]@', value)
        value = re.sub(r'(https?://[^\s?]+)\?[^\s]+', r'\1?[redacted]', value)
        return value[:2000]
    return value


queries = {
    'schema': 'SELECT version_num FROM alembic_version',
    'platform_health': 'SELECT service_key,status,detail,observed_at,expires_at,error FROM platform_health_snapshots ORDER BY service_key',
    'latest_cloud_sync': 'SELECT DISTINCT ON (account_id) id,account_id,status,start_time,end_time,failed_count,error_message FROM sync_tasks ORDER BY account_id,start_time DESC,id DESC',
    'sync_24h': "SELECT status,count(*) FROM sync_tasks WHERE start_time >= now()-interval '24 hours' GROUP BY status",
    'sync_active': "SELECT id,account_id,status,start_time FROM sync_tasks WHERE status IN ('queued','running') ORDER BY start_time LIMIT 20",
    'finops_24h': "SELECT status,count(*) FROM finops_tasks WHERE created_at >= now()-interval '24 hours' GROUP BY status",
    'finops_errors': "SELECT id,action,status,created_at,error_message FROM finops_tasks WHERE status='failed' AND created_at >= now()-interval '24 hours' ORDER BY id DESC LIMIT 10",
    'discovery_24h': "SELECT status,count(*) FROM kubernetes_discovery_runs WHERE started_at >= now()-interval '24 hours' GROUP BY status",
    'monitor_sources': 'SELECT id,name,status,last_error,last_sync_at FROM monitor_datasource WHERE enabled AND NOT is_deleted',
    'monitor_alerts': "SELECT source,severity,status,count(*) FROM monitor_alert WHERE NOT is_deleted AND status IN ('firing','active','acknowledged') GROUP BY source,severity,status",
    'ssl_summary': 'SELECT count(*) AS total,count(*) FILTER (WHERE enabled) AS enabled,count(*) FILTER (WHERE enabled AND probe_status=\'error\') AS probe_errors FROM ssl_certificates',
}
report = {'checked_at': datetime.now(timezone.utc).isoformat()}
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    db.execute(text("SET LOCAL statement_timeout='5s'"))
    for name, query in queries.items():
        report[name] = [safe(dict(row)) for row in db.execute(text(query)).mappings()]
    db.rollback()
client = get_redis()
report['redis_ping'] = bool(client and client.ping())
spool = Path(settings.operation_audit_spool_dir)
pending = list(spool.glob('*.json')) if spool.exists() else []
report['audit_spool'] = {'pending': len(pending), 'invalid': len(list(spool.glob('*.invalid'))) if spool.exists() else 0,
                         'oldest_pending_age_seconds': round(time.time() - min(p.stat().st_mtime for p in pending)) if pending else None}
print(json.dumps(report, ensure_ascii=False))
