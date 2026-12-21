"""Verify released collectors against configured accounts using read-only calls."""
from __future__ import annotations

from importlib.metadata import version
import json
import logging
import re

from sqlalchemy import select, text

from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.services.providers import provider_from_account

logging.disable(logging.CRITICAL)


def summarize(region_errors):
    findings = []
    for region, message in region_errors:
        token = re.search(r'\b(AccountPrivilegeInsufficient|ServiceNotEnabled|[45]\d\d|[A-Z][A-Z_.]+\.[0-9]+)\b', message)
        findings.append([region, token.group(1) if token else 'unclassified'])
    return sorted(findings)


def collect(provider, method):
    provider._region_scan_failures = []
    provider._region_scan_skips = []
    try:
        resources = getattr(provider, method)()
    except Exception:
        return {'call_failed': True}
    return {'count': len(resources), 'errors': summarize(provider._region_scan_failures),
            'unscanned_regions': sorted({region for region, _ in provider._region_scan_skips})}


with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    providers = {}
    for name, regions in {'baidu': None, 'huawei': None, 'jdcloud': ['cn-north-1'], 'volcengine': ['cn-beijing']}.items():
        account = db.scalar(select(CloudAccount).where(CloudAccount.cloud_type == name).order_by(CloudAccount.id))
        providers[name] = provider_from_account(account, regions) if account else None

print(json.dumps({'sdk_versions': {name: version(name) for name in ('huaweicloudsdkevs', 'huaweicloudsdkims')}}), flush=True)
for name, provider in providers.items():
    if not provider:
        print(json.dumps({'cloud': name, 'account_configured': False}), flush=True)
        continue
    if name == 'baidu':
        regions = provider.regions
        catalogue = sorted(provider.region_names)
        excluded = {str(code).strip() for code in (provider.provider_config.get('excluded_regions') or [])}
        payload = {'regions': regions, 'catalogue_regions': catalogue,
                   'configured_excluded_regions': sorted(excluded.intersection(catalogue))}
    elif name == 'huawei':
        payload = {'region_count': len(provider.regions), 'unopened_project_regions': provider._unopened_regions}
        for product, method in {'disk': 'get_disk', 'snapshot': 'get_snapshot', 'image': 'get_image', 'redis': 'get_redis'}.items():
            payload[product] = collect(provider, method)
    elif name == 'jdcloud':
        payload = {'oss': collect(provider, 'get_oss')}
    else:
        payload = {'rds': collect(provider, 'get_rds'), 'resource_center': collect(provider, 'get_native_inventory')}
    print(json.dumps({'cloud': name, **payload}), flush=True)
