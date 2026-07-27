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

test('Pod page renders live resources and establishes Watch through Nginx', async ({ page }) => {
  const watchResponse = page.waitForResponse(
    response => response.url().includes('/api/kubernetes/clusters/4/watch/pods') && response.status() === 200,
  )
  await page.goto('/kubernetes/workloads/pods')
  await expect(page.getByRole('heading', { name: 'Pod' })).toBeVisible()
  await expect(page.locator('.el-table__body tr').first()).toBeVisible()
  await expect(page.getByText('无法读取实时资源')).toHaveCount(0)
  await watchResponse
  await expect(page.locator('.watch-state')).toContainText('实时')
})

test('Node page shows Metrics Server values without fake zero fallback', async ({ page }) => {
  await page.goto('/kubernetes/nodes')
  await expect(page.getByRole('heading', { name: '节点管理' })).toBeVisible()
  await expect(page.getByText('CPU 使用', { exact: true })).toBeVisible()
  await expect(page.getByText('内存使用', { exact: true })).toBeVisible()
  await expect(page.locator('.el-table__body tr').first()).toBeVisible()
  await expect(page.locator('.metrics-degraded')).toHaveCount(0)
  const firstRow = page.locator('.el-table__body tr').first()
  await expect(firstRow).toContainText(/m|cores/)
  await expect(firstRow).toContainText(/MiB|GiB/)
})

test('Pod full CSV export completes through the persisted background queue', async ({ page }) => {
  await page.goto('/kubernetes/workloads/pods')
  await expect(page.getByRole('heading', { name: 'Pod' })).toBeVisible()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出全量 CSV' }).click()
  await expect(page.getByText('全量导出任务已提交，完成后将自动下载')).toBeVisible()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(/^pods-\d{4}-\d{2}-\d{2}\.csv$/)
  expect(await download.failure()).toBeNull()
  await page.getByRole('button', { name: '导出记录' }).click()
  await expect(page.getByRole('dialog', { name: 'Kubernetes 全量导出记录' })).toContainText('已完成')
})

test('Export history exposes safe cancellation and linked retry actions', async ({ page }) => {
  let taskStatus = 'queued'
  let cancelCalled = false
  let retryCalled = false
  const task = () => ({
    task_no: 'kex-ui-control',
    cluster_id: 4,
    resource_key: 'pods',
    namespace: null,
    status: taskStatus,
    scanned_items: 0,
    exported_items: 0,
    file_size: null,
    error_message: null,
    created_at: '2026-07-21T06:00:00Z',
    download_available: false,
  })

  await page.route(/\/api\/kubernetes\/exports(?:\?.*)?$/, async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({
      code: 0, message: 'ok', data: { items: [task()] },
    }) })
  })
  await page.route(/\/api\/kubernetes\/exports\/kex-ui-control$/, async route => {
    if (route.request().method() !== 'DELETE') return route.continue()
    cancelCalled = true
    taskStatus = 'cancelled'
    await route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({
      code: 0, message: '导出任务已取消', data: task(),
    }) })
  })
  await page.route(/\/api\/kubernetes\/exports\/kex-ui-control\/retry$/, async route => {
    retryCalled = true
    await route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({
      code: 0, message: '重试任务已创建', data: { ...task(), task_no: 'kex-ui-retry', status: 'queued', retry_of_task_id: 1 },
    }) })
  })

  await page.goto('/kubernetes/workloads/pods')
  await page.getByRole('button', { name: '导出记录' }).click()
  const dialog = page.getByRole('dialog', { name: 'Kubernetes 全量导出记录' })
  await dialog.getByRole('button', { name: '取消' }).click()
  await page.getByRole('button', { name: '确定' }).click()
  await expect.poll(() => cancelCalled).toBe(true)
  await expect(dialog).toContainText('已取消')
  await dialog.getByRole('button', { name: '重试' }).click()
  await expect.poll(() => retryCalled).toBe(true)
  await expect(page.getByText('重试任务已进入队列')).toBeVisible()
})

test('Discovery audit and ArgoCD expose truthful configured or empty states', async ({ page }) => {
  await page.goto('/kubernetes/discovery')
  await expect(page.getByRole('heading', { name: '资源发现与同步' })).toBeVisible()
  await expect(page.locator('.history-shell .el-table__body tr').first()).toBeVisible()
  await expect(page.locator('.history-shell')).toContainText('partial')

  await page.goto('/kubernetes/argocd')
  await expect(page.getByRole('heading', { name: 'ArgoCD', exact: true })).toBeVisible()
  const emptyState = page.locator('.empty-server')
  const configuredState = page.locator('.server-strip')
  await expect(emptyState.or(configuredState)).toBeVisible()

  if (await emptyState.isVisible()) {
    await expect(emptyState).toContainText('尚未配置 ArgoCD Server')
    await expect(emptyState).toContainText('不会展示假应用')
  } else {
    await expect(configuredState).toContainText('SERVER')
    await expect(configuredState).toContainText('active')
    await expect(configuredState).toContainText(/v\d+\.\d+\.\d+/)
    await expect(page.getByRole('tab', { name: 'Applications' })).toHaveAttribute('aria-selected', 'true')
    await expect(page.getByText('ArgoCD实时数据不可用')).toHaveCount(0)
  }
})
