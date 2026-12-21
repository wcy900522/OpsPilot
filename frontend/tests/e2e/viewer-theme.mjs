// Run against a local dist directory only. All API responses are fixtures.
import assert from 'node:assert/strict'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium, expect } from '@playwright/test'
import { preview } from 'vite'

const dist = resolve(process.argv[2] || 'dist')
const out = resolve(process.argv[3] || '../output/playwright/viewer-theme')
await mkdir(out, { recursive: true })
await readFile(resolve(dist, 'index.html'))
const origin = 'http://127.0.0.1:18342'
const account = { id: 1, name: '测试账号', cloud_type: 'aliyun', status: 'active', last_sync_resource_count: 1 }
const inventory = { id: 1, instance_id: 'sample-01', instance_name: '示例主机', resource_type: 'ECS', cloud_type: 'aliyun', status: 'Running' }
const list = row => ({ items: [row], total: 1 })
const fixtures = {
  '/accounts': [account],
  '/resources/filters': { cloud_types: [], resource_types: [], regions: [] },
  '/dashboard/summary': { total_resources: 1, running_resources: 1 },
  '/dashboard/types': [{ resource_type: 'ECS', count: 1 }],
  '/cloud-resource-center/resources': list(inventory),
  '/cloud-resource-center/product-catalog': list({ provider: 'aliyun', product_code: 'ecs', name: '示例计算', resource_count: 1 }),
  '/cloud-resource-center/product-catalog/versions': [{ provider: 'aliyun' }],
  '/sync-tasks': list({ id: 1, account_id: 1, account_name: account.name, status: 'success', success_count: 1, failed_count: 0 }),
  '/applications': list({ id: 1, name: '示例应用', code: 'example', status: 'active' }),
  '/pipelines/': list({ id: 1, name: '示例流水线', pipeline_key: 'sample', status: 'active' }),
  '/finops/business-systems': [],
  '/finops/cost-line-items': list({ product_name: '示例计算', payable_amount: 12, currency: 'CNY', cloud_type: 'aliyun' }),
  '/finops/billing-reconciliation': { items: [] },
  '/finops/allocation-runs': [], '/finops/unit-costs': [], '/finops/cloud-cost-comparison': [], '/finops/tasks': [],
  '/k8s-clusters/': list({ id: 1, name: '示例集群', status: 'active', access_scope: { allowed: false, all_namespaces: false } }),
}
const pages = [
  ['/cmdb/accounts', '/accounts'], ['/cmdb/assets', '/cloud-resource-center/resources'],
  ['/cmdb/sync-tasks', '/sync-tasks'], ['/cloud-resource-center/product-catalog', '/cloud-resource-center/product-catalog'],
  ['/cloud-resource-center/resources', '/cloud-resource-center/resources'], ['/applications', '/applications'],
  ['/cicd/pipelines', '/pipelines/'], ['/finops/billing', '/finops/cost-line-items'], ['/kubernetes/clusters', '/k8s-clusters/'],
]
const viewer = ['resource:read', 'cloud_resource:view', 'app:read', 'pipeline:read', 'release:read', 'finops:cost_read', 'k8s:read', 'dashboard:view']
const report = { mode: 'local fixtures', screens: [], errors: [], requests: [], checks: [] }
const server = await preview({ configFile: false, build: { outDir: dist }, preview: {
  host: '127.0.0.1', port: 18342, strictPort: true,
  headers: { 'Content-Security-Policy': "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'" },
} })
let browser
try {
  browser = await chromium.launch({ args: ['--disable-dev-shm-usage', '--renderer-process-limit=1', '--no-proxy-server'] })
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce', serviceWorkers: 'block' })
  page.setDefaultTimeout(8000)
  page.on('pageerror', e => report.errors.push(e.message))
  page.on('console', m => { if (m.type() === 'error') report.errors.push(m.text()) })
  page.on('response', r => { if (r.status() >= 400) report.errors.push(`${r.status()} ${r.url()}`) })
  let admin = false
  await page.route('**/*', route => {
    const req = route.request()
    const url = new URL(req.url())
    if (url.origin !== origin) return route.abort()
    if (!url.pathname.startsWith('/api/') && req.method() === 'GET') return route.continue()
    const key = url.pathname.slice(4)
    const ok = data => route.fulfill({ json: { code: 0, data } })
    if (key === '/auth/login' && req.method() === 'POST') return ok({ access_token: 'local-fixture-only' })
    if (key === '/auth/logout' && req.method() === 'POST') return ok(null)
    if (key === '/auth/me' && req.method() === 'GET') return ok({ id: 1, username: 'fixture', role: admin ? 'admin' : 'site_viewer', permissions: admin ? [] : viewer })
    report.requests.push(key)
    if (req.method() === 'GET' && Object.hasOwn(fixtures, key)) return ok(fixtures[key])
    if (admin && req.method() === 'GET' && key === '/kubernetes/clusters/1/overview') return ok({ status: 'active', counts: { pods: 2 } })
    report.errors.push(`${req.method()} ${key}`)
    return route.abort()
  })
  async function login() {
    await page.goto(origin + '/login?redirect=/cmdb/accounts')
    await page.locator('#login-username').fill('fixture')
    await page.locator('#login-password').fill('local-fixture-only')
    await page.locator('.submit').click()
    await page.waitForSelector('.account-card')
  }
  const content = page.locator('#workspace-content')
  const button = name => content.getByRole('button', { name, exact: true })
  const setTheme = async theme => {
    const toggle = page.locator('.sidebar-footer .appearance-button')
    await expect(toggle).toHaveAccessibleName(theme === 'light' ? '切换到浅色主题' : '切换到深色主题')
    await toggle.click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    await expect(page.locator('.appearance-dialog, .theme-control, .density-row')).toHaveCount(0)
  }
  await login()
  const toggle = page.locator('.sidebar-footer .appearance-button')
  await expect(page.locator('.login-flow')).toHaveCount(0)
  for (const state of ['展开', '折叠']) {
    const bounds = await toggle.boundingBox()
    assert(bounds && bounds.x < 24 && bounds.y + bounds.height >= 880, `${state}导航主题位置`)
    await setTheme(state === '展开' ? 'light' : 'dark')
    await page.locator('.collapse-btn').click()
  }
  await page.locator('.user-chip').click()
  await expect(page.getByRole('menuitem', { name: '退出登录' })).toBeVisible()
  await expect(page.getByText('外观与密度')).toHaveCount(0)
  await page.keyboard.press('Escape')
  for (const [path, api] of pages) {
    const begin = report.requests.length
    if (path !== '/cmdb/accounts') await page.goto(origin + path)
    const rows = content.locator(api === '/accounts' ? '.account-card' : '.list-data-table:visible .el-table__body tr.el-table__row')
    await expect(rows, path).toHaveCount((fixtures[api].items || fixtures[api]).length)
    await expect(rows.first()).toBeVisible()
    if (path !== '/cmdb/accounts') assert(report.requests.slice(begin).includes(api), path)
    await expect(content.locator('.ac-actions, .batch-actions, .el-table-column--selection')).toHaveCount(0)
    await expect(content.getByRole('button', { name: /新增云账号|新增应用|新增流水线|同步账单|导入 Kubeconfig|立即同步|添加集群|连接测试|重新计算/ })).toHaveCount(0)
    if (path === '/cmdb/assets') await expect(rows.first().getByText('刷新', { exact: true })).toHaveCount(0)
    if (path === '/kubernetes/clusters') await expect(rows.first()).toContainText('仅目录')
    const search = page.getByPlaceholder('搜索产品名称或编码')
    if (path.endsWith('/product-catalog')) await search.fill('ECS')
    const before = report.requests.length
    for (const theme of ['dark', 'light']) {
      await page.setViewportSize({ width: 1440, height: 900 })
      if (await page.locator('html').getAttribute('data-theme') !== theme) await setTheme(theme)
      await expect(rows).toHaveCount((fixtures[api].items || fixtures[api]).length)
      for (const [width, height] of [[1440, 900], [1280, 800], [1366, 768], [1920, 1080], [1024, 768], [390, 844], [320, 640]]) {
        await page.setViewportSize({ width, height })
        await page.evaluate(() => document.fonts.ready)
        await page.waitForTimeout(400)
        const geometry = await content.evaluate(el => ({ root: document.documentElement.scrollWidth - innerWidth, content: el.scrollWidth - el.clientWidth, theme: document.documentElement.dataset.theme }))
        assert.equal(geometry.theme, theme)
        report.screens.push({ path, width, ...geometry })
        if ([1440, 320].includes(width)) await page.screenshot({ path: resolve(out, `${path.split('/').at(-1)}-${theme}-${width}.png`) })
        if (Math.max(geometry.root, geometry.content) > 1) {
          const wide = await content.evaluate(el => [...el.querySelectorAll('*')].filter(e => e.getBoundingClientRect().right > innerWidth + 1 && !e.closest('.el-table')).slice(0, 12).map(e => [e.className, e.offsetWidth, e.parentElement.className]))
          report.errors.push({ path, width, ...geometry, wide })
        }
      }
    }
    await page.setViewportSize({ width: 1440, height: 900 })
    assert.equal(report.requests.length, before, `${path} requested data again`)
    if (path.endsWith('/product-catalog')) await expect(search).toHaveValue('ECS')
    if (path === '/cmdb/assets') {
      await page.setViewportSize({ width: 320, height: 640 })
      await page.reload()
      await expect(rows.first()).toBeVisible()
      await page.waitForTimeout(500)
      assert(await content.evaluate(el => Math.max(el.scrollWidth - el.clientWidth, document.documentElement.scrollWidth - innerWidth) <= 1))
      report.checks.push('assets 320px reload')
      await page.setViewportSize({ width: 1440, height: 900 })
    }
    if (path === '/finops/billing') {
      await page.getByRole('tab', { name: '分摊批次' }).click()
      await expect(button('重新计算')).toHaveCount(0)
    }
    report.checks.push(path)
    console.log(path, report.errors.length)
  }
  await page.locator('.user-chip').click()
  await page.getByText('退出登录', { exact: true }).click()
  await page.waitForURL(origin + '/login')
  admin = true
  await login()
  for (const [path, label] of [['/cmdb/assets', '刷新'], ['/cloud-resource-center/resources', '批量启动'], ['/finops/billing', '同步账单'], ['/kubernetes/clusters', '立即同步']]) {
    await page.goto(origin + path)
    await expect(content.locator('.el-table__body tr.el-table__row').first()).toBeVisible()
    await expect(button(label).first()).toBeVisible()
    if (path === '/cmdb/assets') await expect(content.locator('.el-table__row').first().getByText('刷新', { exact: true })).toBeVisible()
    if (path === '/finops/billing') {
      await page.getByRole('tab', { name: '分摊批次' }).click()
      await expect(button('重新计算')).toBeVisible()
    }
    if (path === '/kubernetes/clusters') await expect(button('导入 Kubeconfig')).toBeVisible()
    report.checks.push('admin ' + path)
  }
  assert.deepEqual(report.errors, [])
  report.passed = true
} finally {
  await browser?.close()
  server.httpServer.close()
  await writeFile(resolve(out, 'checks.json'), JSON.stringify(report, null, 2))
  console.log(report.screens.length, report.errors.slice(0, 6))
}
