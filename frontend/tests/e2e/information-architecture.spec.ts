import { expect, test } from '@playwright/test'

const username = process.env.OPSPILOT_E2E_USERNAME || 'admin'
const password = process.env.OPSPILOT_E2E_PASSWORD

test.beforeEach(async ({ page }) => {
  test.skip(!password, 'Set OPSPILOT_E2E_PASSWORD to run authenticated browser tests')
  await page.goto('/login')
  await page.getByPlaceholder('用户名').fill(username)
  await page.getByPlaceholder('密码').fill(password!)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/dashboard/)
})

test('operations cockpit owns cross-domain signals without loading inventory or cost APIs', async ({ page }) => {
  const requestedApiPaths: string[] = []
  page.on('request', request => {
    const url = new URL(request.url())
    if (url.pathname.startsWith('/api/')) requestedApiPaths.push(url.pathname)
  })

  const summaryResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/dashboard/operations-summary' && response.status() === 200,
  )
  await page.goto('/dashboard')
  await summaryResponse

  await expect(page.getByRole('heading', { name: '平台运营总览' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '运营事件流' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '平台服务健康' })).toBeVisible()
  await expect(page.getByText('当月费用', { exact: true })).toHaveCount(0)
  await expect(page.getByText('云厂商占比', { exact: true })).toHaveCount(0)
  await expect(page.getByText('资源类型分布', { exact: true })).toHaveCount(0)

  expect(requestedApiPaths).not.toContain('/api/dashboard/cost')
  expect(requestedApiPaths).not.toContain('/api/dashboard/products')
  expect(requestedApiPaths).not.toContain('/api/dashboard/cloud')
  expect(requestedApiPaths).not.toContain('/api/dashboard/types')
  expect(requestedApiPaths).not.toContain('/api/dashboard/regions')
})

test('expired API session clears local auth and redirects to login automatically', async ({ page }) => {
  await page.route('**/api/cloud-resource-center/overview', route => route.fulfill({
    status: 401,
    contentType: 'application/json',
    body: JSON.stringify({ code: 401, message: '登录已过期', data: null }),
  }))

  await page.goto('/cloud-resource-center/overview')

  await expect(page).toHaveURL(/\/login\?redirect=\/cloud-resource-center\/overview/)
  await expect(page.getByRole('heading', { name: '登录控制台' })).toBeVisible()
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem('opspilot_token'))).toBeNull()
})

test('cloud resource overview contains inventory governance but no financial amount', async ({ page }) => {
  const overviewResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/cloud-resource-center/overview' && response.status() === 200,
  )
  await page.goto('/cloud-resource-center/overview')
  const response = await overviewResponse
  const body = await response.json()

  await expect(page.getByRole('heading', { name: '云资源概览' })).toBeVisible()
  await expect(page.getByText('统一资产库 · 不包含费用口径')).toBeVisible()
  await expect(page.getByRole('heading', { name: '资源类型分布' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '云厂商覆盖' })).toBeVisible()
  expect(body.data).not.toHaveProperty('monthly_cost')
  expect(body.data).not.toHaveProperty('cost')
})

test('legacy cloud cost route redirects to the FinOps canonical analysis page', async ({ page }) => {
  await page.goto('/cloud-resource-center/costs?cloud_type=aliyun')
  await expect(page).toHaveURL(/\/finops\/cost-analysis\?cloud_type=aliyun$/)
  await expect(page.getByRole('heading', { name: '费用分析' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '各云日 / 月 / 年费用' })).toBeVisible()
})

test('FinOps granularity switches call the canonical analytics API with truthful periods', async ({ page }) => {
  await page.goto('/finops/cost-analysis')
  await expect(page.getByRole('heading', { name: '费用分析' })).toBeVisible()
  await expect(page.getByText('日费用', { exact: true })).toBeVisible()
  await expect(page.getByText('月费用', { exact: true })).toBeVisible()
  await expect(page.getByText('年费用', { exact: true })).toBeVisible()

  const monthResponse = page.waitForResponse(response => {
    const url = new URL(response.url())
    return url.pathname === '/api/finops/cost-analytics/summary'
      && url.searchParams.get('granularity') === 'month'
      && response.status() === 200
  })
  await page.getByText('月费用', { exact: true }).click()
  await monthResponse
  await expect(page.getByRole('heading', { name: '每月费用趋势' })).toBeVisible()

  const yearResponse = page.waitForResponse(response => {
    const url = new URL(response.url())
    return url.pathname === '/api/finops/cost-analytics/summary'
      && url.searchParams.get('granularity') === 'year'
      && response.status() === 200
  })
  await page.getByText('年费用', { exact: true }).click()
  await yearResponse
  await expect(page.getByRole('heading', { name: '年度费用趋势' })).toBeVisible()
  await expect(page.getByRole('columnheader', { name: '所选日' })).toBeVisible()
  await expect(page.getByRole('columnheader', { name: '本月' })).toBeVisible()
  await expect(page.getByRole('columnheader', { name: '本年' })).toBeVisible()
})

test('Kubernetes fleet renders live multi-cluster context and preserves cluster_id on drill-down', async ({ page }) => {
  const fleetResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/kubernetes/overview' && response.status() === 200,
  )
  await page.goto('/kubernetes/overview')
  const response = await fleetResponse
  const body = await response.json()

  await expect(page.getByRole('heading', { name: '容器平台态势' })).toBeVisible()
  await expect(page.getByText('LIVE FLEET')).toBeVisible()
  expect(body.data.items.length).toBeGreaterThan(0)
  await expect(page.locator('.cluster-track button').first()).toBeVisible()
  await expect(page.locator('.spatial-panel')).toBeVisible()
  await expect(page.getByText('图形表达资源域规模，不虚构 Node 与 Pod 的实际绑定；点击资源域进入实时列表。')).toBeVisible()

  const selectedClusterId = String(body.data.items[0].cluster_id)
  await page.locator('.space-tile.tile-nodes').click()
  await expect(page).toHaveURL(new RegExp(`/kubernetes/nodes\\?cluster_id=${selectedClusterId}$`))
})

test('automation schedules use the real schedule registry instead of the scene template page', async ({ page }) => {
  const scheduleResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/automation/schedules' && response.status() === 200,
  )
  await page.goto('/automation/schedules')
  const response = await scheduleResponse
  const body = await response.json()

  await expect(page.getByRole('heading', { name: '调度计划' })).toBeVisible()
  await expect(page.getByText('调度器每 30 秒扫描一次到期计划')).toBeVisible()
  await expect(page.getByRole('heading', { name: '执行时间表' })).toBeVisible()
  await expect(page.getByText('巡检、自动修复、自动发布等模板配置真实落库')).toHaveCount(0)
  expect(Array.isArray(body.data.items)).toBe(true)
})

test('cockpit health is backed by fresh active TTL snapshots', async ({ page }) => {
  const health = await page.evaluate(async () => {
    const token = sessionStorage.getItem('opspilot_token') || localStorage.getItem('opspilot_token')
    const response = await fetch('/api/dashboard/service-health', {
      headers: { Authorization: `Bearer ${token}` },
    })
    if (!response.ok) throw new Error(`health API failed: ${response.status}`)
    return (await response.json()).data
  })

  expect(health.source).toBe('active_ttl_snapshot')
  expect(health.items.map((item: { key: string }) => item.key).sort()).toEqual(
    ['automation', 'cloud_sync', 'delivery', 'kubernetes', 'monitoring'],
  )
  const kubernetes = health.items.find((item: { key: string }) => item.key === 'kubernetes')
  const monitoring = health.items.find((item: { key: string }) => item.key === 'monitoring')
  expect(kubernetes.source).toBe('kubernetes_api/version')
  expect(monitoring.source).toBe('monitoring_runtime_api')
  expect(['fresh', 'stale']).toContain(kubernetes.freshness)
})

test('drift facts and application ownership use canonical persisted models', async ({ page }) => {
  const facts = await page.evaluate(async () => {
    const token = sessionStorage.getItem('opspilot_token') || localStorage.getItem('opspilot_token')
    const headers = { Authorization: `Bearer ${token}` }
    const [overviewResponse, resourcesResponse, bindingsResponse] = await Promise.all([
      fetch('/api/cloud-resource-center/overview', { headers }),
      fetch('/api/cloud-resource-center/resources?page=1&page_size=20&drift_status=matched', { headers }),
      fetch('/api/applications/4/environments/2/resources', { headers }),
    ])
    if (![overviewResponse, resourcesResponse, bindingsResponse].every(response => response.ok)) {
      throw new Error('canonical fact API request failed')
    }
    return {
      overview: (await overviewResponse.json()).data,
      resources: (await resourcesResponse.json()).data,
      bindings: (await bindingsResponse.json()).data,
    }
  })

  expect(facts.overview.drift_fact_count).toBeGreaterThanOrEqual(1)
  expect(facts.resources.items.length).toBeGreaterThanOrEqual(1)
  expect(facts.resources.items.every((item: { drift_status: string }) => item.drift_status === 'matched')).toBeTruthy()
  expect(facts.bindings.length).toBe(60)
  expect(facts.bindings.every((item: { binding_source: string }) => item.binding_source === 'cloud')).toBeTruthy()

  await page.goto('/cloud-resource-center/overview')
  await expect(page.getByText('配置漂移', { exact: true })).toBeVisible()
})
