"""A catalogue is metadata, not zero-valued fake resource inventory."""
from __future__ import annotations
from collections import Counter
from functools import lru_cache
import importlib
import pkgutil
from app.models.enums import ResourceType
from app.services.providers.native_types import native_type_code
from app.services.providers.inventory_api import safe_error


@lru_cache(maxsize=8)
def sdk_services(cloud):
    packages={'tencent':'tencentcloud','baidu':'baidubce.services','jdcloud':'jdcloud_sdk.services','ucloud':'ucloud.services'}
    if cloud not in packages:return ()
    try:
        package=importlib.import_module(packages[cloud])
        return tuple(sorted(m.name for m in pkgutil.iter_modules(package.__path__) if not m.name.startswith('_') and m.name not in {'common','auth','abstract_model','models'}))
    except ImportError:return ()


def build_scan_catalog(provider,result):
    cloud=provider.cloud_type.value
    counts=Counter(item.resource_type.value for item in result.resources)
    entries=[]
    for rtype in ResourceType:
        if rtype==ResourceType.CLOUD_NATIVE:continue
        code=rtype.value
        error=result.errors.get(code)
        if code not in result.scanned_types:
            status='not_scanned';count=None;message='本次未执行该类型采集'
        elif error:
            message=safe_error(provider,error)
            status=('not_integrated' if any(t in message for t in ('尚未接入','暂未接入','NotImplementedError')) else 'access_denied' if any(t in message.lower() for t in ('403','accessdenied','unauthorized','forbidden','permission','privilege')) else 'unavailable')
            count=counts[code] or None
        elif code in result.incomplete_types:
            message=result.notices.get(code,'部分范围未扫描')
            status='partial' if counts[code] else 'not_scanned'
            count=counts[code] or None
        else:
            status='observed' if counts[code] else 'empty'
            message='专用采集器已返回资源' if counts[code] else '已查询，返回空列表；不据此推断服务是否开通'
            count=counts[code]
        entries.append({'native_type':code,'resource_type':code,'label':rtype.label,'service':code,
                        'status':status,'resource_count':count,'message':message,'source':'product_api'})
    entries.extend(getattr(provider,'_native_catalog',[]))
    # SDK service names complete the service directory even before activation.
    # These entries explicitly do NOT claim that their inventory was queried.
    for service in sdk_services(cloud):
        native='service::'+service
        entries.append({'native_type':native,'resource_type':native_type_code(cloud,native).value,
                        'label':service,'service':service,'source':'official_sdk_service_catalog',
                        'status':'not_integrated','resource_count':None,'message':'官方 SDK 服务目录；尚未接入该服务专用资源接口，不代表当前 AK 已获授权'})
    return entries
