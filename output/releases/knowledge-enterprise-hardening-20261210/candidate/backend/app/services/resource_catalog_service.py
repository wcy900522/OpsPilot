"""Persist scan coverage atomically with inventory; expose only authorized accounts."""
from datetime import datetime,timezone
from sqlalchemy import select,func,or_
from app.models.cloud_account import CloudAccount
from app.models.cloud_resource import CloudResource
from app.services.resource_visibility import resource_display_condition
from app.models.resource_type_catalog import CloudResourceTypeCatalog


def record_scan_catalog(db,account,entries):
    existing={r.native_type:r for r in db.scalars(select(CloudResourceTypeCatalog).where(CloudResourceTypeCatalog.account_id==account.id))}
    observed=datetime.now(timezone.utc)
    seen=set()
    for item in entries:
        native=str(item['native_type'])
        if len(native)>256:raise ValueError('vendor resource type exceeds storage bound')
        row=existing.get(native)
        if row is None:
            row=CloudResourceTypeCatalog(account_id=account.id,native_type=native);db.add(row);existing[native]=row
        for name,limit in [('cloud_type',32),('resource_type',32),('label',256),('service',128),('source',64),('status',32)]:
            val=account.cloud_type if name=='cloud_type' else item.get(name) or ''
            setattr(row,name,str(val)[:limit])
        row.resource_count=item.get('resource_count');row.message=item.get('message');row.observed_at=observed
        seen.add(native)
    # A missing/failed directory query cannot erase previously known types.
    for native,row in existing.items():
        if native not in seen:
            row.status='not_scanned';row.resource_count=None;row.message='本次未查询到类型目录，保留上次类型定义';row.observed_at=observed
    db.flush()


def list_scan_catalog(db,resource_ids=None,*,cloud_type=None,keyword=None,status=None,page=None,page_size=50,include_services=True,only_with_resources=False):
    conditions=[]
    if resource_ids is not None:
        accounts=select(CloudResource.account_id).where(CloudResource.id.in_(resource_ids)).distinct()
        conditions.append(CloudResourceTypeCatalog.account_id.in_(accounts))
    if cloud_type:conditions.append(CloudResourceTypeCatalog.cloud_type==cloud_type)
    if keyword:
        like='%'+keyword.strip()+'%'
        conditions.append(or_(CloudResourceTypeCatalog.label.ilike(like),CloudResourceTypeCatalog.native_type.ilike(like),CloudResourceTypeCatalog.service.ilike(like)))
    if status:conditions.append(CloudResourceTypeCatalog.status==status)
    if not include_services:conditions.append(CloudResourceTypeCatalog.source!='official_sdk_service_catalog')
    inventory = select(
        CloudResource.account_id.label("account_id"),
        func.upper(CloudResource.resource_type).label("resource_type"),
        func.count(CloudResource.id).label("inventory_count"),
    ).where(CloudResource.inventory_state == "active", resource_display_condition())
    if resource_ids is not None:
        inventory = inventory.where(CloudResource.id.in_(resource_ids))
    inventory = inventory.group_by(CloudResource.account_id, func.upper(CloudResource.resource_type)).subquery()
    if only_with_resources:
        conditions.append(inventory.c.inventory_count > 0)
    statement=select(CloudResourceTypeCatalog,CloudAccount.name,inventory.c.inventory_count).outerjoin(
        inventory, (inventory.c.account_id == CloudResourceTypeCatalog.account_id)
        & (inventory.c.resource_type == func.upper(CloudResourceTypeCatalog.resource_type))
    ).join(CloudAccount,CloudAccount.id==CloudResourceTypeCatalog.account_id).where(*conditions).order_by(CloudResourceTypeCatalog.cloud_type,CloudResourceTypeCatalog.account_id,CloudResourceTypeCatalog.label)
    total=db.scalar(select(func.count()).select_from(statement.subquery())) if page else None
    if page:statement=statement.offset((page-1)*page_size).limit(page_size)
    rows=db.execute(statement).all()
    result=[]
    for row,account_name,inventory_count in rows:
        data={key:getattr(row,key) for key in ['account_id','cloud_type','native_type','resource_type','label','service','source','status','resource_count','message','observed_at']}
        data['account_name']=account_name
        data['inventory_count']=inventory_count or 0
        if resource_ids is not None:
            # Scan counts describe the whole account, not this user's resource subset.
            data['resource_count']=None
        result.append(data)
    return {'items':result,'total':total,'page':page,'page_size':page_size} if page else result
