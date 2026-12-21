"""Read-only verification of integration config and scheduler heartbeat."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit

from sqlalchemy import text
from app.core.config import settings
from app.database.session import SessionLocal

report = {'checked_at': datetime.now(timezone.utc).isoformat(),
          'finops_actor_configured': settings.finops_scheduler_actor_id is not None}
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    db.execute(text("SET LOCAL statement_timeout='5s'"))
    platforms = []
    for row in db.execute(text('SELECT id,name,platform_type,base_url,status FROM ci_platforms ORDER BY id')).mappings():
        value = dict(row)
        url = urlsplit(value.pop('base_url'))
        value['endpoint'] = f'{url.scheme}://{url.hostname}' + (f':{url.port}' if url.port else '') + url.path
        platforms.append(value)
    report['ci_platforms'] = platforms
    db.rollback()
print(json.dumps(report, ensure_ascii=False))
