"""Verify the published patch without creating production records."""
from datetime import datetime
import json
import subprocess
import sys

from release import ROOT, HERE, RELEASE, LATEST, digest, ready, write_json

report = json.loads((HERE / 'release.json').read_text())
assert report['deployment_complete']
assert digest(ROOT / 'frontend/dist/index.html') == report['released_index_sha256']
ready()
if '--scheduler-only' in sys.argv:
    runtime = json.loads((HERE / 'runtime-verification.json').read_text())
else:
    result = subprocess.run([
        'runuser', '-u', 'opspilot', '--', 'env', 'PYTHONPATH=.', 'PYTHONDONTWRITEBYTECODE=1',
        str(ROOT / 'backend/venv/release-20261102/bin/python'), str(HERE / 'verify_runtime.py'),
    ], cwd=ROOT / 'backend', text=True, capture_output=True, check=True, timeout=45)
    runtime = json.loads(result.stdout)
    write_json(HERE / 'runtime-verification.json', runtime)
assert datetime.fromisoformat(runtime['verified_at']) >= datetime.fromisoformat(report['published_at'])
since = datetime.fromisoformat(report['published_at']).strftime('%Y-%m-%d %H:%M:%S UTC')
logs = subprocess.run([
    'journalctl', '-u', 'infracontrolhub-scheduler', '--since', since, '--no-pager', '-o', 'cat',
    '--grep', 'Inspect domain SSL certificates and send expiry reminders', '--lines', '20',
], text=True, capture_output=True, check=True, timeout=45).stdout
successes = [line for line in logs.splitlines()
             if 'Inspect domain SSL certificates and send expiry reminders' in line
             and 'executed successfully' in line]
(HERE / 'scheduler-verification.log').write_text('\n'.join(successes[-3:]) + '\n')
assert successes, 'No successful SSL scheduler run observed since publication'
runtime['scheduled_checks_observed'] = len(successes)
write_json(HERE / 'runtime-verification.json', runtime)
browser_log = (ROOT / 'output/playwright' / RELEASE / 'production-smoke.log').read_text()
browser = json.loads(browser_log.split('### Result\n', 1)[1].split('\n', 1)[0])
assert all(browser[key] for key in ('publicEntry', 'loginRedirect', 'ready', 'detailRequiresAuthentication'))
assert not browser['pageErrors']
assert json.loads(LATEST.read_text())['release_id'] == RELEASE
report['verification'].update(runtime=runtime, public_browser_smoke=browser, post_release_checks_passed=True)
write_json(HERE / 'release.json', report)
write_json(LATEST, report)
print(json.dumps({'release_id': RELEASE, **runtime}))
