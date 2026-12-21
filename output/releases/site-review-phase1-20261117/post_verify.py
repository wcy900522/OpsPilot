"""Finalize evidence only after the running deployment has refreshed its facts."""
from datetime import datetime
import json
import subprocess

from release import ROOT, HERE, LATEST, RELEASE, digest, ready, write_json

report = json.loads((HERE / 'release.json').read_text())
runtime = json.loads((HERE / 'runtime-verification.json').read_text())
assert report['deployment_complete'] and runtime['finops_snapshot_ready']
assert runtime['migration_revision'] == '0010_ssl_certificates'
finops = next(row for row in runtime['services'] if row['key'] == 'finops')
assert datetime.fromisoformat(finops['observed_at']) >= datetime.fromisoformat(report['published_at'])
smoke_log = (ROOT / 'output/playwright' / RELEASE / 'production-smoke.log').read_text()
smoke = json.loads(smoke_log.split('### Result\n', 1)[1].split('\n', 1)[0])
assert all(value for key, value in smoke.items() if key != 'pageErrors') and not smoke['pageErrors']
for name, sha in report['source_sha256'].items():
    assert digest(ROOT / name) == sha, name
assert digest(ROOT / 'frontend/dist/index.html') == report['released_index_sha256']
ready()
for service in ('infracontrolhub-api', 'infracontrolhub-scheduler'):
    subprocess.run(['systemctl', 'is-active', '--quiet', service], check=True, timeout=5)
since = datetime.fromisoformat(report['published_at']).strftime('%Y-%m-%d %H:%M:%S UTC')
logs = subprocess.run(['journalctl', '-u', 'infracontrolhub-api', '-u', 'infracontrolhub-scheduler',
                       '--since', since, '--grep', '"level":"ERROR"|"level":"CRITICAL"',
                       '--lines', '10', '--no-pager', '-o', 'cat'], capture_output=True, text=True, timeout=45)
assert logs.returncode in (0, 1)
write_json(HERE / 'post-release-errors.json', {'matched_errors': len(logs.stdout.splitlines())})
assert not logs.stdout.strip(), 'Application errors appeared after release; inspect the service journal'
assert json.loads(LATEST.read_text())['release_id'] == RELEASE
report['verification'].update(runtime=runtime, public_browser_smoke=smoke, post_release_checks_passed=True)
write_json(HERE / 'release.json', report)
write_json(LATEST, report)
print(json.dumps({'post_release_checks_passed': True, 'release_id': RELEASE, 'services': len(runtime['services'])}))
