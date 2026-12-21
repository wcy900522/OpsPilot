async page => {
  await page.unroute('**/api/**')
  const user = { id: 9001, username: 'ui-review', role: 'admin', permissions: [], must_change_password: false }
  await page.addInitScript(user => {
    sessionStorage.setItem('opspilot_token', 'ui-fixture-only')
    sessionStorage.setItem('opspilot_user', JSON.stringify(user))
    localStorage.setItem('ich-ui-motion', 'reduced')
    window.__uiRequests = []
  }, user)
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url()), p = url.pathname.replace(/\/$/, ''), params = Object.fromEntries(url.searchParams)
    if (!p.startsWith('/api/')) return route.continue()
    const scenario = await page.evaluate(() => new URL(location.href).searchParams.get('scenario') || 'normal')
    const method = route.request().method()
    await page.evaluate(item => window.__uiRequests.push(item), { path: p, params, method, body: route.request().postData() })
    const send = (data, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify({ code: status === 200 ? 0 : status, message: status === 200 ? 'ok' : 'UI 验收模拟失败', data }) })
    if (p === '/api/auth/me') return send(user)
    const time = new Date().toISOString()
    const app = { id: 101, name: '订单服务', code: 'order-service', status: 'active' }
    const apps = [app, { ...app, id: 102, name: '支付服务', code: 'payments' }]
    const envs = [{ id: 201, name: '生产环境', env_type: 'prod', status: 'active' }, { id: 202, name: '测试环境', env_type: 'test', status: 'active' }]
    const platforms = [{ id: 301, name: '生产构建平台', platform_type: 'jenkins', base_url: 'https://ci.example.test', pipeline_count: 43, status: 'active', updated_at: time }, { id: 302, name: '应用交付平台', platform_type: 'argocd', base_url: 'https://deploy.example.test', pipeline_count: 0, status: 'inactive', updated_at: time }]
    const releases = Array.from({ length: 43 }, (_, i) => ({ id: i + 1, version: `v2.4.${i}`, application_id: 101, application_name: app.name, environment_id: 201, environment_name: envs[0].name, pipeline_id: 401, pipeline_name: '订单服务发布', branch: 'main', build_number: `build-${i + 1}`, status: ['pending', 'success', 'failed', 'executing'][i % 4], approval_status: i % 4 ? 'approved' : 'pending', creator_name: '陈明', duration_seconds: i ? 86 : 0, created_at: time, completed_at: time }))
    const pipelines = Array.from({ length: 43 }, (_, i) => ({ id: 401 + i, name: `订单流水线 ${i + 1}`, project_key: 'order-service', pipeline_key: `deploy-${i}`, application_id: 101, application_name: app.name, environment_id: 201, environment_name: envs[0].name, ci_platform_id: 301, platform_name: platforms[0].name, platform_type: 'jenkins', last_build_status: 'success', last_build_number: i + 1, default_branch: 'main', status: 'active' }))
    const paginate = items => ({ items: items.slice((Number(params.page || 1) - 1) * Number(params.page_size || 20), Number(params.page || 1) * Number(params.page_size || 20)), total: items.length })
    const list = (items, approval = false) => {
      if (scenario === 'empty') return paginate([])
      let filtered = items.filter(item => !params.status || (approval ? item.approval_status : item.status) === params.status)
      if (params.keyword === 'slow') filtered = [{ ...filtered[0], name: '旧查询结果', version: '旧查询结果' }]
      else if (params.keyword === 'fast') filtered = [{ ...filtered[0], name: '最新查询结果', version: '最新查询结果' }]
      else if (params.keyword) filtered = filtered.filter(item => JSON.stringify(item).includes(params.keyword))
      return paginate(filtered)
    }
    if (scenario === 'error' || scenario === 'forbidden') return send(null, scenario === 'forbidden' ? 403 : 503)
    if (scenario === 'options-error' && (p === '/api/applications' || p === '/api/ci-platforms')) return send(null, 503)
    if (scenario === 'candidates-error' && p.endsWith('/rollback-candidates')) return send(null, 503)
    if (scenario === 'rollbacks-error' && p.endsWith('/rollbacks')) return send(null, 503)
    if (scenario === 'builds-error' && /\/builds$/.test(p)) return send(null, 503)
    if (scenario === 'remote-error' && /\/projects$/.test(p)) return send(null, 503)
    if (scenario === 'form-error' && /\/environments$/.test(p)) return send(null, 503)
    if (scenario === 'detail-error' && /\/releases\/\d+$/.test(p)) return send(null, 403)
    if (params.keyword === 'slow') await page.waitForTimeout(900)
    if (params.keyword === 'fast') await page.waitForTimeout(40)
    if (scenario === 'form-race' && /\/applications\/101\/environments/.test(p)) await page.waitForTimeout(800)
    if (scenario === 'write-error' && method !== 'GET') return send(null, 503)
    if (scenario === 'write-slow' && method !== 'GET') await page.waitForTimeout(800)
    if (method !== 'GET') return send(p.endsWith('/test-connection') ? { ...platforms[0], status: scenario === 'connection-failed' ? 'inactive' : 'active' } : { id: 999, status: 'pending' })
    if (p === '/api/applications') return send({ items: apps, total: apps.length })
    if (/\/applications\/\d+\/environments$/.test(p)) return send({ items: envs.map(e => ({ ...e, name: p.includes('/102/') ? '支付生产环境' : e.name })), total: 2 })
    if (p === '/api/ci-platforms') return send(scenario === 'empty' ? [] : platforms)
    if (/\/projects$/.test(p)) return send([{ key: 'order', name: '订单项目' }, { key: 'payment', name: '支付项目' }])
    if (/\/remote-pipelines$/.test(p)) {
      if (scenario === 'remote-race') await page.waitForTimeout(params.project_key === 'order' ? 800 : 40)
      return send([{ key: params.project_key, name: params.project_key === 'payment' ? '支付远端流水线' : '订单远端流水线', status: 'active' }])
    }
    if (p === '/api/pipelines') return send(list(pipelines))
    if (/\/builds$/.test(p)) return send(list(releases.map(r => ({ ...r, branch: 'main', triggered_by: '陈明' }))))
    if (/\/logs$/.test(p)) return scenario === 'log-error' ? send(null, 503) : send({ log: '构建成功\n' + '完整构建日志 '.repeat(80) })
    if (p === '/api/releases/approvals') return send(list(releases, true))
    if (p === '/api/releases/rollback-candidates') return send(list(releases.filter(r => r.status === 'success').map((r, i) => ({ ...r, is_current: i === 0, current_version: 'v2.4.42' }))))
    if (p === '/api/releases/rollbacks') return send(list(releases.map(r => ({ ...r, release_id: r.id, from_version: 'v2.4.42', to_version: r.version }))))
    if (p === '/api/releases/statistics') {
      if (scenario === 'stats-race') await page.waitForTimeout(params.days === '7' ? 800 : 40)
      const empty = scenario === 'empty'
      return send({ summary: { today_count: empty ? 0 : scenario === 'stats-race' ? Number(params.days) : 5, total_releases: empty ? 0 : 27, success_count: empty ? 0 : 22, success_rate: empty ? 0 : 81.48, failed_count: empty ? 0 : 3, running_count: empty ? 0 : 2, rollback_count: empty ? 0 : 1, avg_duration_seconds: 0 }, trend: Array.from({ length: Number(params.days || 14) }, (_, i) => ({ date: `2026-10-${String(i + 1).padStart(2, '0')}`, total: empty ? 0 : i % 3 + 1, success: empty ? 0 : i % 3, failed: empty ? 0 : 1 })), status_distribution: empty ? [] : [{ status: 'success', count: 32 }, { status: 'failed', count: 7 }, { status: 'pending', count: 4 }], top_applications: empty ? [] : [{ name: app.name, count: 32 }], top_pipelines: empty ? [] : [{ name: '订单服务发布', count: 32 }], recent_releases: empty ? [] : releases.slice(0, 10) })
    }
    if (p === '/api/releases') return send(list(releases))
    if (/\/releases\/\d+$/.test(p)) {
      const id = Number(p.split('/').at(-1))
      if (scenario === 'detail-race') await page.waitForTimeout(id === 1 ? 800 : 40)
      return send({ ...releases[id - 1], version: `详情版本-${id}`, release_notes: '核对发布上下文与完整说明。'.repeat(12), approval_flow: { steps: [{ index: 1, name: '生产发布审批', role: 'operator', status: 'pending' }] }, history: [{ id: 1, action: 'create', status: 'pending', message: '创建发布单', created_at: time }] })
    }
    if (/\/topology$/.test(p)) {
      const resources = Array.from({ length: 30 }, (_, i) => ({ id: i + 1, name: i === 0 ? 'production-resource-name-with-a-very-long-identifier-001' : `order-server-${i + 1}`, display_type: 'ECS', target_type: 'cloud_resource', environment_id: i % 2 ? 202 : 201, status: 'running' }))
      return send({ stats: { environments: 2, resources: 30, cloud_resources: 30, k8s_resources: 0 }, environments: envs, resources, nodes: [{ id: 'app', label: app.name, node_type: 'application', status: 'active', data: app }, ...envs.map(e => ({ id: `env-${e.id}`, label: e.name, node_type: 'environment', status: 'active', data: e })), ...resources.map(r => ({ id: `resource-${r.id}`, label: r.name, node_type: 'cloud_resource', status: r.status, data: r }))] })
    }
    if (/\/monitoring\/metrics$/.test(p)) return send({ status: 'unconfigured', message: '未配置 Prometheus', metrics: [] })
    if (/\/monitoring$/.test(p)) return send({ health: 'healthy', resource_total: 30, healthy: 30, warning: 0, unhealthy: 0, resources: [], integrations: [] })
    if (/\/applications\/\d+\/pipelines/.test(p)) return send({ items: pipelines.slice(0, 10), total: 10 })
    if (/\/applications\/\d+\/releases/.test(p)) return send({ items: releases.slice(0, 10), total: 10 })
    return send({ items: [], total: 0 })
  })
  await page.goto('http://127.0.0.1:5181/cicd/releases')
  await page.getByRole('heading', {name: '发布管理', exact: true}).waitFor()
  await page.locator('.el-table__body-wrapper tbody tr').first().waitFor()
  return { fixtureReady: true, productionData: false }
}
