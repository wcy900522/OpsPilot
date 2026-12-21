"""Verify inventory safety and record final evidence without DB writes."""
from pathlib import Path
from datetime import datetime, timezone
import json, urllib.request
from sqlalchemy import select, text
from app.database.session import SessionLocal
from app.models.cloud_resource import CloudResource
ROOT=Path('/work/my_cmdb/cloudcmdb')
HERE=Path(__file__).resolve().parent
EVIDENCE=ROOT/'output/releases/cloud-sync-20261106'
BACKUP=ROOT.parent/'backups/cloud-sync-20261106'
before=json.loads((BACKUP/'inventory-before.json').read_text())
results=json.loads((HERE/'resync-results.json').read_text())
accounts=json.loads((HERE/'accounts-after.json').read_text())
assert len(results['tasks']) == len(accounts)
fields=list(before['resources'][0])
with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    after=[dict(row) for row in db.execute(select(*(getattr(CloudResource, field) for field in fields))).mappings()]
    db.rollback()
serialized=json.loads(json.dumps(after,default=str))
old={x['id']:x for x in before['resources']}
new={x['id']:x for x in serialized}
assert old.keys() <= new.keys(), 'Resources must never be deleted by sync'
protected=[x for x in old.values() if x['account_id']==11 or (x['account_id']==7 and x['region']=='cn-south-4')]
assert all(new[x['id']]==x for x in protected), 'Unscanned inventory changed'
with urllib.request.urlopen('http://129.211.221.190/api/health/ready',timeout=10) as response:
    assert json.load(response)['data']['status']=='healthy'
summary={'verified_at':datetime.now(timezone.utc).isoformat(),'resources_before':len(old),'resources_after':len(new),
 'no_inventory_rows_deleted':True,'unscanned_inventory_preserved':len(protected),
 'changed_inventory_states':[{'id':key,'account_id':old[key]['account_id'],'region':old[key]['region'],
  'before':old[key]['inventory_state'],'after':new[key]['inventory_state']} for key in old if old[key]['inventory_state']!=new[key]['inventory_state']],
 'accounts':accounts,'ready_after':True}
(EVIDENCE/'inventory-verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
p=EVIDENCE/'release.json'
r=json.loads(p.read_text())
r['verification'].update(resumed_tests_passed=111,accounts_resynced=len(accounts),no_inventory_rows_deleted=True,unscanned_inventory_preserved=len(protected))
r['verified_at']=summary['verified_at']
p.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
(ROOT/'output/releases/latest-ui-release.json').write_text(p.read_text())
print(json.dumps(summary,ensure_ascii=False),flush=True)
