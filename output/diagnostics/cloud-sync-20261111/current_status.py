"""Recovery audit: read-only production status, no cloud credentials exported."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,urllib.request
from sqlalchemy import select,text,func
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.models.sync_task import SyncTask
from app.schemas.sync_task import SyncTaskOut
import app.models
root=Path('/work/my_cmdb/cloudcmdb')
report={'checked_at':datetime.now(timezone.utc).isoformat(),'accounts':[]}
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 for account in db.scalars(select(CloudAccount).order_by(CloudAccount.id)):
  task=db.scalar(select(SyncTask).where(SyncTask.account_id==account.id).order_by(SyncTask.id.desc()).limit(1))
  active=db.scalar(select(func.count()).select_from(CloudResource).where(CloudResource.account_id==account.id,CloudResource.inventory_state=='active'))
  item={'account_id':account.id,'cloud_type':account.cloud_type,'inventory_active':active}
  if task:
   out=SyncTaskOut.model_validate(task)
   item.update(task_id=task.id,status=task.status,started_at=task.start_time.isoformat(),ended_at=task.end_time.isoformat() if task.end_time else None,discovered=task.resource_count if task.status in ('success','partial') else None,failed_count=task.failed_count,error=out.error_message,scope_notice_present=bool(out.warning_message))
  report['accounts'].append(item)
 db.rollback()
latest=json.loads((root/'output/releases/latest-ui-release.json').read_text())
report['live_release']=latest['release_id']
report['local_entry_matches_release']=hashlib.sha256((root/'frontend/dist/index.html').read_bytes()).hexdigest()==latest['released_index_sha256']
for path in ['/', '/api/health/ready']:
 with urllib.request.urlopen('http://129.211.221.190'+path,timeout=15) as response:
  body=response.read()
  if path=='/':report['public_entry_matches_release']=hashlib.sha256(body).hexdigest()==latest['released_index_sha256']
  else:report['api_ready']=json.loads(body)['data']['status']=='healthy'
Path(__file__).with_name('current-status.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False),flush=True)
assert report['local_entry_matches_release'] and report['public_entry_matches_release'] and report['api_ready']
