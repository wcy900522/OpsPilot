from collections import Counter
import json
import logging

from sqlalchemy import select, text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.enums import ResourceType
from app.services.providers import provider_from_account

logging.disable(logging.CRITICAL)
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    providers = {}
    for cloud in ('aliyun', 'tencent'):
        account = db.scalar(select(CloudAccount).where(CloudAccount.cloud_type == cloud).order_by(CloudAccount.id))
        assert account is not None
        providers[cloud] = provider_from_account(account)

for cloud, provider in providers.items():
    collectors = ({ResourceType.VPC:provider.get_vpc, ResourceType.EIP:provider.get_eip}
                  if cloud == 'aliyun' else {ResourceType.SUBNET:provider.get_subnet})
    provider.collectors = lambda: collectors
    result = provider.sync_resources()
    print(json.dumps({'cloud':cloud,'account_regions':len(provider.regions),
                      'resource_counts':Counter(r.resource_type.value for r in result.resources),
                      'subnet_counts_by_region':Counter(r.region for r in result.resources if r.resource_type == ResourceType.SUBNET),
                      'notice_types':sorted(result.notices), 'error_types':sorted(result.errors),
                      'incomplete_types':sorted(result.incomplete_types)}, ensure_ascii=False), flush=True)
    assert not result.errors
    if cloud == 'aliyun':
        retired = {'cn-nanjing', 'cn-fuzhou'}
        assert not retired.intersection(provider.regions)
        assert not retired.intersection(provider.region_names)
        assert all(region not in notice for region in retired for notice in result.notices.values())
        assert not any(item.region in retired for item in result.resources)
    else:
        assert not result.notices and not result.incomplete_types
