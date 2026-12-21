from pathlib import Path
import json,logging
from sqlalchemy import select,text
from app.database.session import SessionLocal
from app.models.cloud_account import CloudAccount
from app.services.providers import provider_from_account
logging.disable(logging.CRITICAL)
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 account=db.scalar(select(CloudAccount).where(CloudAccount.cloud_type=='aliyun'))
 provider=provider_from_account(account);db.rollback()
resources=provider.get_native_inventory()
result={'catalog':provider._native_catalog,'resource_count':len(resources)}
Path('../output/diagnostics/cloud-inventory-20261110/native-final-probe.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'resources':len(resources),'types':len(result['catalog']),'labels':[r['label'] for r in result['catalog'][:5]]},ensure_ascii=False))
