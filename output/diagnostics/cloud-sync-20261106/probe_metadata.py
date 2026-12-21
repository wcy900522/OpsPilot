"""Read-only vendor probes, without credential exports or inventory writes."""
import hashlib,json,logging
from pathlib import Path
from sqlalchemy import select,text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.services.providers import provider_from_account
import app.models
import httpx
logging.disable(logging.CRITICAL)
report={}
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 for account in db.scalars(select(CloudAccount).where(CloudAccount.cloud_type.in_(['ucloud','huawei','volcengine','jdcloud'])).order_by(CloudAccount.id)):
  provider=provider_from_account(account)
  def safe(exc):
   message=str(exc)
   for secret in (provider.access_key,provider.secret_key):
    if secret:message=message.replace(secret,'[redacted]')
   return message.split('HTTP response headers:',1)[0][:1600]
  result={'account_id':account.id}
  if account.cloud_type=='ucloud':
   from ucloud.services.uaccount.client import UAccountClient
   client=provider._client(UAccountClient,provider._account_config())
   for name in ['get_region','get_project_list']:
    try:result[name]={'success':True,'rows':len((getattr(client,name)() or {}).get('Regions' if name=='get_region' else 'ProjectSet',[]))}
    except Exception as exc:result[name]={'success':False,'error':safe(exc),'retcode':getattr(exc,'code',None)}
   params={'Action':'GetRegion','PublicKey':provider.access_key.strip()}
   payload=''.join(k+str(params[k]) for k in sorted(params))+provider.secret_key.strip()
   params['Signature']=hashlib.sha1(payload.encode()).hexdigest()
   data=httpx.post('https://api.ucloud.cn',json=params,timeout=20).json()
   result['official_json_request']={k:data.get(k) for k in ['RetCode','Message','Action']}
   recent=db.execute(text("SELECT status,min(start_time) AS first,max(start_time) AS last,count(*) AS runs FROM sync_tasks WHERE account_id=:id GROUP BY status"),{'id':account.id}).mappings().all()
   result['task_history']=[dict(r) for r in recent]
  elif account.cloud_type=='huawei':
   regions=provider.regions;projects=provider._region_project_ids()
   result['regions']=regions;result['region_names']=provider._region_names;result['project_names']=list(projects)
   result['catalogue_without_project']=[r for r in regions if r not in projects]
   obs=provider._obs(regions[0]).listBuckets(isQueryLocation=True)
   result['obs_location_status']=obs.status
   body=getattr(obs,'body',None);result['buckets']=[{'name':b.name,'location':getattr(b,'location',None)} for b in (getattr(body,'buckets',[]) or [])]
  elif account.cloud_type=='volcengine':
   result['regions']=provider.regions
   from volcenginesdkrdsmysql import ListDBInstancesRequest
   try:response=provider._rds('cn-beijing').list_db_instances(ListDBInstancesRequest(page_number=1,page_size=1));result['rds_list']={'success':True}
   except Exception as exc:
    code,message,service=provider._api_error(exc);result['rds_list']={'success':False,'code':code,'message':message,'service':service}
  elif account.cloud_type=='jdcloud':
   result['regions']=provider.regions
  report[account.cloud_type]=result
  print(json.dumps({account.cloud_type:result},ensure_ascii=False,default=str),flush=True)
 db.rollback()
Path('../output/diagnostics/cloud-sync-20261106/metadata-probes.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str)+'\n')
