"""Vendor API adapters using the already installed official signers."""
from __future__ import annotations
import json
import logging
import time
from urllib.parse import urlencode
import httpx

from app.core.secret_redaction import redact_secret_text


class _SdkCredentialFilter(logging.Filter):
    def filter(self, record):
        record.msg = redact_secret_text(record.getMessage())
        record.args = ()
        if record.exc_info:
            record.exc_info = None
            record.exc_text = None
        return True

for _logger_name in ('aliyunsdkcore.client', 'aliyunsdkcore.http.http_response', 'baidubce.http.bce_http_client'):
    _sdk_logger = logging.getLogger(_logger_name)
    if not any(isinstance(item, _SdkCredentialFilter) for item in _sdk_logger.filters):
        _sdk_logger.addFilter(_SdkCredentialFilter())


def safe_message(provider, message) -> str:
    return redact_secret_text(
        str(message), getattr(provider, 'access_key', '') or '', getattr(provider, 'secret_key', '') or '',
    )[:1800]


def safe_error(provider, exc) -> str:
    message = str(exc)
    body = getattr(exc, 'body', None)
    if body:
        try:
            data = json.loads(body)
            error = (data.get('ResponseMetadata') or {}).get('Error') or data.get('error')
            if isinstance(error, dict):
                message = str(error.get('Code') or error.get('code') or '') + ': ' + str(error.get('Message') or error.get('message') or '')
        except (ValueError, TypeError, AttributeError):
            pass
    return safe_message(provider, message)


def aliyun_rpc(provider, product, version, action, params=None, endpoint=None, *, method=None, timeout=25, auto_retry=True):
    from aliyunsdkcore.client import AcsClient
    from aliyunsdkcore.http import protocol_type
    from aliyunsdkcore.request import CommonRequest
    client = AcsClient(provider.access_key, provider.secret_key, 'cn-hangzhou', timeout=timeout, max_retry_time=1,
                       auto_retry=auto_retry, verify=True)
    request = CommonRequest()
    request.set_accept_format('json')
    request.set_domain(endpoint or f'{product}.aliyuncs.com')
    request.set_version(version)
    request.set_action_name(action)
    request.set_method(method or ('POST' if product=='resourcecenter' else 'GET'))
    request.set_protocol_type(protocol_type.HTTPS)
    for key, val in (params or {}).items():
        if val is not None:
            request.add_query_param(key, val)
    return json.loads(client.do_action_with_exception(request))


def huawei_get(provider, service, path, params=None, *, region=None):
    from huaweicloudsdkcore.auth.credentials import GlobalCredentials
    from huaweicloudsdkcore.sdk_request import SdkRequest
    from huaweicloudsdkcore.signer.signer import Signer
    host = f'{service}.{region}.myhuaweicloud.com' if region else f'{service}.myhuaweicloud.com'
    request = SdkRequest(method='GET', schema='https', host=host, resource_path=path,
                         query_params=list((params or {}).items()), header_params={'Content-Type':'application/json','X-Language':'zh-cn'})
    Signer(GlobalCredentials(provider.access_key, provider.secret_key)).sign(request)
    # Never log signed headers or credentials. Endpoints are fixed vendor hosts.
    for attempt in range(3):
        with httpx.Client(timeout=25, follow_redirects=False) as client:
            response = client.get('https://' + host + request.uri, headers=request.header_params)
        if response.status_code == 429 and attempt < 2:
            time.sleep(.5 * (attempt + 1))
            continue
        if response.is_error:
            try:
                error = response.json()
                message = error.get('error_msg') or error.get('message') or str(error.get('error', ''))
                code = error.get('error_code') or error.get('code') or ''
            except ValueError:
                message, code = '接口返回非 JSON 响应', ''
            raise RuntimeError(f'{service} HTTP {response.status_code} {code}: {message}')
        return response.json()
    raise RuntimeError('request retry exhausted')


def volc_get(provider, service, version, action, params=None, endpoint=None):
    from volcenginesdkcore import ApiClient
    from volcenginesdkcore.universal import UniversalApi, UniversalInfo
    config = provider._configuration('cn-beijing')
    if endpoint:
        config.host = endpoint
    client = UniversalApi(ApiClient(config))
    data = client.do_call(UniversalInfo(method='GET',service=service,version=version,action=action), params or {})
    if isinstance(data, str):
        data = json.loads(data)
    error = (data.get('ResponseMetadata') or {}).get('Error')
    if error:
        raise RuntimeError(f"{error.get('Code')}: {error.get('Message')}")
    return data.get('Result') or data.get('result') or data
