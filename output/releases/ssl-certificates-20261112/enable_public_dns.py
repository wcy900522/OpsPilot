"""Enable the tested per-module public DNS setting without changing system DNS."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys

from app.core.config import Settings

ROOT = Path('/work/my_cmdb/cloudcmdb')
HERE = Path(__file__).resolve().parent
BACKUP = ROOT.parent / 'backups/ssl-certificates-20261112'
sys.path.insert(0, str(HERE))
from publish import ready, restart

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def replace_env(contents, original_stat):
    target = ROOT / 'backend/.env'
    temporary = target.with_name('.env.ssl-next')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IMODE(original_stat.st_mode))
    with os.fdopen(descriptor, 'w') as stream:
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())
    os.chown(temporary, original_stat.st_uid, original_stat.st_gid)
    os.replace(temporary, target)

if __name__ == '__main__':
    assert '98 passed' in (HERE / 'dns-fix-tests.log').read_text()
    assert not (BACKUP / 'backend.env.before-public-dns').exists(), 'DNS update already attempted'
    report = json.loads((HERE / 'release.json').read_text())
    assert report['deployment_complete'] and digest(ROOT / 'frontend/dist/index.html') == report['released_index_sha256']
    ready()
    (HERE / 'release-before-dns-fix.json').write_text(json.dumps(report, indent=2) + '\n')
    service_name = 'backend/app/services/ssl_certificate_service.py'
    config_name = 'backend/app/core/config.py'
    old_service = BACKUP / 'source-released' / service_name
    assert digest(old_service) == report['source_sha256'][service_name]
    dns_before = BACKUP / 'dns-before'
    dns_before.mkdir()
    shutil.copy2(old_service, dns_before / 'ssl_certificate_service.py')
    config_before = (ROOT / config_name).read_text().replace(
        '    # Explicit public DNS option for certificate probes behind fake-IP resolvers.\n'
        '    ssl_certificate_dns_resolver: Literal["system", "cloudflare"] = "system"\n', '', 1)
    compile(config_before, config_name, 'exec')
    config_backup = BACKUP / 'source-before' / config_name
    config_backup.parent.mkdir(parents=True, exist_ok=True)
    config_backup.write_text(config_before)
    (dns_before / 'config.py').write_text(config_before)
    environment = ROOT / 'backend/.env'
    before_stat = environment.stat()
    before_env = environment.read_text()
    descriptor = os.open(BACKUP / 'backend.env.before-public-dns', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        stream.write(before_env)
    updated = re.sub(r'^SSL_CERTIFICATE_DNS_RESOLVER=.*\n?', '', before_env, flags=re.MULTILINE).rstrip('\n') + '\nSSL_CERTIFICATE_DNS_RESOLVER=cloudflare\n'
    try:
        replace_env(updated, before_stat)
        assert Settings(_env_file=str(environment)).ssl_certificate_dns_resolver == 'cloudflare'
        restart()
        ready()
        # Verify in the actual scheduler user's environment using the persisted setting.
        result = subprocess.run([
            'systemd-run', '--quiet', '--wait', '--pipe', '--collect', '--unit=ich-ssl-persisted-dns-check',
            '--property=User=opspilot', '--property=Group=opspilot',
            '--property=WorkingDirectory=/work/my_cmdb/cloudcmdb/backend', '--property=PrivateTmp=true', '--property=ProtectSystem=strict',
            str(ROOT / 'backend/.venv/bin/python'), '-c',
            'import json; from app.core.config import settings; from app.services.ssl_certificate_service import inspect_certificate; '
            'cert=inspect_certificate("www.baidu.com",443); print(json.dumps({"domain":"www.baidu.com",'
            '"resolver":settings.ssl_certificate_dns_resolver,"verified":cert["verified"],'
            '"not_before":cert["not_before"].isoformat(),"not_after":cert["not_after"].isoformat()}))',
        ], capture_output=True, text=True, timeout=40, check=True)
        observed = json.loads(result.stdout)
        assert observed['resolver'] == 'cloudflare' and observed['verified'] is True
    except Exception:
        replace_env(before_env, before_stat)
        shutil.copy2(dns_before / 'ssl_certificate_service.py', ROOT / service_name)
        shutil.copy2(dns_before / 'config.py', ROOT / config_name)
        restart()
        ready()
        raise
    for name in [service_name, config_name]:
        report['source_sha256'][name] = digest(ROOT / name)
        target = BACKUP / 'source-released' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    report['stage_validation']['backend_tests'] = 98
    report['verification']['public_dns_resolver'] = 'cloudflare'
    report['verification']['real_tls_check'] = observed
    report['verification']['dns_fix_applied_at'] = datetime.now(timezone.utc).isoformat()
    report['rollback_script'] = 'output/releases/ssl-certificates-20261112/rollback.py'
    for path in [HERE / 'release.json', ROOT / 'output/releases/latest-ui-release.json']:
        path.write_text(json.dumps(report, indent=2) + '\n')
    (HERE / 'public-dns-verification.json').write_text(json.dumps(observed, indent=2) + '\n')
    print(json.dumps({'updated': True, 'public_dns_resolver': 'cloudflare', 'real_tls_check': observed}))
