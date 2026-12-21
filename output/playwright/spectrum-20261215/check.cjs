const {chromium} = require('../../../frontend/node_modules/playwright')
const assert = require('node:assert/strict')
const path = require('node:path')
const mode = process.argv[2]
const fs = require('node:fs')
const dist = path.resolve(__dirname,`../../releases/${mode==='before'?'theme':'refinement'}-20261215/dist`)
const iso = hours => new Date(Date.now()+3600000*hours).toISOString()
const observed_at = iso(0)
const items = ['running','stopped','error','running','expired','running','running','running'].map((status,i)=>({
  id:i+1,instance_id:`inst-2026120${i}`,instance_name:['订单服务','开发环境','报表服务','用户中心','预发布环境','结算中心','日志中心','订单服务'][i]+'-0'+(i+1),
  cloud_type:'aliyun',resource_type:'ECS',private_ip:`10.0.3.${i+10}`,status,region:'华东 1',account_name:'平台运维',sync_time:observed_at,
}))
const series=['成功','失败'].map((label,i)=>({label,tone:i?'danger':'success',key:i?'failed':'success',points:Array.from({length:24},(_,n)=>({bucket:iso(n-23),value:i?+(n===12):[3,4,2,8,6,9,12,6][n%8]}))}))
const fixture = {
  '/api/auth/login': {access_token:'local-fixture'},
  '/api/auth/me': {id:12, username:'demo', role:'admin'},
  '/api/accounts': [], '/api/resources/filters': {statuses:['running','stopped','error']},
  '/api/dashboard/types': [{resource_type:'ECS',count:8}], '/api/dashboard/summary': {total_resources:8,running_resources:5,stopped_resources:1},
  '/api/cloud-resource-center/resources': {items,total:8},
  '/api/cloud-resource-center/resources/1':items[0],
  '/api/dashboard/operations-summary':{observed_at,window_hours:24,alerts:{active:4,critical:1},cloud_sync:{failed:0},cloud_operations:{failed:1,backlog:3},automation:{failed:0},delivery:{failed:0,rollback:0},kubernetes:{status:'unconfigured'},monitoring:{status:'unconfigured'}},
  '/api/dashboard/task-activity':{observed_at,series,window_start:iso(-24),window_end:observed_at,expires_at:iso(1),success:150,failed:1,partial:0,success_rate:99.34,completeness:'complete'},
  '/api/dashboard/activity-feed':{items:[],observed_at}, '/api/dashboard/service-health':{items:[]},
  '/api/dashboard/governance-summary':{observed_at,available:true,budget_warning_count:1,cost_anomaly_count:0,optimization_count:4},
  '/api/dashboard/signal-trends':{observed_at,series},
  '/api/k8s-clusters/':{items:[]},
  '/api/monitoring/overview':{resource_count:68,application_count:35,k8s_cluster_count:12,target_count:93,datasource_count:2,active_datasource_count:1,firing_alert_count:8,critical_alert_count:2}, '/api/monitoring/datasources':{items:[{name:'生产环境',datasource_type:'Prometheus',status:'active'},{name:'预发布环境',datasource_type:'Prometheus',status:'error'}]}, '/api/monitoring/alerts':{items:[]},
}
function sample(selectors) {
  const canvas=document.createElement('canvas').getContext('2d',{willReadFrequently:true})
  function rgb(color) {canvas.clearRect(0,0,1,1);canvas.fillStyle=color;canvas.fillRect(0,0,1,1);return [...canvas.getImageData(0,0,1,1).data]}
  function mix(f,b){return b.map((v,i)=>Math.round(v+(f[i]-v)*f[3]/255))}
  function light(c){return c.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],.05)}
  function hex(c){return '#'+c.map(v=>v.toString(16).padStart(2,'0')).join('')}
  const results={}
  for(const [name,selector] of Object.entries(selectors)) {
    const [q,pseudo]=selector.split('::')
    const el=document.querySelector(q)
    if(!el) throw Error(selector)
    const stack=[]
    for(let n=el;n;n=n.parentElement)stack.unshift(rgb(getComputedStyle(n).backgroundColor))
    const bg=stack.reduce((b,f)=>mix(f,b),[255,255,255])
    const fg=mix(rgb(getComputedStyle(el,pseudo?'::'+pseudo:null).color),bg)
    const ratio=light(fg)/light(bg)
    results[name]=[hex(fg),hex(bg),+Math.max(ratio,1/ratio).toFixed(2)]
  }
  return results
}
async function run(browser) {
  const page = await browser.newPage({viewport:{width:1440,height:900}})
  const errors = []
  await page.addInitScript(()=>{
    window.motionLog=[]
    document.addEventListener('animationstart',event=>window.motionLog.push(event.animationName))
  })
  page.setDefaultTimeout(12000)
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', m => {if(m.type()==='error')errors.push(m.text())})
  await page.route('**/*',async route=>{
    const url = new URL(route.request().url())
    const p = url.pathname
    if (url.origin!=='http://localhost:4197') return route.abort()
    if (p.startsWith('/api/')) {
      let data=fixture[p]
      if(p==='/api/cloud-resource-center/resources' && url.searchParams.get('keyword')==='no-match') data={items:[],total:0}
      if(p.startsWith('/api/knowledge/')) {
        data=p.endsWith('/documents/2')?{id:2,space_id:1,space_name:'运维知识库',title:'生产环境发布与回滚手册',updated_at:observed_at,document_type:'operations',status:'published',owner_id:12,environment:'生产环境',markdown:'## 发布前检查\n\n核对版本和变更记录，确认服务状态。\n\n> 发布窗口内持续观察服务指标。\n\n## 回滚流程\n\n恢复到上一个稳定版本。',tags:['发布管理'],attachments:[],relations:[],capabilities:{write:true,publish:true}}:p.endsWith('/documents')?{items:[{id:2,title:'生产环境发布与回滚手册'}]}:[]
      }
      if(p.startsWith('/api/finops/'))data=p.includes('executive')?{observed_at,total:124580.36,allocated:108100,unallocated:16480.36,allocation_coverage:86.77,month_end_forecast:237610,budget_total:250000,budget_variance:-125419.64,forecast_basis_days:15,month_over_month:8.33,estimated_saving:7980,unbound_resource_count:18}:{trend:[],nodes:[],links:[]}
      if(p.startsWith('/api/finops/')) {
        data.trend=[62,75,72,89,86,108,96,106,98,124,117,125].map((n,i)=>({bucket:`2026-${String(i+1).padStart(2,'0')}`,amount:n*1000}))
        data.by_cloud=['aliyun','tencent','aws'].map((cloud_type,i)=>({cloud_type,amount:[62000,51000,11580][i]}))
      }
      if(p.includes('business-systems'))data=[]
      if(p.startsWith('/api/applications'))data={items:[],total:0}
      if(data===undefined) {console.warn(p);errors.push(p)}
      return route.fulfill({json:{code:0,data}})
    }
    if(mode==='live') {
      const response = await route.fetch({url:'http://127.0.0.1'+p+url.search,headers:{host:'129.211.221.190'},maxRedirects:0})
      assert.equal(response.status(),200,p)
      return route.fulfill({response})
    }
    return route.fulfill({path:path.join(dist,p.startsWith('/assets/')?p:'index.html')})
  })
  const report = {}
  const shot = async name => {
    const width=await page.evaluate(()=>Math.max(...[document.documentElement,document.querySelector('.content')].filter(Boolean).map(n=>n.scrollWidth-n.clientWidth)))
    report[name+'Overflow']=width
    await page.screenshot({path:path.join(__dirname,`${mode}-${name}.png`),animations:'disabled'})
  }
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
  report.assets=await page.evaluate(sample,{button:'.list-filter-bar .el-button--primary',placeholder:'.list-filter-search input::placeholder',active:'.sidebar .el-menu-item.is-active',description:'.ph-desc',normal:'.asset-name',success:'.status-badge.is-success',danger:'.status-badge.is-danger',warning:'.status-badge.is-warning',stripe:'.el-table__row--striped td',fixed:'.el-table__row--striped td.el-table-fixed-column--right'})
  await page.evaluate(()=>{
    const strip=document.createElement('div')
    strip.id='button-probes'
    strip.style.cssText='position:fixed;top:80px;left:200px;padding:16px;background:var(--bg-container);z-index:10000'
    for(const type of ['primary','danger','warning','success','info']) {
      for(const state of ['solid','plain','link','disabled']) {
        const btn=document.createElement('button')
        btn.className=`el-button el-button--${type} is-${state}`
        btn.disabled=state==='disabled'
        btn.textContent=type
        btn.id=`probe-${type}-${state}`
        strip.appendChild(btn)
      }
    }
    document.body.appendChild(strip)
  })
  const selectors = await page.locator('#button-probes button').evaluateAll(buttons=>Object.fromEntries(buttons.map(el=>[el.id,'#'+el.id])))
  report.buttons=await page.evaluate(sample,selectors)
  await page.locator('#probe-danger-solid').hover()
  await page.waitForTimeout(250)
  report.dangerHover=await page.evaluate(sample,{danger:'#probe-danger-solid'})
  await page.locator('#button-probes').evaluate(el=>el.remove())
  await page.locator('.el-table__row--striped td').first().hover()
  await page.waitForTimeout(350)
  report.hover=await page.evaluate(sample,{stripe:'.el-table__row--striped td',fixed:'.el-table__row--striped td.el-table-fixed-column--right'})
  console.log(report)
  await page.locator('.list-filter-search input').focus()
  await page.waitForTimeout(250)
  assert.notEqual(await page.locator('.list-filter-search .el-input__wrapper').evaluate(e=>getComputedStyle(e).boxShadow),'none')
  await page.locator('.list-filter-bar .el-select__wrapper').nth(2).click()
  await page.locator('.el-select-dropdown__item:visible').first().waitFor()
  await page.waitForTimeout(300)
  report.dropdown=await page.evaluate(sample,{option:'.el-select-dropdown__item'})
  await page.keyboard.press('Escape')
  await page.locator('.asset-name').first().click()
  await page.locator('.el-drawer .detail-title').waitFor()
  await page.waitForTimeout(420)
  await shot('drawer')
  report.drawer=await page.evaluate(sample,{title:'.el-drawer__header',label:'.el-descriptions__label',value:'.el-descriptions__content'})
  await page.keyboard.press('Escape')
  await page.locator('.el-drawer').waitFor({state:'hidden'})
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
  await page.locator('.collapse-btn').click()
  await page.waitForTimeout(400)
  await shot('assets-collapsed')
  await page.locator('.collapse-btn').click()
  for (const width of [1280,1920,390]) {
    await page.setViewportSize({width,height:width===390?844:width===1280?800:1080})
    await page.waitForTimeout(450)
    await shot('assets-'+width)
  }
  await page.setViewportSize({width:1440,height:900})
  await page.locator('.list-filter-search input').fill('no-match')
  await page.locator('.list-filter-actions .el-button--primary').first().click()
  await page.locator('.el-empty').getByText('暂无资产数据').waitFor()
  await shot('assets-empty')
  await page.goto('http://localhost:4197/cloud-resource-center/resources')
  await page.waitForLoadState('networkidle')
  await page.locator('.list-filter-search input').fill('no-match')
  await page.locator('.list-filter-actions .el-button--primary').first().click()
  await page.locator('.list-empty').getByText('没有匹配的结果').waitFor()
  await page.waitForTimeout(400)
  await shot('filtered')
  await page.locator('.list-empty .el-button').click()
  await page.locator('.el-table__row').first().waitFor()
  assert.equal(await page.locator('.list-filter-search input').inputValue(),'')
  for(const [id,url,button] of [['account','cmdb/accounts','新增云账号'],['cluster','kubernetes/clusters','添加集群'],['application','applications','新增应用']]) {
    await page.goto('http://localhost:4197/'+url)
    await page.waitForLoadState('networkidle')
    await shot(id+'-empty')
    await page.getByRole('button',{name:button}).first().click()
    const dialog=page.locator('.el-dialog:visible').first()
    await dialog.waitFor()
    await page.waitForTimeout(400)
    if(id==='account') {
      await dialog.locator('input').first().focus()
      await dialog.getByRole('button',{name:'保存'}).click()
      await dialog.locator('.el-form-item__error').first().waitFor()
      await page.waitForTimeout(300)
      report.validation=await page.evaluate(sample,{error:'.el-form-item__error'})
    }
    await shot(id+'-form')
    if(mode!=='before') {
      assert.equal(await dialog.locator('.form-section-title').count(),id==='account'?2:3)
      if(id==='account') report.empty=await page.evaluate(sample,{title:'.list-empty strong',description:'.list-empty p'})
    }
    for(const [width,height] of [[1366,768],[390,844]]) {
      await page.setViewportSize({width,height})
      await page.waitForTimeout(320)
      const body=dialog.locator('.el-dialog__body')
      if(mode!=='before') {
        const box=await dialog.boundingBox()
        assert.ok(box.y>=0 && box.y+box.height<=height+1,JSON.stringify(box))
        assert.ok(await body.evaluate(n=>n.scrollWidth<=n.clientWidth+1))
        if(id==='cluster') assert.ok(await body.evaluate(n=>n.scrollHeight>n.clientHeight))
      }
      await body.evaluate(n=>n.scrollTop=n.scrollHeight)
      await shot(id+'-'+width)
      await body.evaluate(n=>n.scrollTop=0)
    }
    await page.keyboard.press('Escape')
    await dialog.waitFor({state:'hidden'})
    await page.setViewportSize({width:1440,height:900})
  }
  for(const [name,target,selector] of [['dashboard','dashboard','.metric-card'],['monitoring','monitoring/overview','.metric-tile'],['finops','finops/overview','.finops-cockpit'],['reader','knowledge/documents/2','.knowledge-markdown']]) {
    await page.goto('http://localhost:4197/'+target)
    await page.locator(selector).first().waitFor()
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(450)
    await shot(name)
    if(name==='monitoring') {
      const canvas=page.locator('.base-chart canvas').first()
      const box=await canvas.boundingBox()
      const pixels=await canvas.evaluate(el=>{
        const colors=['blue','violet','green','cyan','amber'].map(c=>getComputedStyle(document.documentElement).getPropertyValue('--chart-'+c).trim()).filter(Boolean)
        const data=el.getContext('2d').getImageData(0,0,el.width,el.height).data
        return colors.map(c=>{let n=0; const [r,g,b]=c.slice(1).match(/../g).map(h=>parseInt(h,16));for(let i=0;i<data.length;i+=4)if(data[i+3]>160&&Math.abs(data[i]-r)+Math.abs(data[i+1]-g)+Math.abs(data[i+2]-b)<7)n++;return n})
      })
      console.log('chart color pixels',pixels)
      if(mode!=='before') {
        assert.ok(pixels.every(n=>n>15))
        assert.ok((await page.evaluate(()=>window.motionLog)).includes('console-reveal'))
        await page.mouse.move(box.x+box.width*.52,box.y+box.height*.53)
        await page.waitForTimeout(300)
        await shot('motion-hover')
        await page.emulateMedia({reducedMotion:'reduce'})
        await page.waitForSelector('html[data-motion-active="false"]')
        assert.equal(await page.locator('.metric-tile').first().evaluate(e=>getComputedStyle(e).animationName),'none')
        await page.emulateMedia({reducedMotion:'no-preference'})
        await page.mouse.move(0,0)
      }
    }
    if(name==='finops') {
      assert.ok(await page.locator('.finops-metric .copy-value').count()>=4)
      report.finops=await page.evaluate(sample,{amount:'.finops-metric strong',hint:'.finops-metric p',copy:'.copy-value'})
      assert.ok(await page.locator('.finops-metric').evaluateAll(cards=>cards.every(card=>{
        const label=card.querySelector('.metric-head span').getBoundingClientRect()
        const copy=card.querySelector('.copy-value')?.getBoundingClientRect()
        return !copy || label.right<=copy.left
      })))
    }
    if(name==='dashboard') {
      report.dashboard=await page.evaluate(sample,{title:'.digital-header h1',meta:'.metric-context',heading:'.dashboard-panel h2'})
      report.chart=await page.locator('.trend-panel canvas').first().evaluate(el=>{const data=el.getContext('2d').getImageData(0,0,el.width,el.height).data;let count=0;for(let i=3;i<data.length;i+=4)if(data[i]>100)count++;return count})
      assert.ok(report.chart>100)
      const canvas=page.locator('.trend-panel canvas').first()
      await canvas.hover()
      await page.waitForTimeout(300)
      await shot('trend-hover')
      await page.mouse.move(0,0)
    }
    if(name==='reader') {
      report.reader=await page.evaluate(sample,{body:'.knowledge-markdown p',heading:'.knowledge-markdown h2'})
      await page.evaluate(()=>document.documentElement.dataset.theme='light')
      report.light=await page.evaluate(sample,{body:'.knowledge-markdown p',heading:'.knowledge-markdown h2'})
      await page.evaluate(()=>delete document.documentElement.dataset.theme)
    }
    await page.setViewportSize({width:390,height:844})
    await page.waitForTimeout(400)
    await shot(name+'-390')
    await page.setViewportSize({width:1440,height:900})
  }
  if(mode==='live') {
    await page.screencast.start({path:path.join(__dirname,'preview.webm'),size:{width:1440,height:900}})
    try {
      await page.goto('http://localhost:4197/monitoring/overview')
      const chart=page.locator('.base-chart canvas').first()
      await chart.waitFor()
      await page.waitForTimeout(1150)
      const box=await chart.boundingBox()
      for(const x of [.18,.34,.52,.70,.87]) {
        await page.mouse.move(box.x+box.width*x, box.y+box.height*.5,{steps:6})
        await page.waitForTimeout(340)
      }
      await page.locator('.collapse-btn').click()
      await page.waitForTimeout(900)
      await page.locator('.collapse-btn').click()
      await page.waitForTimeout(800)
      await page.goto('http://localhost:4197/applications')
      const create=page.getByRole('button',{name:'新增应用'}).first()
      await create.hover()
      await page.waitForTimeout(650)
      await create.click()
      const dialog=page.locator('.el-dialog:visible').first()
      await page.waitForTimeout(650)
      await dialog.locator('input').first().fill('订单服务')
      await page.waitForTimeout(600)
      await dialog.locator('input').nth(1).focus()
      await page.waitForTimeout(600)
      await dialog.locator('.el-dialog__body').evaluate(n=>n.scrollTo({top:n.scrollHeight,behavior:'smooth'}))
      await page.waitForTimeout(1300)
    } finally { await page.screencast.stop() }
  }
  console.log(report)
  fs.writeFileSync(path.join(__dirname,`${mode}.json`),JSON.stringify({report,errors},null,2))
  assert.deepEqual(errors,[])
  if(mode!=='before') {
    assert.equal(report.assets.stripe[1],report.assets.fixed[1])
    assert.equal(report.hover.stripe[1],report.hover.fixed[1])
    assert.notEqual(report.hover.stripe[1],report.assets.stripe[1])
    for(const [key,value] of Object.entries(report)) {
      if(key.endsWith('Overflow'))assert.ok(value<=1,key)
      if(typeof value==='object')for(const [name,colors] of Object.entries(value)) {
        if(!name.endsWith('disabled'))assert.ok(colors[2]>=4.5,`${name} ${colors}`)
      }
    }
  }
  console.log(mode,'passed: login, assets, navigation, breadcrumb, search, console')
}
chromium.launch({args:['--disable-dev-shm-usage','--renderer-process-limit=1']}).then(async browser=>{
  try {await run(browser)} finally {await browser.close()}
}).catch(e=>{console.error(e);process.exitCode=1})
