"""Read only account/sync/inventory diagnostics; never export credentials."""
import json,re
from pathlib import Path
from sqlalchemy import text
from app.database.session import SessionLocal

def clean(value):
    value=re.sub(r'(?i)(accesskey(?:id)?|secret(?:id|key)?|signature|token)([\s"=:]+)[^\s,;"&]+',r'\1\2[redacted]',str(value or ''))
    value=re.sub(r'https?://[^\s;]+','[vendor endpoint]',value)
    return value[:6000]
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    accounts=db.execute(text('SELECT id, name, cloud_type, status, provider_config FROM cloud_accounts ORDER BY id')).mappings().all()
    result=[]
    for a in accounts:
        tasks=db.execute(text('SELECT id,status,start_time,end_time,resource_count,success_count,failed_count,error_message FROM sync_tasks WHERE account_id=:id ORDER BY id DESC LIMIT 3'),{'id':a['id']}).mappings().all()
        inventory=db.execute(text('SELECT resource_type,region,inventory_state,count(*) AS count FROM cloud_resources WHERE account_id=:id GROUP BY resource_type,region,inventory_state ORDER BY resource_type,region'),{'id':a['id']}).mappings().all()
        config=a['provider_config'] or {}
        result.append({'id':a['id'],'name':a['name'],'cloud_type':a['cloud_type'],'status':a['status'],'config_keys':list(config),'configured_regions':{k:v for k,v in config.items() if k in ('regions','region','region_id','project_regions','site')},'tasks':[{**dict(t),'error_message':clean(t['error_message'])} for t in tasks],'inventory':[dict(r) for r in inventory]})
    db.rollback()
report=json.dumps(result,ensure_ascii=False,indent=2,default=str)
Path('../output/diagnostics/cloud-sync-20261106/baseline.json').write_text(report+'\n')
for a in result:
 print(json.dumps({k:v for k,v in a.items() if k!='inventory'},ensure_ascii=False,default=str))
 print('Inventory:',len(a['inventory']),'type/region/state groups;',sum(r['count'] for r in a['inventory']),'rows')
