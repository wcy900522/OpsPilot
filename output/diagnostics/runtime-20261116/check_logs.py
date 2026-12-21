"""Bounded read-only production log checks, with credential redaction."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
NOW = datetime.now(timezone.utc)


def redact(value):
    value = str(value)
    value = re.sub(r'(?i)(password|secret(?:_key)?|access_key(?:_id)?|authorization|token)([\s\"\x27:=]+)[^\s,;\}\]]+', r'\1\2[redacted]', value)
    value = re.sub(r'AKIA[A-Z0-9]{16}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', '[redacted]', value)
    value = re.sub(r'(https?://)[^\s/@]+:[^\s/@]+@', r'\1[redacted]@', value)
    value = re.sub(r'(https?://[^\s?]+)\?[^\s]+', r'\1?[redacted]', value)
    if '[parameters:' in value:
        value = value.split('[parameters:', 1)[0] + '[parameters omitted]'
    return value[:1500]


def journal(unit=None, kernel=False):
    args = ['journalctl', '--no-pager', '-o', 'json', '--lines', '60', '--since', '-1 hour',
            '--grep', '(?i)error|exception|traceback|failed|warning|missed|timeout']
    if kernel:
        args = ['journalctl', '-k', '--no-pager', '-o', 'json', '--lines', '15', '--since', '-24 hours',
                '--grep', '(?i)out of memory|oom-kill|killed process|i/o error|no space left|hung task']
    elif unit:
        args.extend(['-u', unit])
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=45)
    except subprocess.TimeoutExpired:
        return {'read_error': 'journal query timed out'}
    if result.returncode not in (0, 1):
        return {'read_error': redact(result.stderr)}
    rows = []
    for line in result.stdout.splitlines():
        item = json.loads(line)
        timestamp = datetime.fromtimestamp(int(item['__REALTIME_TIMESTAMP']) / 1e6, timezone.utc)
        rows.append({'time': timestamp.isoformat(), 'priority': item.get('PRIORITY'), 'message': redact(item.get('MESSAGE'))})
    return {'sample_count': len(rows), 'events': rows}


def tail(path, size):
    with Path(path).open('rb') as stream:
        stream.seek(0, 2)
        stream.seek(max(0, stream.tell() - size))
        return stream.read().decode('utf-8', errors='replace').splitlines()


def nginx():
    errors = [redact(line) for line in tail('/var/log/nginx/cloudcmdb_error.log', 32768)
              if line.startswith(NOW.astimezone().strftime('%Y/%m/%d'))][-20:]
    failures = []
    status_counts = {}
    count = 0
    for line in tail('/var/log/nginx/cloudcmdb_access.log', 1048576):
        stamp = re.search(r'\[([^]]+)\]', line)
        match = re.search(r'"[A-Z]+ ([^\"]*) HTTP/[^\"]*" (\d{3})', line)
        if not stamp or not match:
            continue
        try:
            when = datetime.strptime(stamp[1], '%d/%b/%Y:%H:%M:%S %z')
        except ValueError:
            continue
        if not 0 <= (NOW - when).total_seconds() <= 3600:
            continue
        count += 1
        status = match[2]
        status_counts[status] = status_counts.get(status, 0) + 1
        if status.startswith('5'):
            failures.append({'time': when.isoformat(), 'status': status, 'path': redact(match[1].split('?')[0])})
    return {'error_log_today_tail': errors, 'access_last_hour_in_last_1MiB': count,
            'status_counts': status_counts, 'server_errors': failures[-30:]}


if '--nginx-only' in sys.argv:
    report = json.loads((HERE / 'logs.json').read_text())
else:
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {name: pool.submit(journal, name) for name in ('infracontrolhub-api', 'infracontrolhub-scheduler')}
        futures['kernel'] = pool.submit(journal, kernel=True)
        report = {'checked_at': NOW.isoformat(), 'journals': {name: future.result() for name, future in futures.items()}}
report['nginx'] = nginx()
(HERE / 'logs.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(report, ensure_ascii=False))
