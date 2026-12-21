const {chromium} = require('../../../frontend/node_modules/playwright')
const assert = require('node:assert/strict')
const path = require('node:path')
const mode = process.argv[2]
const dist = path.resolve(__dirname,'../../releases/cmdb-zh-20261215/dist')
const fixture = {
  '/api/auth/login': {access_token:'local-fixture'},
  '/api/auth/me': {id:12, username:'demo', role:'admin'},
  '/api/accounts': [], '/api/resources/filters': {},
  '/api/dashboard/types': [], '/api/dashboard/summary': {},
  '/api/cloud-resource-center/resources': {items:[],total:0},
}
async function run(browser) {
  const page = await browser.newPage({viewport:{width:1440,height:900}})
  const errors = []
  page.setDefaultTimeout(12000)
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', m => {if(m.type()==='error')errors.push(m.text())})
  await page.route('**/*',async route=>{
    const url = new URL(route.request().url())
    const p = url.pathname
    if (url.origin!=='http://localhost:4197') return route.abort()
    if (p.startsWith('/api/')) {
      if (!(p in fixture)) errors.push(p)
      return route.fulfill({json:{code:0,data:fixture[p]}})
    }
    if(mode==='live') {
      const response = await route.fetch({url:'http://127.0.0.1'+p+url.search,headers:{host:'129.211.221.190'},maxRedirects:0})
      assert.equal(response.status(),200,p)
      return route.fulfill({response})
    }
    return route.fulfill({path:path.join(dist,p.startsWith('/assets/')?p:'index.html')})
  })
  const shot = name => page.screenshot({path:path.join(__dirname,`${mode}-${name}.png`),animations:'disabled'})
  await page.goto('http://localhost:4197/cmdb/assets')
  await page.locator('.signal-grid').getByText('资产管理').waitFor()
  await shot('login')
  await page.locator('input[autocomplete=username]').fill('demo')
  await page.locator('input[autocomplete=current-password]').fill('local-fixture')
  await page.locator('.login-card button[type=submit]').click()
  await page.waitForURL('**/cmdb/assets')
  await page.locator('.sidebar').getByText('资产管理',{exact:true}).waitFor()
  await page.locator('.sidebar').getByText('资产台账',{exact:true}).waitFor()
  await page.waitForLoadState('networkidle')
  assert.deepEqual(await page.locator('.breadcrumb .el-breadcrumb__inner').allTextContents(),['首页','资产管理','资产台账'])
  assert.doesNotMatch(await page.locator('body').innerText(),/CMDB/)
  await shot('assets')
  await page.locator('.quick-search').click()
  for(const query of ['资产管理','CMDB 资产','CMDB']) {
    await page.getByPlaceholder('输入菜单名称或路径').fill(query)
    const results = page.locator('.menu-search-results button')
    assert.deepEqual(await results.locator('strong').allTextContents(),['资产台账','云账号','资产同步记录'])
    assert.ok((await results.locator('span').allTextContents()).every(item=>item.includes('资产管理')))
  }
  await shot('search')
  await page.locator('.menu-search-results button').first().click()
  await page.locator('.menu-search-results').waitFor({state:'hidden'})
  assert.equal(new URL(page.url()).pathname,'/cmdb/assets')
  assert.deepEqual(errors,[])
  console.log(mode,'passed: login, assets, navigation, breadcrumb, search, console')
}
chromium.launch({args:['--disable-dev-shm-usage']}).then(async browser=>{
  try {await run(browser)} finally {await browser.close()}
}).catch(e=>{console.error(e);process.exitCode=1})
