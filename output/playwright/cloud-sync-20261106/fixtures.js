async page => {
  const user = {id: 9001, username: 'sync-review', role: 'admin', permissions: [], must_change_password: false};
  await page.addInitScript(user => {
    sessionStorage.setItem('opspilot_token', 'sync-fixture-only');
    sessionStorage.setItem('opspilot_user', JSON.stringify(user));
    localStorage.setItem('ich-ui-motion', 'reduced');
    window.__syncRequests = [];
  }, user);
  const time = new Date().toISOString();
  const account = (id, name, cloud, status, observed, retained) => ({
    id, name, cloud_type: cloud, status: 'active', resource_count: retained,
    access_key_masked: '****review', last_sync_status: status, last_sync_resource_count: observed,
    last_sync_time: status ? time : null, created_at: time, updated_at: time,
  });
  const accounts = [
    account(1, '阿里云核对', 'aliyun', 'success', 5, 6),
    account(2, '腾讯云真实零值', 'tencent', 'success', 0, 0),
    account(6, '火山云部分读取', 'volcengine', 'partial', 3, 3),
    account(7, '华为云范围核对', 'huawei', 'success', 34, 45),
    account(10, '京东云服务范围', 'jdcloud', 'success', 22, 22),
    account(11, 'UCloud读取失败', 'ucloud', 'failed', null, 22),
    account(12, '同步执行中', 'aliyun', 'running', null, 2),
    account(13, '尚未同步账号', 'aliyun', null, null, 0),
  ];
  const task = (id, accountId, status, count, error = null, notice = null) => ({
    id, account_id: accountId, account_name: accounts.find(a => a.id === accountId).name,
    cloud_type: accounts.find(a => a.id === accountId).cloud_type, trigger_type: 'manual', status,
    resource_count: count, success_count: ['success', 'partial'].includes(status) ? count : 0,
    failed_count: error ? 1 : 0, start_time: time, end_time: ['running', 'queued'].includes(status) ? null : time,
    error_message: error, warning_message: notice,
  });
  const tasks = [
    task(108, 7, 'success', 34, null, '扫描区域: 中国-香港 [ap-southeast-1]\n未开通区域: cn-south-4，未扫描且未认定其资源为零\nDISK: 接口暂未接入，保留历史库存'),
    task(107, 6, 'partial', 3, 'RDS: AccountPrivilegeInsufficient，不能据此认定资源为零', '扫描区域: cn-beijing\nRDS: 已获取 0 项（读取失败或范围不完整）'),
    task(106, 11, 'failed', 0, 'UCloud 171: 官方接口签名校验失败，区域读取前失败'),
    task(105, 2, 'success', 0, null, '扫描区域: ap-guangzhou\nECS: 0 项'),
    task(104, 12, 'running', 0),
    task(103, 13, 'queued', 0),
    task(102, 11, 'failed', 0, '旧任务原始错误'),
    task(101, 10, 'success', 22, null, 'OSS: 未开通，保留该类型历史库存'),
  ];
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace(/\/$/, '');
    const params = Object.fromEntries(url.searchParams);
    const scenario = new URL(page.url()).searchParams.get('scenario') || 'normal';
    await page.evaluate(item => window.__syncRequests.push(item), {path, params, method: route.request().method()});
    const send = (data, status = 200) => route.fulfill({status, contentType: 'application/json',
      body: JSON.stringify({code: status === 200 ? 0 : status, message: status === 200 ? 'ok' : '模拟读取失败', data})});
    if (path === '/api/auth/me') return send(user);
    if (scenario === 'error' || scenario === 'forbidden') return send(null, scenario === 'error' ? 503 : 403);
    if (path === '/api/accounts') return send(scenario === 'empty' ? [] : accounts);
    if (path === '/api/sync-tasks') {
      const rows = scenario === 'empty' ? [] : tasks.filter(t => !params.account_id || t.account_id === Number(params.account_id));
      return send({items: rows, total: rows.length, page: Number(params.page || 1), page_size: Number(params.page_size || 20)});
    }
    return send([]);
  });
  return {ready: true};
}
