"""Read cloud inventory with the candidate code; compare without DB writes."""
from pathlib import Path
from collections import Counter
import json,logging,time
from sqlalchemy import select,text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.services.providers import provider_from_account
import app.models
logging.disable(logging.CRITICAL)
report=[]
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 ids=list(db.scalars(select(CloudAccount.id).order_by(CloudAccount.id)))
 db.rollback()
for account_id in ids:
 start=time.monotonic()
 with SessionLocal() as db:
  db.execute(text('SET TRANSACTION READ ONLY'))
  account=db.get(CloudAccount,account_id);provider=provider_from_account(account)
  result={'account_id':account.id,'cloud_type':account.cloud_type}
  try:
   result['regions']=provider.regions
   collected=provider.sync_resources()
   result.update(count=len(collected.resources),errors=collected.errors,notices=collected.notices,incomplete_types=sorted(collected.incomplete_types),region_names=provider.region_names)
   keys=Counter((r.resource_type.value,r.instance_id) for r in collected.resources)
   result['duplicate_resource_identities']=[{'type':key[0],'id':key[1],'count':count} for key,count in keys.items() if count>1]
   fresh=Counter((r.resource_type.value,r.region) for r in collected.resources)
   existing=Counter((r.resource_type,r.region) for r in db.scalars(select(CloudResource).where(CloudResource.account_id==account_id,CloudResource.inventory_state=='active')))
   result['type_region_counts']=[{'type':key[0],'region':key[1],'collected':fresh[key],'stored_active':existing[key]} for key in sorted(set(fresh)|set(existing),key=str)]
   result['count_differences']=[r for r in result['type_region_counts'] if r['collected']!=r['stored_active']]
  except Exception as exc:
   message=str(exc)
   for secret in (provider.access_key,provider.secret_key):
    if secret:message=message.replace(secret,'[redacted]')
   result['discovery_error']=message[:2000]
  db.rollback()
 result['elapsed_seconds']=round(time.monotonic()-start,2);report.append(result)
 Path('../output/diagnostics/cloud-sync-20261106/live-comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({k:result.get(k) for k in ['account_id','cloud_type','count','errors','discovery_error','count_differences','duplicate_resource_identities','elapsed_seconds']},ensure_ascii=False),flush=True)
