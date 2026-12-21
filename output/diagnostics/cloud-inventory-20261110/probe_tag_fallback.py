from pathlib import Path
import json,logging
from collections import Counter
from sqlalchemy import select,text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.services.providers import provider_from_account
from app.services.providers.sdk_utils import as_dict
from app.services.providers.native_inventory import _all_pages
from app.services.providers.inventory_api import safe_error
logging.disable(logging.CRITICAL)
result={}
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 account=db.scalar(select(CloudAccount).where(CloudAccount.cloud_type=='volcengine'))
 provider=provider_from_account(account);db.rollback()
try:
 from volcenginesdktag import TAGApi,GetResourcesRequest
 from volcenginesdkcore import ApiClient
 client=TAGApi(ApiClient(provider._configuration('cn-beijing')))
 rows=_all_pages(lambda token:as_dict(client.get_resources(GetResourcesRequest(max_results=100,next_token=token))),'resource_tag_mapping_list','next_token')
 result={'count':len(rows),'types':dict(Counter(str(r.get('service_name'))+':'+str(r.get('resource_type')) for r in rows)),'resources':rows}
except Exception as exc:result={'error':safe_error(provider,exc)}
Path('../output/diagnostics/cloud-inventory-20261110/tag-fallback-probe.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='resources'},ensure_ascii=False))
