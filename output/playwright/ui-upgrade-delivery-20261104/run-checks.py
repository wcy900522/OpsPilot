"""Run review-only browser scenarios through Playwright CLI and save results."""
import json, os, subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parent
cli = '/root/.codex/skills/playwright/scripts/playwright_cli.sh'
env = {**os.environ, 'npm_config_offline': 'true'}
for name in sys.argv[1:]:
    print('Running ' + name, flush=True)
    result = subprocess.run(['bash', cli, '-s=delivery', 'run-code', '--filename', str(root / (name + '.js'))], capture_output=True, text=True, env=env)
    (root / (name + '.log')).write_text(result.stdout + '\n' + result.stderr)
    if '### Result\n' not in result.stdout:
        print(result.stdout[-2000:] + result.stderr[-2000:], flush=True)
        raise SystemExit(1)
    data = json.JSONDecoder().raw_decode(result.stdout.split('### Result\n', 1)[1])[0]
    (root / (name + '.json')).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    checks = data.get('checks', [])
    print(json.dumps({'stage': name, 'checks': len(checks), 'passed': all(item['pass'] for item in checks), 'failure': data.get('failure'), 'errors': data.get('errors', [])}, ensure_ascii=False), flush=True)
    if result.returncode or data.get('failure') or data.get('errors') or not all(item['pass'] for item in checks):
        raise SystemExit(1)
