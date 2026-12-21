"""Sequential browser review of the frozen operations/admin build, with owned cleanup."""
import json
import os
from pathlib import Path
import subprocess
import threading
import sys
import time
import urllib.request

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
SOURCE = Path('/tmp/ich-login-background-20261110-release-source')
BUILD = Path('/tmp/ich-login-background-20261110-release-build')
if '--baseline' in sys.argv:
    sys.argv.remove('--baseline')
    BUILD = ROOT / 'frontend/dist'
    SOURCE = ROOT / 'frontend'
CLI = '/root/.codex/skills/playwright/scripts/playwright_cli.sh'
ENV = {**os.environ, 'npm_config_offline': 'true'}
SESSION = 'login-background-20261110'
samples = []
stop = threading.Event()


def sample():
    while not stop.is_set():
        values = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
        samples.append({'time': time.time(), **{key: int(values[key].split()[0]) for key in ('MemAvailable', 'SwapTotal', 'SwapFree')}})
        stop.wait(2)


def cli(*args, timeout=240):
    result = subprocess.run(['bash', CLI, '--session', SESSION, *args], cwd=ROOT, env=ENV,
                            capture_output=True, text=True, timeout=timeout)
    return result


if __name__ == '__main__':
    assert (BUILD / 'index.html').exists()
    log = (HERE / 'preview.log').open('w')
    server = subprocess.Popen(['node', str(ROOT / 'frontend/node_modules/vite/bin/vite.js'), 'preview',
                               '--host', '127.0.0.1', '--port', '5190', '--strictPort', '--outDir', str(BUILD)],
                              cwd=SOURCE, env=ENV, stdout=log, stderr=subprocess.STDOUT)
    monitor = threading.Thread(target=sample, daemon=True)
    monitor.start()
    try:
        for _ in range(30):
            if server.poll() is not None:
                raise RuntimeError('Preview exited; inspect preview.log')
            try:
                with urllib.request.urlopen('http://127.0.0.1:5190', timeout=1) as response:
                    assert response.status == 200
                break
            except OSError:
                time.sleep(.2)
        opened = cli('open', 'about:blank', '--config', str(HERE / 'browser-config.json'))
        (HERE / 'open.log').write_text(opened.stdout + opened.stderr)
        assert opened.returncode == 0, opened.stdout[-2000:] + opened.stderr[-2000:]
        snapshot = cli('snapshot')
        (HERE / 'initial-snapshot.log').write_text(snapshot.stdout + snapshot.stderr)
        assert snapshot.returncode == 0
        groups = sys.argv[1:] or json.loads((HERE / 'groups.json').read_text())
        for name in [item for group in groups for item in ['fixtures', group]]:
            print('Reviewing ' + name, flush=True)
            result = cli('run-code', '--filename', str(HERE / (name + '.js')))
            (HERE / (name + '.log')).write_text(result.stdout + '\n' + result.stderr)
            assert '### Result\n' in result.stdout, result.stdout[-2500:] + result.stderr[-1000:]
            data = json.JSONDecoder().raw_decode(result.stdout.split('### Result\n', 1)[1])[0]
            (HERE / (name + '.json')).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
            checks = data.get('checks', [])
            print(json.dumps({'scenario': name, 'checks': len(checks), 'failed': [c for c in checks if not c['pass']],
                              'failure': data.get('failure'), 'errors': data.get('errors', [])}, ensure_ascii=False), flush=True)
            assert result.returncode == 0 and not data.get('failure') and not data.get('errors')
            assert all(check['pass'] for check in checks)
            if name.endswith('-check'):
                closed = cli('close', timeout=30)
                assert closed.returncode == 0
                if name != groups[-1]:
                    reopened = cli('open', 'about:blank', '--config', str(HERE / 'browser-config.json'))
                    assert reopened.returncode == 0
                    assert cli('snapshot').returncode == 0
    finally:
        try:
            result = cli('close', timeout=30)
            (HERE / 'close.log').write_text(result.stdout + result.stderr)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            log.close()
            stop.set()
            monitor.join(timeout=3)
            (HERE / 'resource-samples.json').write_text(json.dumps(samples, indent=2) + '\n')
            if samples:
                print(json.dumps({'min_available_mib': round(min(s['MemAvailable'] for s in samples) / 1024),
                                  'max_swap_used_mib': round(max(s['SwapTotal'] - s['SwapFree'] for s in samples) / 1024)}), flush=True)
