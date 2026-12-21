// Run from the frontend root. The ephemeral server serves only frontend code.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { chromium, expect } from '@playwright/test'

const release = JSON.parse(readFileSync('/work/my_cmdb/cloudcmdb/output/releases/alert-drilldown-local-20261201/release.json'))
let browser
try {
  const origin = release.public_url
  browser = await chromium.launch()
  const anonymous = await browser.newPage()
  const entry = await anonymous.goto(origin + '/monitoring/alerts')
  assert.equal(createHash('sha256').update(await entry.body()).digest('hex'), release.released_index_sha256)
  await expect(anonymous).toHaveURL(/\/login\?redirect=/)
  await expect(anonymous.locator('input[type=password]')).toBeVisible()
  assert.equal((await anonymous.request.get(origin + '/api/monitoring/alerts')).status(), 401)
  await anonymous.close()
  const page = await browser.newPage()
  const reads = [], writes = [], errors = []
  const user = { id: 1, username: 'fixture', role: 'viewer', permissions: ['alert:view', 'cloud_resource:view'] }
  await page.addInitScript(user => {
    sessionStorage.setItem('opspilot_token', 'local-browser-fixture')
    sessionStorage.setItem('opspilot_user', JSON.stringify(user))
  }, user)
  page.on('pageerror', error => errors.push(error.message))
  const alert = { id: 7, name: '测试告警', resource_id: 24, severity: 'fatal', status: 'active', fingerprint: 'fixture:7' }
  await page.route('**/*', async route => {
    const url = new URL(route.request().url())
    if (url.origin !== origin) return route.abort()
    if (!url.pathname.startsWith('/api/')) return route.continue()
    if (route.request().method() !== 'GET') {
      writes.push(url.pathname)
      return route.abort()
    }
    const endpoint = url.pathname.slice(4)
    let data
    if (endpoint === '/monitoring/alerts') {
      reads.push(Object.fromEntries(url.searchParams))
      data = { items: [alert], total: 21 }
    } else if (endpoint === '/cloud-resource-center/resources/24') {
      data = { id: 24, instance_name: 'fixture-asset-24', instance_id: 'i-24', status: 'running' }
    } else if (endpoint === '/auth/me') data = user
    else if (endpoint === '/accounts' || endpoint === '/dashboard/types') data = []
    else if (endpoint === '/cloud-resource-center/resources') data = { items: [], total: 0 }
    else data = {}
    await route.fulfill({ json: { code: 0, data } })
  })
  const list = '/monitoring/alerts?status=firing%2Cactive&severity=critical%2Cfatal&keyword=sample&page=2'
  await page.goto(origin + list)
  const row = page.getByRole('button', { name: alert.name, exact: true })
  await expect(row).toBeVisible()
  for (const [width, height] of [[1920,1080],[1440,900],[1366,768],[1280,800],[375,812],[390,844],[430,932],[812,375]]) {
    await page.setViewportSize({ width, height })
    await row.click()
    const drawer = page.getByRole('dialog', { name: '告警详情' })
    await expect(drawer.getByText(alert.fingerprint, { exact: true })).toBeVisible()
    await expect(drawer.getByRole('link', { name: '查看 CMDB 资产 #24' })).toHaveAttribute('href', '/cmdb/assets?resource_id=24')
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `page overflow at ${width}`)
    await drawer.getByRole('button', { name: '关闭详情' }).click()
    await expect(drawer).toBeHidden()
  }
  await expect(page.locator('.bulk')).toHaveCount(0)
  await row.click()
  await page.getByRole('link', { name: '查看 CMDB 资产 #24' }).click()
  await expect(page.getByRole('dialog', { name: '资产详情' }).getByText('fixture-asset-24', { exact: true }).first()).toBeVisible()
  await page.goBack()
  await expect(row).toBeVisible()
  assert.deepEqual(reads.at(-1), reads[0])
  assert.equal(reads.length, 2)
  assert.equal(reads[0].page, '2')
  assert.equal(reads[0].severity, 'critical,fatal')
  assert.deepEqual(writes, [])
  assert.deepEqual(errors, [])
  console.log('8 alert viewports, exact CMDB drawer, read-only controls and browser Back passed')
} finally {
  await browser?.close()
}
