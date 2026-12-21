"""Refresh active account inventory once, preserving unscanned scopes."""
from pathlib import Path
from datetime import datetime, timezone
import json, logging
from sqlalchemy import select, func
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.services.sync_service import sync_account_by_id
from app.schemas.sync_task import SyncTaskOut
from app.services.account_service import list_accounts
logging.disable(logging.CRITICAL)
HERE=Path(__file__).resolve().parent
results=[]
with SessionLocal() as db:
    ids=list(db.scalars(select(CloudAccount.id).where(CloudAccount.status=='active').order_by(CloudAccount.id)))
for account_id in ids:
    with SessionLocal() as db:
        task=sync_account_by_id(db, account_id)
        out=SyncTaskOut.model_validate(task)
        item=out.model_dump(mode='json')
        item['active_inventory']=db.scalar(select(func.count(CloudResource.id)).where(CloudResource.account_id==account_id, CloudResource.inventory_state=='active'))
        results.append(item)
        (HERE/'resync-results.json').write_text(json.dumps({'checked_at':datetime.now(timezone.utc).isoformat(),'tasks':results},ensure_ascii=False,indent=2)+'\n')
        print(json.dumps({key:item[key] for key in ('id','account_id','status','resource_count','failed_count','active_inventory')}, ensure_ascii=False),flush=True)
with SessionLocal() as db:
    accounts=list_accounts(db)
    (HERE/'accounts-after.json').write_text(json.dumps([{'id':a.id,'cloud_type':a.cloud_type,'resource_count':a.resource_count,'last_sync_status':a.last_sync_status,'last_sync_resource_count':a.last_sync_resource_count} for a in accounts], ensure_ascii=False, indent=2)+'\n')
