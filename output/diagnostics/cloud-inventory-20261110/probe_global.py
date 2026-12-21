"""Read-only global inventory/domain probe. Never serialize credentials."""
from pathlib import Path
from datetime import datetime,timezone
import json,logging,time
from sqlalchemy import select,text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.services.providers import provider_from_account
from app.services.providers.inventory_api import safe_error
from app.services.providers.sdk_utils import json_value
logging.disable(logging.CRITICAL)
HERE=Path(__file__).resolve().parent
results=[]
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 accounts=list(db.scalars(select(CloudAccount).order_by(CloudAccount.id)))
 providers=[(a.id,a.cloud_type,provider_from_account(a)) for a in accounts]
 db.rollback()
for account_id,cloud,provider in providers:
 result={'account_id':account_id,'cloud_type':cloud,'checked_at':datetime.now(timezone.utc).isoformat(),'probes':[]}
 for key,method in [('native',provider.get_native_inventory),('dns',provider.get_dns),('domains',provider.get_domain)]:
  started=time.monotonic();provider._region_scan_skips=[];provider._region_scan_failures=[]
  try:
   resources=method()
   item={'kind':key,'count':len(resources),'resources':[{'resource_type':r.resource_type.value,'instance_id':r.instance_id,'instance_name':r.instance_name,'region':r.region,'raw_data':r.raw_data} for r in resources],
    'skips':provider._region_scan_skips,'failures':provider._region_scan_failures}
  except Exception as exc:item={'kind':key,'error':safe_error(provider,exc)}
  if key=='native':item['catalog']=getattr(provider,'_native_catalog',[])
  item['elapsed_seconds']=round(time.monotonic()-started,2);result['probes'].append(item)
  print(json.dumps({'account_id':account_id,'cloud_type':cloud,**{k:v for k,v in item.items() if k not in ('resources','catalog')},'catalog_types':len(item.get('catalog',[]))},ensure_ascii=False),flush=True)
  (HERE/'global-probes-in-progress.json').write_text(json.dumps(results+[result],ensure_ascii=False,indent=2,default=json_value)+'\n')
 results.append(result)
(HERE/'global-probes.json').write_text(json.dumps(results,ensure_ascii=False,indent=2,default=json_value)+'\n')
