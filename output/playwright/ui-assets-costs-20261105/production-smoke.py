import json
from pathlib import Path
import verify

verify.SESSION += '-production'
destination = verify.ROOT / 'output/releases/ui-20261106-phase5-assets-costs'
try:
    result = verify.cli('open', 'http://129.211.221.190/', '--config', str(verify.HERE / 'browser-config.json'))
    assert result.returncode == 0, result.stdout[-2000:]
    result = verify.cli('snapshot')
    (destination / 'initial-snapshot.log').write_text(result.stdout + result.stderr)
    assert result.returncode == 0
    result = verify.cli('run-code', '--filename', str(verify.HERE / 'production-smoke.js'))
    (destination / 'browser-smoke.log').write_text(result.stdout + result.stderr)
    assert '### Result\n' in result.stdout, result.stdout[-2000:] + result.stderr[-1000:]
    data = json.JSONDecoder().raw_decode(result.stdout.split('### Result\n', 1)[1])[0]
    (destination / 'browser-smoke.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    assert result.returncode == 0 and all(c['pass'] for c in data['checks']) and not data.get('errors') and not data.get('failures')
    print(json.dumps({'production_browser_checks': len(data['checks']), 'errors': data.get('errors'), 'failures': data.get('failures')}), flush=True)
finally:
    result = verify.cli('close', timeout=30)
    (destination / 'browser-close.log').write_text(result.stdout + result.stderr)
