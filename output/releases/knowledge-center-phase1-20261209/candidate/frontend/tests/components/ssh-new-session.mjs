import assert from 'node:assert/strict'
import { chromium, expect } from '@playwright/test'
import { preview } from 'vite'

// Point VERIFY_ORIGIN at a deployed frontend, or run from a built frontend root.
const server = process.env.VERIFY_ORIGIN ? null : await preview({
  configFile: false, preview: { host: '127.0.0.1', port: 0 },
})
let browser
try {
  const origin = process.env.VERIFY_ORIGIN || `http://127.0.0.1:${server.httpServer.address().port}`
  browser = await chromium.launch()
  const page = await browser.newPage({serviceWorkers:'block'})
  const user = {id:1, username:'fixture', role:'admin', permissions:[]}
  const first = {id:5, instance_name:'First host', private_ip:'192.0.2.5'}
  const second = {id:7, instance_name:'Second host', private_ip:'192.0.2.7'}
  const paths = [], connects = []
  const searches = []
  let failNextSearch = true
  let sockets = 0
  await page.addInitScript(user => {
    sessionStorage.setItem('opspilot_user',JSON.stringify(user))
    sessionStorage.setItem('opspilot_token','fixture')
  },user)
  await page.routeWebSocket('**/api/ops/terminal/ws/**', socket => {
    sockets++
    socket.onMessage(message => {
      if (JSON.parse(message).type === 'auth') socket.send(JSON.stringify({type:'connected'}))
    })
  })
  await page.route('**/*',async route => {
    const url = new URL(route.request().url())
    if (url.origin !== origin) return route.abort()
    const path = decodeURIComponent(url.pathname)
    if (!path.startsWith('/api/')) return route.continue()
    paths.push(path)
    let data = {}
    if (path === '/api/auth/me') data = user
    else if (path === '/api/ops/terminal/sessions') data = {items:[]}
    else if (path === '/api/ops/resources') {
      const keyword = url.searchParams.get('keyword') || ''
      searches.push(keyword)
      if (keyword === 'Second' && failNextSearch) {
        failNextSearch = false
        return route.fulfill({status:503,json:{code:503,message:'主机查询暂不可用'}})
      }
      const items = keyword && !second.instance_name.includes(keyword) ? [] : [second]
      data = {items,total:items.length}
    }
    else if (path === '/api/ops/resources/5') data = first
    else if (path === '/api/ops/resources/5/credentials') data = [{id:15, username:'first-user',auth_type:'password'}]
    else if (path === '/api/ops/resources/7/credentials') data = [{id:17, username:'second-user',auth_type:'private_key'}]
    else if (path.startsWith('/api/ops/resources/')) return route.fulfill({status:422,json:{code:422,message:'Invalid resource ID'}})
    else if (path === '/api/ops/terminal/connect') {
      assert.equal(route.request().method(),'POST')
      connects.push([url.searchParams.get('resource_id'),url.searchParams.get('credential_id')])
      data = {session_id:'fixture-'+connects.length}
    }
    return route.fulfill({json:{code:0,data}})
  })
  await page.goto(origin+'/operations/ssh-terminal?resource_id=5')
  const dialog = page.getByRole('dialog',{name:'新建SSH连接'})
  await expect(dialog.getByText('first-user (password)',{exact:true})).toBeVisible()
  await dialog.locator('.el-select__wrapper').first().click()
  await expect(page.getByRole('option',{name:/Second host/})).toBeVisible()
  await dialog.getByRole('combobox').first().press('Escape')
  await expect(dialog.getByText('First host (192.0.2.5)',{exact:true})).toBeVisible()
  await dialog.getByRole('button',{name:'连接',exact:true}).click()
  const firstTab = page.getByRole('tab',{name:/First host/})
  await expect(firstTab).toBeVisible()
  await expect.poll(()=>sockets).toBe(1)
  const initialReads = paths.length
  const initialSearches = searches.length
  await page.getByRole('button',{name:'新建连接',exact:true}).click()
  await expect(dialog).toBeVisible()
  assert.deepEqual(paths.slice(initialReads).filter(p=>p.startsWith('/api/ops/resources/')),[],
    'Opening a blank dialog must not fetch a specific host or its credentials')
  await dialog.locator('.el-select').filter({hasText:'选择服务器'}).locator('.el-select__wrapper').click()
  await expect(page.getByRole('option',{name:'Second host (192.0.2.7)'})).toBeVisible()
  assert.deepEqual(searches.slice(initialSearches), [''], 'Opening a manual picker must read the default host list once')
  await dialog.getByRole('combobox').first().fill('missing')
  await expect(page.getByText('没有匹配的服务器',{exact:true})).toBeVisible()
  await dialog.getByRole('combobox').first().fill('Second')
  await page.getByRole('button',{name:'重试',exact:true}).click()
  await page.getByRole('option',{name:/Second host/}).click()
  await dialog.locator('.el-select').filter({hasText:'选择凭据'}).locator('.el-select__wrapper').click()
  await page.getByRole('option',{name:/second-user/}).click()
  await dialog.getByRole('button',{name:'连接',exact:true}).click()
  await expect(page.getByRole('tab',{name:/Second host/})).toBeVisible()
  await expect(firstTab).toBeVisible()
  await expect.poll(()=>sockets).toBe(2)
  assert.deepEqual(connects,[['5','15'],['7','17']])
  assert.deepEqual(searches.slice(initialSearches), ['', 'missing', 'Second', 'Second'])
  console.log('Default host list, empty search, retry, retained deep-link selection and two host/credential pairs passed.')
} finally {
  await browser?.close()
  if (server) await new Promise(resolve=>server.httpServer.close(resolve))
}
