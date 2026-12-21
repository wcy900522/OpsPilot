"""Publish the scoped cloud collection fix to the native API and scheduler."""
from __future__ import annotations

import fcntl
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

ROOT = Path('/work/my_cmdb/cloudcmdb')
BACKEND = ROOT / 'backend'
STAGE = Path('/tmp/opspilot-cloud-scan-20261124')
RELEASE = 'cloud-collection-repair-20261124'
EVIDENCE = ROOT / 'output/releases' / RELEASE
BACKUP = ROOT.parent / 'backups' / RELEASE
RECEIPT = EVIDENCE / 'release.json'
VENV_PYTHON = BACKEND / 'venv/release-20261102/bin/python'
PACKAGES = ('huaweicloudsdkevs', 'huaweicloudsdkims')
VERSION = '3.1.204'
BASE_RELEASE = ROOT / 'output/releases/public-access-hardening-20261123/release.py'
spec = spec_from_file_location('_last_release', BASE_RELEASE)
assert spec and spec.loader
base = module_from_spec(spec)
spec.loader.exec_module(base)


def record(value):
    base.write(RECEIPT, base.json_bytes(value))


def require(condition, message):
    base.require(condition, message)


def current_runtime():
    return base.state() | {'database': base.db_state(), 'credentials': base.cloud_credentials()}


def py_command(*args, timeout=35):
    result = subprocess.run([str(VENV_PYTHON), *args], cwd=BACKEND, capture_output=True, text=True, timeout=timeout)
    require(result.returncode == 0, f'Production interpreter verification returned {result.returncode}')
    return result.stdout.strip()


def site_packages():
    path = Path(py_command('-c', 'import sysconfig; print(sysconfig.get_path("purelib"))'))
    require(path.is_dir() and path.is_relative_to(BACKEND / 'venv/release-20261102'), 'Unexpected production package directory')
    return path


def installed_files(directory):
    return [path for name in PACKAGES for path in (directory / name, directory / f'{name}-{VERSION}.dist-info')]


def verify_installed():
    code = ('from importlib.metadata import version; '
            'from huaweicloudsdkevs.v2 import EvsClient; from huaweicloudsdkims.v2 import ImsClient; '
            'import app.services.providers.huawei as h; '
            'assert h._STORAGE_SDK_ERROR is None; '
            'import json; print(json.dumps({name:version(name) for name in ("huaweicloudsdkevs","huaweicloudsdkims")}))')
    versions = json.loads(py_command('-c', code))
    require(versions == dict.fromkeys(PACKAGES, VERSION), 'Unexpected SDK version')
    return versions


def restore(plan, packages, restart):
    base.verify_sources(BACKUP / 'source-before', plan, 'before')
    for relative in plan:
        if relative.startswith('backend/app/') or relative == 'backend/requirements.txt':
            base.write(ROOT / relative, (BACKUP / 'source-before' / relative).read_bytes())
    package_archive = BACKUP / 'rolled-back-packages'
    package_archive.mkdir(exist_ok=True)
    for path in packages:
        if path.exists():
            path.replace(package_archive / path.name)
    if restart:
        base.restart()
    return current_runtime()


def publish():
    require(not RECEIPT.exists() and not BACKUP.exists(), 'Release already prepared')
    plan = json.loads((STAGE / 'source-manifest.json').read_text())
    for phase in ('before','after'):
        base.verify_sources(STAGE / ('source-' + phase), plan, phase)
    base.verify_sources(ROOT, plan, 'after')
    expected_wheels = json.loads((STAGE / 'wheels/manifest.json').read_text())
    require(set(expected_wheels) == {f'{name}-{VERSION}-py3-none-any.whl' for name in PACKAGES}, 'Unexpected wheel manifest')
    require(all(base.digest(STAGE / 'wheels' / name) == digest for name, digest in expected_wheels.items()), 'SDK wheel hash mismatch')
    paths = installed_files(site_packages())
    require(all(not path.exists() for path in paths), 'An SDK already exists in the production virtual environment')
    before = current_runtime()
    base.idle()
    BACKUP.mkdir(mode=0o700)
    EVIDENCE.mkdir(exist_ok=True)
    for phase in ('source-before','source-after'):
        shutil.copytree(STAGE / phase, BACKUP / phase)
    shutil.copytree(STAGE / 'wheels', BACKUP / 'wheels')
    base.write(BACKUP / 'source-manifest.json', base.json_bytes(plan))
    base.write(EVIDENCE / 'release.py', Path(__file__).read_bytes())
    base.write(EVIDENCE / 'runtime-check.py', (STAGE / 'runtime-check.py').read_bytes())
    report = {'release_id': RELEASE, 'deployment_complete': False, 'published': False,
              'backup': str(BACKUP), 'started_at': base.timestamp(), 'before': before,
              'source_sha256': plan, 'sdk_wheel_sha256': expected_wheels}
    record(report)
    restarted = False
    try:
        wheel_dir = BACKUP / 'wheels'
        py_command('-m', 'pip', 'install', '--no-index', '--no-deps', '--no-compile', '--require-hashes',
                   '--find-links', str(wheel_dir), '-r', str(wheel_dir / 'requirements.txt'))
        report['sdk_versions'] = verify_installed()
        base.verify_sources(ROOT, plan, 'after')
        base.idle()
        restarted = True
        base.restart()
        after = current_runtime()
        require(all(after['processes'][unit] != before['processes'][unit] for unit in (base.API, base.SCHEDULER)),
                'Both services must load the candidate')
        require(after['database']['revision'] == before['database']['revision'], 'Database revision changed')
        require(after['credentials'] == before['credentials'], 'Cloud credential verification changed')
        require(after['admin_controls'] == before['admin_controls'], 'Administrator enforcement changed')
        report.update(published=True, published_at=base.timestamp(), after=after)
        record(report)
    except Exception as exc:
        report['failure_type'] = type(exc).__name__
        report['error_at'] = base.timestamp()
        try:
            report['rollback'] = restore(plan, paths, restarted)
        finally:
            record(report)
        raise
    return {field: report[field] for field in ('published', 'published_at', 'sdk_versions', 'after')}


def verify():
    report = json.loads(RECEIPT.read_text())
    require(report['published'] and not report.get('rolled_back_at'), 'Expected a published version')
    base.verify_sources(ROOT, report['source_sha256'], 'after')
    environment = os.environ | {'PYTHONPATH': str(BACKEND), 'PYTHONDONTWRITEBYTECODE': '1',
                                'CLOUD_ACCOUNT_KEY_FILE': '/etc/opspilot/cloud-account.key', 'CLOUD_ACCOUNT_BOUND_WRITES': 'true'}
    result = subprocess.run(['runuser', '-u', 'opspilot', '--', str(VENV_PYTHON), str(EVIDENCE / 'runtime-check.py')],
                            cwd=BACKEND, env=environment, timeout=115, capture_output=True, text=True)
    require(result.returncode == 0, 'Read-only live checks did not complete')
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    cloud = {row['cloud']: row for row in rows if 'cloud' in row}
    report['readonly_vendor_probes'] = rows
    report['after'] = current_runtime()
    base.write(EVIDENCE / 'readonly-probes.json', base.json_bytes(rows))
    try:
        require(rows[0]['sdk_versions'] == report['sdk_versions'], 'Service account SDK import differs')
        baidu = cloud['baidu']
        catalogue = set(baidu['catalogue_regions'])
        require(catalogue >= {'bj','bd','cd','gz','su','fsh','fwh','hkg'}, 'Baidu live region catalogue is incomplete')
        require(baidu['regions'] and set(baidu['regions']) == catalogue.difference(baidu['configured_excluded_regions']),
                'Baidu scan regions differ from the account configuration')
        huawei = cloud['huawei']
        for product in ('disk','snapshot','image','redis'):
            require(not huawei[product].get('call_failed') and not huawei[product]['errors'], f'Huawei {product} live query failed')
        require(all(not huawei[product]['unscanned_regions'] for product in ('disk','image','redis')), 'Expected all eligible Huawei regions to be read')
        require(huawei['region_count'] > 0, 'Huawei returned no eligible regions')
        report['deployment_complete'] = True
        report['verified_at'] = base.timestamp()
    finally:
        record(report)
    return {'deployment_complete': report['deployment_complete'], 'readonly_vendor_probes': rows}


def rollback():
    report = json.loads(RECEIPT.read_text())
    require(report['published'] and not report.get('rolled_back_at'), 'Expected an active published version')
    plan = report['source_sha256']
    base.verify_sources(ROOT, plan, 'after')
    base.idle()
    report['rollback'] = restore(plan, installed_files(site_packages()), True)
    report.update(published=False, deployment_complete=False, rolled_back_at=base.timestamp())
    record(report)
    return report['rollback']


if __name__ == '__main__':
    with Path('/run/opspilot-public-access-release.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = {'publish': publish, 'verify': verify, 'rollback': rollback}[sys.argv[1]]()
    print(json.dumps(result, ensure_ascii=False), flush=True)
