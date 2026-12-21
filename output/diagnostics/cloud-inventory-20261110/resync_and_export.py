"""Sync every configured account and export real inventory independently of type metadata."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import csv,json,logging,time
from sqlalchemy import select,text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.resource_type_catalog import CloudResourceTypeCatalog
from app.models.sync_task import SyncTask
from app.models.enums import ResourceType,CloudType
from app.schemas.sync_task import SyncTaskOut
from app.services.sync_service import sync_account_by_id
from app.services.resource_catalog_service import list_scan_catalog
logging.disable(logging.CRITICAL)
ROOT=Path('/work/my_cmdb/cloudcmdb');HERE=Path(__file__).resolve().parent
EVIDENCE=ROOT/'output/releases/cloud-inventory-20261110';EXPORT=EVIDENCE/'exports';EXPORT.mkdir(exist_ok=True)
results=[]
with SessionLocal() as db:
 ids=list(db.scalars(select(CloudAccount.id).order_by(CloudAccount.id)))
for account_id in ids:
 with SessionLocal() as db:
  task=sync_account_by_id(db,account_id)
  deadline=time.monotonic()+900
  while task.status in ('queued','running'):
   if time.monotonic()>deadline:raise TimeoutError(f'Existing sync {task.id} is still running')
   db.rollback();time.sleep(1);db.expire_all();task=db.get(SyncTask,task.id)
  item=SyncTaskOut.model_validate(task).model_dump(mode='json')
  item['catalog_rows']=len(list_scan_catalog(db,None,cloud_type=db.get(CloudAccount,account_id).cloud_type))
  results.append(item)
  (HERE/'resync-results.json').write_text(json.dumps({'checked_at':datetime.now(timezone.utc).isoformat(),'tasks':results},ensure_ascii=False,indent=2)+'\n')
  print(json.dumps({k:item[k] for k in ['account_id','id','status','resource_count','success_count','failed_count','catalog_rows']},ensure_ascii=False),flush=True)
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 accounts={a.id:a.name for a in db.scalars(select(CloudAccount))}
 resources=list(db.scalars(select(CloudResource).order_by(CloudResource.account_id,CloudResource.resource_type,CloudResource.id)))
 catalogue=list_scan_catalog(db)
 labels={t.value:t.label for t in ResourceType}
 for row in catalogue:labels.setdefault(row['resource_type'],row['label'])
 before=json.loads((ROOT.parent/'backups/cloud-inventory-20261110/inventory-before.json').read_text())
 old_ids={r['id'] for r in before['resources']};new_ids={r.id for r in resources}
 assert old_ids<=new_ids,'A sync must not delete historical inventory rows'
 active=[r for r in resources if r.inventory_state=='active']
 starts={t['account_id']:datetime.fromisoformat(t['start_time']) for t in results}
 def confirmed(r):return r.sync_time>=starts[r.account_id]
 def save(name,columns,rows):
  with (EXPORT/name).open('w',encoding='utf-8-sig',newline='') as stream:
   writer=csv.writer(stream);writer.writerow(columns);writer.writerows(rows)
 def cloud_label(code):
  try:return CloudType(code).label
  except ValueError:return code
 save('resources.csv',['云账号','云厂商','资源类型','类型代码','实例ID','资源名称','区域','状态','公网IP','内网IP','本次确认状态','最近同步'],
  [[accounts[r.account_id],cloud_label(r.cloud_type),labels.get(r.resource_type.upper(),r.resource_type),r.resource_type,r.instance_id,r.instance_name,r.region,r.status,r.public_ip,r.private_ip,'本次采集确认' if confirmed(r) else '历史保留（本次未确认）',r.sync_time.isoformat()] for r in active])
 statuses={'observed':'已发现资源','empty':'已查询无资源','not_observed':'本次未发现','catalog_only':'仅类型目录','not_enabled':'资源中心未开通','access_denied':'权限不足','unavailable':'接口不可用','partial':'部分范围已采集','not_scanned':'范围未扫描','not_integrated':'尚未接入'}
 save('resource-types.csv',['云账号','云厂商','服务','类型名称','厂商原始类型','统一类型代码','采集状态','本次发现','数据来源','说明','采集时间'],
  [[r['account_name'],cloud_label(r['cloud_type']),r['service'],r['label'],r['native_type'],r['resource_type'],statuses.get(r['status'],r['status']),r['resource_count'],r['source'],r['message'],r['observed_at'].isoformat()] for r in catalogue])
 domains=[r for r in active if r.resource_type in ('DOMAIN','DNS')]
 def nameservers(raw):
  value=raw.get('DnsServers') or raw.get('DnsList') or raw.get('ns_list') or ''
  if isinstance(value,dict):value=next(iter(value.values()),[])
  return ', '.join(map(str,value)) if isinstance(value,list) else str(value)
 save('domains.csv',['云账号','云厂商','域名类别','域名','厂商资源ID','状态','注册时间','到期时间','DNS服务器','最近同步'],
  [[accounts[r.account_id],cloud_label(r.cloud_type),labels.get(r.resource_type,r.resource_type),r.instance_name,r.instance_id,r.status,
   (r.raw_data or {}).get('RegistrationDate') or (r.raw_data or {}).get('CreationDate') or (r.raw_data or {}).get('register_date') or '',
   (r.raw_data or {}).get('ExpirationDate') or (r.raw_data or {}).get('expire_date') or (r.raw_data or {}).get('expired_time') or '',
   nameservers(r.raw_data or {}),r.sync_time.isoformat()] for r in domains])
 summary={'verified_at':datetime.now(timezone.utc).isoformat(),'accounts_synced':len(results),'task_statuses':dict(Counter(r['status'] for r in results)),
  'inventory_rows_before':len(old_ids),'inventory_rows_after':len(new_ids),'new_inventory_rows':len(new_ids-old_ids),'active_resources':len(active),'confirmed_resources':sum(confirmed(r) for r in active),'retained_unconfirmed_resources':sum(not confirmed(r) for r in active),'collected_resources':sum(t['resource_count'] for t in results),
  'no_historical_resources_deleted':True,'catalog_entries':len(catalogue),'native_types':len({r['resource_type'] for r in catalogue if r['source']!='official_sdk_service_catalog'}),
  'catalog_statuses':dict(Counter(r['status'] for r in catalogue)),'registered_domains':sum(r.resource_type=='DOMAIN' for r in domains),'dns_zones':sum(r.resource_type=='DNS' for r in domains),'unique_domain_names':len({(r.instance_name or r.instance_id).rstrip('.').lower() for r in domains}),
  'resources_by_cloud':dict(Counter(r.cloud_type for r in active)),'exports':['exports/resources.csv','exports/resource-types.csv','exports/domains.csv']}
 db.rollback()
(EVIDENCE/'inventory-verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
p=EVIDENCE/'release.json';r=json.loads(p.read_text());r['inventory']=summary;p.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');(ROOT/'output/releases/latest-ui-release.json').write_text(p.read_text())
print(json.dumps(summary,ensure_ascii=False),flush=True)
