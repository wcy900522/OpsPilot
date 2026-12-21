const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path')
const load=require('module').createRequire(__dirname+'/frontend/package.json')
const {chromium}=load('playwright')
const mode=process.argv[2]||'candidate', live=mode==='live', components=mode==='components'
const out=__dirname+'/evidence/'+mode
fs.mkdirSync(out,{recursive:true})
const result={mode,errors:[],api:[],screens:[],checks:[]}
const screens=[[1440,900],[1280,800],[1366,768],[1920,1080],[1024,768],[390,844],[320,640]]
const check=(ok,text)=>{assert(ok,text);result.checks.push(text)}
async function run(){
 const vite=await import(load.resolve('vite/package.json').replace('package.json','dist/node/index.js'))
 const root=__dirname+'/frontend'
 let server,browser
 try {
 if(components){
  const plugin={name:'ui-test-only',configureServer(server){server.middlewares.use('/ui-test',(_,res)=>{res.setHeader('Content-Type','text/html');res.end('<!doctype html><meta charset="UTF-8"><link rel="icon" href="data:,"><div id="app"></div><script type="module" src="/ui-probe.js"></script>')})},resolveId(id){if(id==='/ui-probe.js')return id},load(id){if(id==='/ui-probe.js')return fs.readFileSync(__dirname+'/probe.js','utf8')}}
  server=await vite.createServer({root,plugins:[plugin],cacheDir:__dirname+'/cache',server:{host:'127.0.0.1',port:18341,strictPort:true,hmr:false},optimizeDeps:{include:['vue','pinia','vue-router','element-plus','@element-plus/icons-vue','echarts','vditor','axios','markdown-it','dompurify','highlight.js/lib/common']}})
  await server.listen()
 }else if(!live)server=await vite.preview({root,build:{outDir:__dirname+'/dist'},preview:{host:'127.0.0.1',port:18341,strictPort:true,headers:{'Content-Security-Policy':"default-src 'self'; connect-src 'self' ws: wss:; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"}}})
 const url=live?'http://129.211.221.190':'http://127.0.0.1:18341'
 browser=await chromium.launch({args:['--disable-dev-shm-usage','--renderer-process-limit=1','--host-resolver-rules=MAP 129.211.221.190 127.0.0.1','--no-proxy-server']})
 const context=await browser.newContext({viewport:{width:1440,height:900},reducedMotion:'reduce'})
 context.on('page',p=>{
  p.setDefaultTimeout(12000)
  p.on('pageerror',e=>result.errors.push(e.message))
  p.on('console',m=>{if(m.type()==='error')result.errors.push(m.text())})
  p.on('response',r=>{if(r.status()>=400)result.errors.push(r.status()+' '+new URL(r.url()).pathname)})
  p.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/'))result.api.push(new URL(r.url()).pathname)})
 })
 const page=await context.newPage()
 const theme=async(p,v)=>p.waitForFunction(v=>document.documentElement.dataset.theme===v,v)
 const snap=async name=>{
  await page.evaluate(()=>document.fonts.ready);await page.waitForTimeout(480)
  const data=await page.evaluate(()=>{
   const root=document.documentElement,s=getComputedStyle(root)
   const vars=['bg-page','menu-bg','bg-container','color-primary','data-accent','border-color','text-primary','text-secondary','support-blue'].map(k=>s.getPropertyValue('--'+k).trim().toLowerCase())
   const fields=['.login-shell','.login-card','.login-insight','.sidebar','.content','.appearance-dialog','.el-table td','.base-chart'].map(k=>{const node=document.querySelector(k);if(!node)return;const r=node.getBoundingClientRect();return [k,r.x,r.y,r.width,r.height,node.scrollWidth-node.clientWidth] }).filter(Boolean)
   const ratios={}
   const ctx=document.createElement('canvas').getContext('2d',{willReadFrequently:true})
   const lum=colors=>{ctx.clearRect(0,0,1,1);for(const c of colors){ctx.fillStyle=c;ctx.fillRect(0,0,1,1)}return Array.from(ctx.getImageData(0,0,1,1).data).slice(0,3).map(v=>v/255).reduce((t,x,i)=>t+[.2126,.7152,.0722][i]*(x<=.04045?x/12.92:((x+.055)/1.055)**2.4),0)}
   for(const sel of ['.login-brand h2','.form-kicker','.subtitle','.hint','.el-form-item__label','.el-input__inner','.submit','.brand-lockup p','.signal-item strong','.el-table th','.el-table td','.el-button--danger','.el-tag','.theme-control label:has(:checked)']){
    const el=document.querySelector(sel);if(!el||!el.offsetWidth)continue
    const bg=[];for(let n=el;n;n=n.parentElement)bg.unshift(getComputedStyle(n).backgroundColor)
    const a=lum([...bg,getComputedStyle(el).color]),b=lum(bg)
    ratios[sel]=(Math.max(a,b)+.05)/(Math.min(a,b)+.05)
   }
   return {theme:root.dataset.theme,width:innerWidth,overflow:root.scrollWidth-innerWidth,vars,fields,ratios}
  })
  result.screens.push({name,...data});await page.screenshot({path:out+'/'+name+'.png'})
  assert(data.overflow<=1 && data.fields.every(f=>f[0]!=='.content'||f[5]<=1),name+' overflow');return data
 }
 if(components){
  await page.goto(url+'/ui-test');await page.waitForSelector('.base-chart canvas',{timeout:35000})
  await page.evaluate(()=>window.prepare())
  const a=await snap('standard');await page.click('.user-chip');await page.getByText('外观与密度',{exact:true}).first().click()
  await page.getByText('紧凑',{exact:true}).click();await page.getByText('Enterprise Slate').click();await theme(page,'light')
  const b=await snap('preferences');await page.keyboard.press('Escape');await page.click('.collapse-btn');const c=await snap('compact')
  const w=(obj,k,i=3)=>obj.fields.find(row=>row[0]===k)[i]
  check(w(c,'.content')>w(a,'.content'),'collapse grows content')
  check(w(c,'.el-table td',4)<w(a,'.el-table td',4),'compact shortens rows')
  await page.locator('.kc-editor textarea').fill('Dark Intelligence');await page.getByText('可视化',{exact:true}).click();await page.waitForSelector('.vditor-wysiwyg pre')
  await page.waitForTimeout(400)
  for(let i=0;i<5;i++){
   await page.evaluate(()=>window.toggle());await page.waitForTimeout(100)
   const state=await page.evaluate(()=>window.state());result.checks.push(state)
   check(state.canvas && state.selected===false && state.count===1 && state.zoom===10 && state.color===(i%2?'#2563eb':'#60a5fa'),'chart state '+i)
  }
  check((await page.locator('.vditor-wysiwyg').innerText()).includes('Dark Intelligence'),'draft retained')
  await page.getByText('Markdown',{exact:true}).click();await page.click('.collapse-btn')
  for(const [width,height] of screens){await page.setViewportSize({width,height});await snap('layout-'+width)}
 }else{
  await page.goto(url+'/login');await page.waitForSelector('.login-card');await theme(page,'dark')
  const switchTo=async v=>{await page.click('.appearance-button');await page.locator('.theme-control input[value='+v+']').check();await theme(page,v);await page.click('.login-brand')}
  for(const v of ['dark','light']){
   if(v==='light')await switchTo(v)
   for(const [width,height] of screens){await page.setViewportSize({width,height});const shot=await snap(v+'-'+width);assert.deepEqual(shot.vars,v==='dark'?['#0b1120','#111827','#151e2e','#818cf8','#2dd4bf','#293449','#f1f5f9','#94a3b8','#60a5fa']:['#f1f5f9','#17243a','#fff','#2563eb','#10b981','#e2e8f0','#17243a','#64748b','#60a5fa'])}
  }
  await page.reload();await page.waitForSelector('.login-card');await theme(page,'light');result.checks.push('reload')
  const tab=await context.newPage();await tab.goto(url+'/login');await tab.waitForSelector('.login-card');await theme(tab,'light')
  await page.bringToFront();await page.focus('.appearance-button');await page.keyboard.press('Enter')
  await page.locator('input[value=light]').waitFor({state:'visible'})
  await page.locator('input[value=light]').press('ArrowLeft');await theme(page,'dark')
  await tab.bringToFront();await theme(tab,'dark');await tab.close();result.checks.push('keyboard + tab sync')
  await page.evaluate(()=>localStorage.setItem('ich-ui-theme','invalid'));await page.reload();await page.waitForSelector('.login-card');await theme(page,'dark');result.checks.push('invalid fallback')
  await page.evaluate(()=>localStorage.removeItem('ich-ui-theme'))
  await page.addInitScript(()=>{for(const method of ['getItem','setItem']){const fn=Storage.prototype[method];Storage.prototype[method]=function(k,...args){if(k==='ich-ui-theme')throw Error('theme preference blocked');return fn.call(this,k,...args)}}})
  await page.reload();await page.waitForSelector('.login-card');await theme(page,'dark');await switchTo('light');result.checks.push('theme preference read/write fallback')
  const routes=fs.readFileSync(path.resolve(__dirname,'../../../docs/product/ui-design/evidence/routes.csv'),'utf8').trim().split('\n').slice(1)
    .map(line=>JSON.parse(`[${line}]`)).filter(([route,kind])=>kind==='view' && route!=='/login' && !route.includes(':')).map(([route])=>route)
  assert.equal(new Set(routes).size,129)
  await page.close()
  let probe
  for(const [i,route] of routes.entries()){
    if(i%12===0){
      await probe?.close()
      probe=await context.newPage()
      console.log('checked',i)
    }
    assert(/^\/[a-z0-9-]+(?:\/[a-z0-9-]+)*$/.test(route),route)
    await probe.goto(url+route,{waitUntil:'domcontentloaded',timeout:30000})
    await probe.waitForSelector('.login-card')
    const actual=new URL(probe.url())
    check(actual.pathname==='/login' && actual.searchParams.get('redirect')===route,route+' redirected')
  }
  await probe.close()
 }
 assert.deepEqual(result.api,[]);assert.deepEqual(result.errors,[])
 const fails=result.screens.flatMap(s=>Object.entries(s.ratios).filter(([k,v])=>v<4.5).map(x=>[s.name,...x]));assert.deepEqual(fails,[])
 console.log(mode,result.screens.length,result.checks)
 }finally{fs.writeFileSync(out+'/checks.json',JSON.stringify(result,null,2));console.log(result.errors.slice(0,4),result.api);await browser?.close();if(server?.close)await server.close();else server?.httpServer.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
