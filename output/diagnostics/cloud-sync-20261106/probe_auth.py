import json,logging,re
from pathlib import Path
from sqlalchemy import text,select
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.services.providers import provider_from_account
from app.services.providers.sdk_utils import as_dict
import app.models
logging.disable(logging.CRITICAL)
result={}
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 account=db.get(CloudAccount,11);p=provider_from_account(account)
 result['ucloud']={'authenticated_encryption_valid':True,'encrypted_public_key':account.access_key.startswith('enc:v1:'),'encrypted_private_key':account.secret_key.startswith('enc:v1:'),'public_whitespace':p.access_key!=p.access_key.strip(),'private_whitespace':p.secret_key!=p.secret_key.strip(),'non_ascii_public':not p.access_key.isascii(),'non_ascii_private':not p.secret_key.isascii(),'updated_at':str(account.updated_at)}
 rows=db.execute(text('SELECT id,status,start_time,resource_count,failed_count FROM sync_tasks WHERE account_id=11 ORDER BY id DESC LIMIT 35')).mappings().all();result['ucloud']['recent_tasks']=[dict(r) for r in rows]
 from ucloud.services.uaccount.client import UAccountClient
 client=p._client(UAccountClient,p._account_config());result['ucloud']['sdk_credentials_match_decrypted_pair']=client.credential.public_key==p.access_key.strip() and client.credential.private_key==p.secret_key.strip()
 from ucloud.services.uhost.client import UHostClient
 try:
  host=provider_from_account(db.get(CloudAccount,11))
  region=db.scalar(text("SELECT region FROM cloud_resources WHERE account_id=11 AND resource_type='ECS' AND region IS NOT NULL LIMIT 1")) or 'cn-bj2'
  client=host._client(UHostClient,{**host._account_config(),'region':region})
  data=client.describe_uhost_instance({'Limit':1,'Offset':0})
  result['ucloud']['existing_region_host_probe']={'success':True,'region':region,'count':len(data.get('UHostSet') or [])}
 except Exception as exc:
  result['ucloud']['existing_region_host_probe']={'success':False,'code':getattr(exc,'code',None),'exception':type(exc).__name__}
 account=db.get(CloudAccount,6);p=provider_from_account(account)
 from volcenginesdkrdsmysql import ListDBInstancesRequest
 try:
  rows=as_dict(p._rds('cn-beijing').list_db_instances(ListDBInstancesRequest(region="cn-beijing",limit=10,offset=0)))
  result['volcengine']={'success':True,'response_keys':list(rows)}
 except Exception as exc:
  code,message,service=p._api_error(exc);result['volcengine']={'exception':type(exc).__name__,'code':code,'message':message,'service':service}
  if not code:
   text_error=str(exc)
   for secret in (p.access_key,p.secret_key):text_error=text_error.replace(secret,'[redacted]')
   result['volcengine']['error']=text_error.split('HTTP response headers:',1)[0][:600]
 db.rollback()
Path('../output/diagnostics/cloud-sync-20261106/auth-probes.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+'\n')
print(json.dumps(result,ensure_ascii=False,default=str))
