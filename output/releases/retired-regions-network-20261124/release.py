"""Release network inventory fixes and retire the confirmed Aliyun regions."""
from __future__ import annotations

import fcntl
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from sqlalchemy import func, select, text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.cloud_resource_center import CloudRegion

ROOT = Path('/work/my_cmdb/cloudcmdb')
BACKEND = ROOT / 'backend'
STAGE = Path('/tmp/opspilot-retired-regions-20261124')
RELEASE = 'retired-regions-network-20261124'
EVIDENCE = ROOT / 'output/releases' / RELEASE
BACKUP = ROOT.parent / 'backups' / RELEASE
RECEIPT = EVIDENCE / 'release.json'
VENV_PYTHON = BACKEND / 'venv/release-20261102/bin/python'
REGIONS = frozenset({'cn-fuzhou', 'cn-nanjing'})

spec = spec_from_file_location('_last_release', ROOT / 'output/releases/public-access-hardening-20261123/release.py')
assert spec and spec.loader
base = module_from_spec(spec)
spec.loader.exec_module(base)


def runtime():
    return base.state() | {'database': base.db_state(), 'credentials': base.cloud_credentials()}


def write_receipt(data):
    base.write(RECEIPT, base.json_bytes(data))


def directory_rows(db, *, lock=False):
    query = select(CloudRegion).where(CloudRegion.provider_type == 'aliyun', CloudRegion.region_id.in_(REGIONS))
    return db.scalars(query.with_for_update() if lock else query).all()


def inventory(db):
    rows = db.execute(select(CloudResource.region, CloudResource.inventory_state, func.count())
        .where(CloudResource.cloud_type == 'aliyun', CloudResource.region.in_(REGIONS))
        .group_by(CloudResource.region, CloudResource.inventory_state)).all()
    return [list(row) for row in rows]


def directory_snapshot(rows):
    return sorted(({'code': row.region_id, 'enabled': row.enabled, 'is_deleted': row.is_deleted} for row in rows),
                  key=lambda row: row['code'])


def retire_scope():
    with SessionLocal.begin() as db:
        db.execute(text("SET LOCAL lock_timeout = '5s'"))
        rows = directory_rows(db, lock=True)
        before = {'directory': directory_snapshot(rows), 'inventory': inventory(db)}
        base.write(BACKUP / 'retired-region-state-before.json', base.json_bytes(before))
        for row in rows:
            row.enabled = False
            row.is_deleted = True
        archived = 0
        if any(state == 'active' for _, state, _ in before['inventory']):
            from app.services.sync_service import _prune_disabled_regions

            accounts = db.scalars(select(CloudAccount).where(CloudAccount.cloud_type == 'aliyun')).all()
            archived = sum(_prune_disabled_regions(db, account, confirmed_retired=REGIONS, include_disabled=False)
                           for account in accounts)
        db.flush()
        after = {'directory':directory_snapshot(rows), 'inventory':inventory(db)}
        base.require(not any(state == 'active' for _, state, _ in after['inventory']), 'A retired asset remains active')
    return {'before': before, 'after': after, 'assets_removed_from_active_inventory': archived}


def rollback_sources(plan):
    base.verify_sources(BACKUP / 'source-before', plan, 'before')
    for relative in plan:
        if relative.startswith('backend/app/'):
            base.write(ROOT / relative, (BACKUP / 'source-before' / relative).read_bytes())
    base.restart()
    return runtime()


def publish():
    base.require(not RECEIPT.exists() and not BACKUP.exists(), 'Release already exists')
    report_log = (STAGE / 'tests.log').read_text()
    passed = re.search(r'\b(\d+) passed, (\d+) skipped, \d+ warnings in', report_log)
    base.require(passed is not None and ' failed,' not in report_log, 'Expected a passing full regression')
    plan = json.loads((STAGE / 'source-manifest.json').read_bytes())
    for phase in ('before', 'after'):
        base.verify_sources(STAGE / ('source-' + phase), plan, phase)
    base.verify_sources(ROOT, plan, 'after')
    before = runtime()
    base.idle()
    BACKUP.mkdir(mode=0o700)
    EVIDENCE.mkdir(exist_ok=True)
    for phase in ('source-before','source-after'):
        shutil.copytree(STAGE / phase, BACKUP / phase)
    base.write(BACKUP / 'source-manifest.json', base.json_bytes(plan))
    base.write(EVIDENCE / 'release.py', Path(__file__).read_bytes())
    base.write(EVIDENCE / 'verify.py', (STAGE / 'verify.py').read_bytes())
    report = {'release_id':RELEASE, 'published': False, 'deployment_complete': False, 'started_at':base.timestamp(),
              'before':before, 'source_sha256':plan, 'backup':str(BACKUP),
              'tests':dict(zip(('passed','skipped'), map(int, passed.groups())))}
    write_receipt(report)
    try:
        base.restart()
        after = runtime()
        for name, old_pid in before['processes'].items():
            base.require(after['processes'][name] != old_pid, 'Expected both services to load the release')
        base.require(after['database']['revision'] == before['database']['revision'], 'Unexpected schema revision change')
        base.require(after['credentials'] == before['credentials'], 'Credential check changed')
        base.require(after['admin_controls'] == before['admin_controls'], 'Admin enforcement changed')
        report['retirement'] = retire_scope()
        report.update(published=True, published_at=base.timestamp(), after=after)
    except Exception as exc:
        report['error'] = type(exc).__name__
        try:
            report['rollback'] = rollback_sources(plan)
        finally:
            write_receipt(report)
        raise
    write_receipt(report)
    return {key:report[key] for key in ('published','published_at','retirement')}


def verify():
    report = json.loads(RECEIPT.read_bytes())
    base.require(report['published'], 'Expected a published release')
    base.verify_sources(ROOT, report['source_sha256'], 'after')
    environment = os.environ | {'PYTHONPATH': str(BACKEND), 'PYTHONDONTWRITEBYTECODE': '1',
                                'CLOUD_ACCOUNT_KEY_FILE': '/etc/opspilot/cloud-account.key', 'CLOUD_ACCOUNT_BOUND_WRITES': 'true'}
    result = subprocess.run(['runuser','-u','opspilot','--',str(VENV_PYTHON),str(EVIDENCE/'verify.py')],
                            env=environment,cwd=BACKEND,capture_output=True,text=True,timeout=75)
    base.require(result.returncode == 0, 'The released cloud collectors did not pass read-only verification')
    probes = [json.loads(line) for line in result.stdout.splitlines()]
    base.require({row['cloud'] for row in probes} == {'aliyun','tencent'}, 'Expected both clouds in validation')
    with SessionLocal() as db:
        db.execute(text('SET TRANSACTION READ ONLY'))
        after = {'directory': directory_snapshot(directory_rows(db)), 'inventory':inventory(db)}
        base.require(all(not row['enabled'] and row['is_deleted'] for row in after['directory']), 'A retired directory record is visible')
        base.require(not any(state=='active' for _, state, _ in after['inventory']), 'A retired resource is visible')
    report.update(deployment_complete=True, verified_at=base.timestamp(), after=runtime(), cloud_probes=probes)
    write_receipt(report)
    return {'deployment_complete':True,'retirement':after,'cloud_probes':probes}


def rollback():
    report = json.loads(RECEIPT.read_bytes())
    base.require(report['published'], 'Expected a published release')
    plan = report['source_sha256']
    base.verify_sources(ROOT, plan, 'after')
    base.idle()
    report['rollback'] = rollback_sources(plan)
    report.update(published=False,deployment_complete=False,rolled_back_at=base.timestamp())
    write_receipt(report)
    return report['rollback']


if __name__ == '__main__':
    with Path('/run/opspilot-public-access-release.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = {'publish':publish,'verify':verify,'rollback':rollback}[sys.argv[1]]()
    print(json.dumps(result,ensure_ascii=False),flush=True)
