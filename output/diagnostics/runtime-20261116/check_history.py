"""Bounded summary of errors outside the latest one-hour window."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
result = subprocess.run([
    'journalctl', '-u', 'infracontrolhub-api', '-u', 'infracontrolhub-scheduler',
    '--since', '-24 hours', '--grep', '"level":"ERROR"|"level":"CRITICAL"|daily FinOps jobs skipped',
    '--lines', '30', '--no-pager', '-o', 'json',
], text=True, capture_output=True, check=False, timeout=45)
assert result.returncode in (0, 1), 'Could not read service history'
events = []
for line in result.stdout.splitlines():
    entry = json.loads(line)
    raw = str(entry.get('MESSAGE', ''))
    try:
        value = json.loads(raw)
        events.append({key: value.get(key) for key in ('timestamp', 'level', 'logger', 'message')})
    except ValueError:
        events.append({'message': raw[:1000]})
pid = subprocess.run(['systemctl', 'show', 'infracontrolhub-scheduler', '-p', 'MainPID', '--value'],
                     text=True, capture_output=True, check=True, timeout=5).stdout.strip()
path = Path('/proc') / pid / 'root/tmp/opspilot-scheduler-heartbeat'
age = round(time.time() - float(path.read_text()), 2)
report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'sample_count': len(events),
          'events': events, 'scheduler_heartbeat_age_seconds': age, 'scheduler_heartbeat_fresh': 0 <= age < 45}
(HERE / 'history.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(report, ensure_ascii=False))
