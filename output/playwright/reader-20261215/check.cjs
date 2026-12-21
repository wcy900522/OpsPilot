const { chromium } = require('../../../frontend/node_modules/playwright')
const fs = require('node:fs/promises')
const path = require('node:path')
const assert = require('node:assert/strict')
const phase = process.argv[2]
const development = phase==='dev'||phase==='preview'
const dist = path.resolve(process.argv[3] || 'dist')
const base = 'http://localhost:4197'
const title = '生产环境发布与回滚手册'
const markdown = `## 发布前检查

本手册适用于订单服务的常规版本发布。发布负责人在变更窗口开始前确认应用版本、依赖服务和监控基线，并在变更记录中登记本次发布范围。

1. 核对发布版本和变更单，确认当前运行版本可用于回滚。
2. 确认所有实例就绪，最近 30 分钟内没有新增告警。
3. 通知值班同事，记录发布前的请求量、错误率和响应时间。

> 若检查项未通过，请暂停发布并在变更单中记录原因。

## 分批发布

先更新一个实例，观察 10 分钟。确认核心链路正常后，按批次逐步扩大范围。

### 核对工作负载

\`\`\`bash
kubectl get deployment order-service -n production
kubectl rollout status deployment/order-service -n production
\`\`\`

### 观察服务指标

| 指标 | 观察窗口 | 通过条件 |
| --- | --- | --- |
| 请求成功率 | 10 分钟 | ≥ 99.9% |
| P95 响应时间 | 10 分钟 | < 300 ms |

## 回滚流程

恢复到发布前记录的稳定版本。确认所有实例就绪后，使用同一组指标验证服务恢复。

## 变更记录

登记实际发布时间、验证结果及异常处理过程，并补全关联工单。

${'记录变更批次和实例，核对历史版本与当前版本的差异。\n\n'.repeat(26)}`
const titles=['发布窗口与值班安排',title,'应用健康检查规范','监控告警分级与响应','数据库备份及恢复演练','容器资源配额管理','服务依赖清单','日常巡检检查表']
const errors=[], checks=[]
let stress=false, reader=false,empty=false
async function fixture(route) {
  const url = new URL(route.request().url())
  assert.equal(url.origin,base)
  const p = url.pathname
  if (!p.startsWith('/api/')) {
    if (development)return route.continue()
    if (phase==='live') {
      const response=await route.fetch({url:'http://127.0.0.1'+p+url.search,headers:{host:'129.211.221.190'},maxRedirects:0})
      assert.equal(response.status(),200,p)
      return route.fulfill({response})
    }
    const file=p.startsWith('/assets/')||p.startsWith('/vditor/') ? p.slice(1) : 'index.html'
    return route.fulfill({path:path.join(dist,file)})
  }
  const id=Number(p.split('/').at(-1))
  let data
  if(p==='/api/auth/login')data={access_token:'local-fixture'}
  else if(p==='/api/auth/me')data={username:'demo',role:'admin',id:12}
  else if(p.endsWith('/folders'))data=empty?[]:[{id:1,name:'发布管理'},{id:2,parent_id:1,name:'生产环境'},{id:3,name:'日常运维'}]
  else if(p.endsWith('/documents'))data={items:Array.from({length:stress?30:titles.length},(_,i)=>({id:i+1,title:titles[i]||`运维文档 ${i+1}`}))}
  else if(p.endsWith('/visit')||p.endsWith('/favorite'))data={}
  else if(p.endsWith('/versions'))data=[]
  else if(/documents\/\d+$/.test(p))data={id,space_id:5,space_name:'平台运维知识库',title:titles[id-1]||title,document_type:'operations',status:'published',published_version:4,updated_at:'2026-12-10T10:30:00+08:00',owner_id:12,environment:'生产环境',verified_at:'2026-12-11',review_due:'2027-03-11',tags:['发布管理','Kubernetes',...(stress?['t'.repeat(100)]:[])],capabilities:{publish:!reader,write:!reader},attachments:stress?[{id:1,filename:'f'.repeat(200)+'.md',size:2000}]:[],relations:empty?[]:[{active:true,name:'订单服务',relation_id:1,type:'application',kind:'application',target_id:7}],markdown:empty?'暂无补充事项。':markdown+(stress?'\n\n> ['+'x'.repeat(300)+'](https://example.com)\n\n- '+'y'.repeat(300)+'\n\n```\n'+'x'.repeat(300)+'\n```\n\n'+Array.from({length:36},(_,i)=>`## 检查项 ${i}`).join('\n\n'):'')}
  else throw Error(p)
  await route.fulfill({json:{code:0,data}})
}
async function run(page){
  page.setDefaultTimeout(9000)
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text())})
  page.on('pageerror',e=>errors.push(e.message))
  await page.route('**/*',fixture)
  const url=base+'/knowledge/documents/2'
  await page.goto(url)
  if (phase==='live') {
    await page.waitForURL('**/login?redirect=/knowledge/documents/2')
    await page.locator('input[autocomplete=username]').waitFor()
    await page.screenshot({path:path.join(__dirname,'live-guard.png')})
  }
  await page.locator('input[autocomplete=username]').fill('demo')
  await page.locator('input[autocomplete=current-password]').fill('local-fixture')
  await page.locator('.login-card button[type=submit]').click()
  await page.waitForSelector('.kc-reading-tree',{timeout:30000})
  const shot=async name=>page.screenshot({path:path.join(__dirname,`${phase}-${name}.png`),animations:'disabled'})
  async function capture(width,height,state){
    await page.setViewportSize({width,height})
    if(width>=1280 && (await page.locator('.sidebar.collapsed').count()>0)!==(state==='closed'))await page.locator('.collapse-btn').click()
    await page.mouse.move(2,2)
    await page.waitForTimeout(460)
    await page.evaluate(()=>document.fonts.ready)
    const data=await page.evaluate(()=>{
      const read=s=>{const el=document.querySelector(s), r=el.getBoundingClientRect(), css=getComputedStyle(el); return {x:r.x,y:r.y,w:r.width,end:r.right,h:r.height,overflow:el.scrollWidth-el.clientWidth,margin:css.marginLeft,pad:css.paddingLeft,max:css.maxWidth,tracks:css.gridTemplateColumns,justify:css.justifyContent}}
      const nodes=Object.fromEntries(['.sidebar','.main-container','.topbar','.content','.kc-page','.kc-breadcrumb','.kc-document-header','.kc-document-header h1','.kc-reading-layout','.kc-reading-tree','.kc-reading-body','.knowledge-markdown','.kc-reading-aside'].map(s=>[s,read(s)]))
      const left=nodes['.kc-reading-tree'], text=nodes['.knowledge-markdown']
      return {gap:left.x-nodes['.sidebar'].end,indent:nodes['.kc-document-header h1'].x-text.x,body:text.w,overflow:Math.max(document.documentElement.scrollWidth-innerWidth,...Object.values(nodes).map(n=>n.overflow)),nodes}
    })
    checks.push({width,height,state,...data})
    console.log(width,state,'gap',data.gap,'title delta',data.indent,'body',data.body,'overflow',data.overflow)
    await shot(width+'-'+state)
  }
  for(const [w,h] of [[1920,1080],[1440,900],[1366,768],[1280,800],[2560,1200]])for(const state of ['open','closed'])await capture(w,h,state)
  if(phase==='before')return
  await capture(1440,900,'open')
  await page.getByRole('button',{name:'收藏文档'}).click()
  await page.getByRole('button',{name:'取消收藏'}).click()
  const download=page.waitForEvent('download')
  await page.getByRole('button',{name:'导出 Markdown'}).click()
  assert.equal((await download).suggestedFilename(),title+'.md')
  assert.equal(await page.locator('.kc-space-link').getAttribute('href'),'/knowledge/spaces/5')
  await page.getByRole('button',{name:'维护复核信息'}).click()
  await page.getByRole('dialog',{name:'文档治理'}).waitFor()
  await page.keyboard.press('Escape')
  await page.getByRole('button',{name:'版本历史'}).click()
  await page.waitForSelector('.kc-history')
  await page.getByRole('button',{name:'返回阅读'}).click()
  await page.locator('.kc-reading-tree a').filter({hasText:titles[0]}).click()
  await page.waitForURL('**/documents/1')
  await page.locator('.kc-document-header h1').filter({hasText:titles[0]}).waitFor()
  stress=true
  await page.goto(url)
  await page.waitForSelector('.kc-reading-body pre')
  await capture(1280,800,'long')
  await page.locator('.kc-reading-aside a').nth(4).click()
  await page.waitForTimeout(500)
  await page.waitForSelector('#kc-heading-4')
  const anchor=await page.locator('#kc-heading-4').boundingBox()
  const scroll=await page.locator('.content').evaluate(el=>el.scrollTop)
  const list=await page.locator('.kc-reading-tree nav').evaluate(el=>{el.scrollTop=100;return el.scrollTop})
  const code=await page.locator('pre').last().evaluate(el=>{el.scrollLeft=100;return el.scrollLeft})
  console.log({anchor,scroll,list,code})
  assert.ok(anchor.y>=56&&anchor.y<240&&scroll>0&&list>0&&code>0)
  await shot('anchor')
  await page.evaluate(()=>document.querySelector('.content').scrollTop=0)
  await capture(1024,768,'narrow')
  await capture(390,844,'mobile')
  stress=false; reader=true; empty=true
  await page.goto(url)
  await page.waitForSelector('.knowledge-markdown')
  await capture(1366,768,'empty')
  assert.equal(await page.getByRole('button',{name:/编辑草稿|移入回收站|维护复核信息/}).count(),0)
  assert.deepEqual(errors,[])
  for(const row of checks){assert.ok(row.overflow<=1);assert.ok(Math.abs(row.indent)<1);if(row.width>=1280)assert.ok(row.gap>=20&&row.gap<=24)}
}
;(async()=>{
 const server=development ? await (await import('../../../frontend/node_modules/vite/dist/node/index.js')).createServer({server:{host:'localhost',port:4197,strictPort:true,fs:{allow:[process.cwd(),path.resolve(__dirname,'../../../frontend/node_modules/@fontsource/inter')]}},optimizeDeps:{noDiscovery:true,include:['vue','vue-router','pinia','axios','element-plus','@element-plus/icons-vue','echarts','xterm','xterm-addon-fit','vditor','markdown-it','dompurify','highlight.js/lib/common']}}):null
 await server?.listen()
 const browser=await chromium.launch({args:['--no-sandbox','--disable-dev-shm-usage','--renderer-process-limit=1']})
 const page=await browser.newPage({timezoneId:'Asia/Shanghai',locale:'zh-CN'})
 try{await run(page)}catch(e){console.error(page.url(),await page.locator('body').innerText().then(s=>s.slice(-200)));throw e}
 finally{console.log('errors',errors);await fs.writeFile(path.join(__dirname,phase+'.json'),JSON.stringify({checks,errors},null,2));await browser.close();await server?.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
