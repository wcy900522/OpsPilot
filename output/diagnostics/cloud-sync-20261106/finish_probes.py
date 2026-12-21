"""Read-only vendor checks with no credentials, signatures or payloads exported."""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import logging

import httpx
from sqlalchemy import select, text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.services.providers import provider_from_account
from ucloud.core.auth import Credential
import app.models

logging.disable(logging.CRITICAL)
result = {'checked_at': datetime.now(timezone.utc).isoformat()}
sample = {'Action': 'DescribeUHostInstance', 'Region': 'cn-bj2', 'Limit': 10}
sample_key = '46f09bb9fab4f12dfc160dae12273d5332b5debe'
sample_public = 'ucloudsomeone@example.com1296235120854146120'
result['sdk_matches_official_signature_example'] = (
    Credential(sample_public, sample_key).verify_ac(sample.copy())
    == 'cba5cf5ec4d4233d206b1b54951e3787350a642f'
)
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    account = db.scalar(select(CloudAccount).where(CloudAccount.cloud_type == 'ucloud'))
    provider = provider_from_account(account)
    params = {'Action': 'GetRegion', 'PublicKey': provider.access_key.strip()}
    independent_signature = hashlib.sha1((''.join(key + str(params[key]) for key in sorted(params))
        + provider.secret_key.strip()).encode()).hexdigest()
    sdk_signature = Credential(provider.access_key.strip(), provider.secret_key.strip()).verify_ac({'Action': 'GetRegion'})
    result['ucloud'] = {'account_id': account.id, 'account_updated_at': account.updated_at.isoformat(),
        'sdk_and_independent_signatures_match': independent_signature == sdk_signature,
        'requests': []}
    params['Signature'] = independent_signature
    for kind in ['json', 'form']:
        try:
            kwargs = {'json': params} if kind == 'json' else {'data': params}
            response = httpx.post('https://api.ucloud.cn', timeout=15, **kwargs)
            data = response.json()
            result['ucloud']['requests'].append({'format': kind, 'http_status': response.status_code,
                'retcode': data.get('RetCode'), 'message': data.get('Message'),
                'request_id': data.get('RequestId') or response.headers.get('x-ucloud-request-uuid')})
        except Exception as exc:
            result['ucloud']['requests'].append({'format': kind, 'exception': type(exc).__name__})
    account = db.scalar(select(CloudAccount).where(CloudAccount.cloud_type == 'huawei'))
    provider = provider_from_account(account)
    collected = provider.get_security_group()
    current = {item.instance_id for item in collected}
    existing = db.scalars(select(CloudResource).where(CloudResource.account_id == account.id,
        CloudResource.resource_type == 'SECURITY_GROUP', CloudResource.inventory_state == 'active')).all()
    scanned = set(provider.regions)
    missing = [item for item in existing if item.instance_id not in current and item.region in scanned]
    unqueried = [item for item in existing if item.region not in scanned]
    result['huawei'] = {'account_id': account.id, 'scanned_regions': provider.regions,
        'security_groups_returned': len(collected),
        'security_groups_stored_active': len(existing),
        'confirmed_missing_security_groups': len(missing),
        'confirmed_missing_by_region': dict(Counter(item.region for item in missing)),
        'unqueried_historical_security_groups': len(unqueried),
        'unqueried_regions': sorted({item.region for item in unqueried}),
        'scan_failures': provider._region_scan_failures, 'scan_skips': provider._region_scan_skips}
    db.rollback()
Path('../output/diagnostics/cloud-sync-20261106/final-probes.json').write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(result, ensure_ascii=False), flush=True)
