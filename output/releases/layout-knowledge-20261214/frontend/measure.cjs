const fs = require('node:fs')
const path = require('node:path')
const { execFileSync } = require('node:child_process')
const { chromium } = require('playwright')
const { parse, compileScript, compileStyleAsync } = require('@vue/compiler-sfc')
const esbuild = require('esbuild')
const stage = process.argv[2]
const output = path.resolve('../../../playwright/layout-knowledge-20261214')
const origin = 'http://129.211.221.190'
const sizes = [[1280,800],[1366,768],[1440,900],[1920,1080],[2560,1440]]
const routes = ['/dashboard','/cmdb/assets','/cloud-resource-center/resources','/applications','/finops/billing','/cicd/platforms','/kubernetes/clusters','/monitoring/alerts','/log-center/audit','/automation/jobs','/operations/resources','/knowledge/overview','/system/users']
const report = {stage,productionGuards:[],measurements:[],errors:[],network:[],mode:'Vue component measurement, read-only platform publications; no authenticated session'}
const read = file => fs.readFileSync(file,'utf8')
const source = file => read('src/'+file)
const save = () => fs.writeFileSync(`${output}/${stage}.json`,JSON.stringify(report,null,2))
const sql = `BEGIN READ ONLY; SET LOCAL TIME ZONE 'Asia/Shanghai';
WITH spaces AS (SELECT id,name,team,description,icon FROM knowledge_spaces WHERE visibility='platform' AND NOT archived),
docs AS (SELECT doc.id,space_id,doc.title,doc.document_type,doc.status,doc.updated_at,doc.review_due,spaces.name space_name,left(doc.markdown,260) snippet FROM knowledge_documents doc JOIN spaces ON spaces.id=doc.space_id WHERE doc.status='published'),
visits AS (SELECT docs.* FROM docs JOIN knowledge_visits ON document_id=docs.id JOIN users ON users.id=user_id WHERE users.username='admin' ORDER BY visited_at DESC LIMIT 6),
favorites AS (SELECT docs.* FROM docs JOIN knowledge_favorites ON document_id=docs.id JOIN users ON users.id=user_id WHERE users.username='admin' LIMIT 6)
SELECT json_build_object('stats',json_build_object('spaces',(SELECT count(*) FROM spaces),'published',(SELECT count(*) FROM docs),'updated_this_month',(SELECT count(*) FROM docs WHERE updated_at>=date_trunc('month',now())),'review_due',(SELECT count(*) FROM docs WHERE review_due<=current_date)),
'spaces',(SELECT json_agg(row_to_json(spaces)::jsonb || jsonb_build_object('document_count',(SELECT count(*) FROM docs WHERE space_id=spaces.id))) FROM spaces),
'updated',(SELECT json_agg(docs) FROM docs),'recent',(SELECT json_agg(visits) FROM visits),'favorites',(SELECT json_agg(favorites) FROM favorites),
'templates',(SELECT json_agg(json_build_object('name',name,'id',id,'document_type',document_type) ORDER BY id) FROM knowledge_templates WHERE builtin),
'capabilities',(SELECT json_build_object('write',is_active AND role='admin','space_create',is_active AND role='admin') FROM users WHERE username='admin')); COMMIT;`
function publications() {
  const data=JSON.parse(execFileSync('docker',['exec','cloudcmdb-pg','sh','-c','exec psql -qAtX -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" -c "$1"','read',sql],{encoding:'utf8'}))
  for(const key of ['recent','updated','favorites','spaces']) data[key] ??= []
  for(const item of data.updated) item.snippet=item.snippet.replace(/!?\[([^\]]*)\]\([^)]*\)/g,'$1').replace(/^\s*(```|~~~).*$/gm,'').replace(/^\s*#{1,6}\s+/gm,'').replace(/[*_`>|]/g,' ').replace(/\s+/g,' ')
  report.counts={...data.stats,recent:data.recent.length,favorites:data.favorites.length}
  return data
}
async function components() {
  const styles=[]
  const result=await esbuild.build({write:false,bundle:true,minify:true,platform:'browser',alias:{'@':path.resolve('src')},define:{'process.env.NODE_ENV':'"production"','__VUE_OPTIONS_API__':'true','__VUE_PROD_DEVTOOLS__':'false','__VUE_PROD_HYDRATION_MISMATCH_DETAILS__':'false'},stdin:{resolveDir:process.cwd(),contents:`
    import {createApp,h} from 'vue'
    import {createRouter,createMemoryHistory,RouterView} from 'vue-router'
    import ElementPlus from 'element-plus'
    import * as icons from '@element-plus/icons-vue'
    import Layout from './src/layouts/DefaultLayout.vue'
    import Home from './src/views/knowledge/KnowledgeHome.vue'
    import {menus} from './src/composables/useMenus'
    const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:Layout,children:[{path:'knowledge/overview',component:Home},{path:'knowledge/search',component:RouterView}]}]})
    const app=createApp({render:()=>h(RouterView)})
    for(const [name,icon] of Object.entries(icons)) app.component(name,icon)
    router.push('/knowledge/overview').then(()=>{app.use(router).use(ElementPlus).mount('#measurement'); window.componentRouter=router})
  `},plugins:[{name:'measurement',setup(build){
    build.onLoad({filter:/\.vue$/},async ({path:filename})=>{
      const {descriptor}=parse(read(filename),{filename})
      const id='data-v-'+path.basename(filename,'.vue').toLowerCase()
      for(const style of descriptor.styles){
        const compiled=await compileStyleAsync({source:style.content,filename,id,scoped:style.scoped,preprocessLang:style.lang})
        if(compiled.errors.length) throw compiled.errors[0]
        styles.push(compiled.code)
      }
      const script=compileScript(descriptor,{id,genDefaultAs:'component',inlineTemplate:true})
      return {loader:'ts',contents:script.content+`\ncomponent.__scopeId='${id}';export default component`}
    })
    build.onLoad({filter:/\/api\/knowledge.js$/},()=>({contents:'export const getOverview=async()=>window.publications; export const createSpace=()=>{throw Error("Read only")}' }))
    build.onLoad({filter:/\/stores\/auth.js$/},()=>({contents:'export const useAuthStore=()=>({user:window.profile})'}))
    build.onLoad({filter:/\/composables\/useMenus.ts$/},()=>{
      const config=source('router/index.ts').split('const cloudMenuGroups')[1].split('const router = createRouter')[0]
      return {loader:'ts',contents:`import {DASHBOARD_TITLE} from '@/constants';const Login=Object,Dashboard=Object,DefaultLayout=Object;const cloudMenuGroups${config.replace(/\(\) => import\([^)]+\)/g,'Object')}\n`+source('composables/useMenus.ts').replace('router.getRoutes()', 'routes')}
    })
  }}]})
  return {js:result.outputFiles[0].text,css:styles.join('\n')}
}
async function measure(page,label) {
  const snapshot=await page.evaluate(()=>{
    const select=selector=>document.querySelector('#measurement '+selector)
    const styles={}
    for(const selector of ['.default-layout','.sidebar','.main-container','.topbar','.breadcrumb','#workspace-content','.knowledge-page','.kc-header','.kc-content-grid','.space-grid','.kc-aside','.kc-aside section:nth-child(2) .el-empty','.kc-favorites .kc-empty','.template-link:last-child','.kc-search input','.kc-stats','.kc-section','.kc-doc-row','.kc-doc-meta','.kc-header-actions .el-button--primary']){
      const element=select(selector)
      if(!element)continue
      const computed=getComputedStyle(element)
      styles[selector]={...element.getBoundingClientRect().toJSON(),...Object.fromEntries(['width','minWidth','maxWidth','margin','padding','position','left','display','flexBasis','flexGrow','flexShrink','gridTemplateColumns','overflow','transform','boxSizing','fontSize','color','backgroundColor'].map(key=>[key,computed[key]]))}
    }
    const content=select('#workspace-content'),header=select('.kc-header').getBoundingClientRect(),nav=select('.sidebar').getBoundingClientRect()
    return {width:innerWidth,height:innerHeight,sidebar:nav.width,gap:header.left-nav.right,right:innerWidth-header.right,usable:header.width,overflow:content.scrollWidth-content.clientWidth,styles}
  })
  report.measurements.push({label,...snapshot})
  console.log(label,snapshot.gap,snapshot.usable,snapshot.overflow)
  await capture(page,label)
  save()
}
async function capture(page,label){
  for(let attempt=0;attempt<3;attempt++){
    await page.waitForTimeout(180)
    try{return await page.screenshot({path:`${output}/${stage}-${label}.png`})}catch(error){if(attempt===2)throw error}
  }
}
async function containers(page,toggle){
  const views=['Dashboard','cmdb/Assets','cloud-resource-center/Resources','applications/ApplicationList','finops/Billing','cicd/Platforms','kubernetes/Clusters','monitoring/Alerts','log-center/Audit','automation/Jobs','operations/ServerResources','knowledge/KnowledgeDocument','system/Users','knowledge/KnowledgeSpaces','knowledge/KnowledgeSpace','knowledge/KnowledgeDocuments','knowledge/KnowledgeTemplates']
  report.containers=[]
  await page.setViewportSize({width:2560,height:1440})
  const common=source('components/common/ListWorkbench.vue').match(/<section class="([^"]+)/)[1]
  for(const view of views){
    const filename='src/views/'+view+'.vue'
    const descriptor=parse(read(filename),{filename}).descriptor
    const root=descriptor.template.content.trim().split('>')[0]
    const classes=(root.startsWith('<ListWorkbench')?common+' ':'')+(root.match(/ class="([^"]+)"/)?.[1]||'')
    const id='data-v-regression'+views.indexOf(view)
    for(const style of descriptor.styles){
      const result=await compileStyleAsync({source:style.content,filename,id,scoped:style.scoped,preprocessLang:style.lang})
      if(result.errors.length)throw result.errors[0]
      await page.addStyleTag({content:result.code})
    }
    await page.evaluate(({classes,id,view})=>{
      const host=document.querySelector('#measurement #workspace-content')
      host.querySelector('.knowledge-page').hidden=true
      host.querySelector('[data-v-regression]')?.remove()
      const container=document.createElement('main');container.className=classes;container.setAttribute('data-v-regression','');container.setAttribute(id,'');host.appendChild(container)
      if(view==='knowledge/KnowledgeDocument'){
        const reading=document.createElement('div');reading.className='kc-reading-layout';reading.setAttribute(id,'');container.appendChild(reading)
      }
    },{classes,id,view})
    for(const state of ['open','closed']){
      if((await toggle.getAttribute('aria-expanded')==='true')!==(state==='open')) await toggle.click()
      await page.waitForTimeout(340)
      const info=await page.evaluate(()=>{
        const root=document.querySelector('#measurement #workspace-content > [data-v-regression]'),host=root.parentElement
        const style=getComputedStyle(root),reading=root.querySelector('.kc-reading-layout')
        return {width:root.clientWidth,gap:root.getBoundingClientRect().left-host.getBoundingClientRect().left+parseFloat(style.paddingLeft),overflow:host.scrollWidth-host.clientWidth,columns:reading&&getComputedStyle(reading).gridTemplateColumns}
      })
      report.containers.push({view,state,classes,...info})
    }
  }
}
async function run(){
  const bundle=await components(),data=publications()
  const browser=await chromium.launch({args:['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server','--host-resolver-rules=MAP 129.211.221.190 127.0.0.1','--renderer-process-limit=1']})
  try {
    const page=await browser.newPage({viewport:{width:1440,height:900},locale:'zh-CN',timezoneId:'Asia/Shanghai'})
    page.setDefaultTimeout(12000)
    page.on('pageerror',error=>report.errors.push(error.message))
    page.on('console',message=>{if(message.type()==='error')report.errors.push(message.text().slice(0,180))})
    page.on('response',response=>{if(response.status()>=400)report.network.push([new URL(response.url()).pathname,response.status()])})
    for(const route of stage==='live'?routes:['/knowledge/overview']){
      await page.goto(origin+route,{waitUntil:'domcontentloaded'})
      await page.waitForURL('**/login**')
      await page.locator('#login-username, input[placeholder="用户名"]').first().waitFor()
      report.productionGuards.push(route)
    }
    await capture(page,'guard')
    await page.evaluate(({data,profile})=>{
      document.querySelector('#app').hidden=true
      const root=document.createElement('div');root.className='app-layout';root.id='measurement';document.body.appendChild(root)
      window.publications=data;window.profile=profile
    },{data,profile:JSON.parse(execFileSync('docker',['exec','cloudcmdb-pg','sh','-c','exec psql -qAtX -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"','read',"SELECT json_build_object('username',username,'role',role) FROM users WHERE username='admin' AND is_active"],{encoding:'utf8'}))})
    if(!['before','live'].includes(stage)){
      await page.evaluate(()=>document.querySelectorAll('link[rel="stylesheet"][href*="/assets/index-"]').forEach(link=>link.remove()))
      await page.addStyleTag({content:source('styles/knowledge.css')+source('styles/index.css').replace(/@import "\.\/(.+?)";/g,(_,name)=>source('styles/'+name))})
    }
    await page.addStyleTag({content:bundle.css})
    await page.evaluate(js=>{const launch=new Function(js);launch()},bundle.js)
    await page.locator('#measurement .knowledge-page .space-row').first().waitFor()
    await page.evaluate(()=>document.fonts.ready)
    const toggle=page.locator('#measurement .collapse-btn')
    for(const [width,height] of sizes){
      await page.setViewportSize({width,height})
      for(const state of ['open','closed']){
        if((await toggle.getAttribute('aria-expanded')==='true')!==(state==='open')) await toggle.click()
        await page.waitForTimeout(390)
        await measure(page,`${width}-${state}`)
      }
    }
    await page.setViewportSize({width:1440,height:900});await toggle.click();await page.waitForTimeout(350)
    await page.evaluate(()=>document.documentElement.dataset.theme='light');await measure(page,'1440-light')
    await page.evaluate(()=>delete document.documentElement.dataset.theme)
    await page.setViewportSize({width:390,height:844});await page.waitForTimeout(400);await measure(page,'390-mobile')
    await page.setViewportSize({width:1440,height:900});await page.waitForTimeout(400)
    report.actions=await page.evaluate(()=>({templates:[...document.querySelectorAll('.template-link')].map(el=>el.getAttribute('href')),height:document.querySelector('.kc-empty').offsetHeight,stats:document.querySelector('.kc-stats').offsetHeight}))
    await page.locator('#measurement .kc-header-actions button').first().click()
    await page.locator('.el-dialog:visible').first().waitFor();await capture(page,'dialog');await page.keyboard.press('Escape');await page.waitForTimeout(400)
    report.actions.dialogClosed=await page.locator('.el-dialog:visible').count()===0
    await toggle.click();await page.waitForTimeout(380)
    report.actions.stored=await page.evaluate(()=>localStorage.getItem('opspilot.sidebar.collapsed'))
    await page.locator('#measurement .sidebar .el-sub-menu__title').first().hover({timeout:2500}).then(async()=>{await page.waitForTimeout(700);report.actions.popup=await page.locator('.el-menu--popup:visible').count()}).catch(()=>report.actions.popup=false)
    await page.mouse.move(700,400)
    const input=page.locator('.kc-search input');const term='运维 ERR_CONNECTION_RESET 10.0.0.1 example.org'
    await input.fill(term);await input.press('Enter');await page.waitForTimeout(400)
    report.actions.search=await page.evaluate(term=>window.componentRouter.currentRoute.value.query.q===term,term)
    await page.evaluate(()=>window.componentRouter.push('/knowledge/overview'));await page.waitForTimeout(450)
    console.log(report.actions);save()
    await containers(page,toggle)
    if(stage==='live'){
      const profile=await page.evaluate(()=>window.profile)
      await page.reload({waitUntil:'domcontentloaded'})
      await page.locator('#login-username, input[placeholder="用户名"]').first().waitFor()
      await page.evaluate(({data,profile})=>{
        document.querySelector('#app').hidden=true
        const root=document.createElement('div');root.className='app-layout';root.id='measurement';document.body.appendChild(root)
        window.publications=data;window.profile=profile
      },{data,profile})
      await page.addStyleTag({content:bundle.css})
      await page.evaluate(js=>{const launch=new Function(js);launch()},bundle.js)
      await page.locator('#measurement .knowledge-page .space-row').first().waitFor()
      await page.waitForTimeout(450)
      report.actions.refreshWidth=await page.locator('#measurement .sidebar').evaluate(node=>node.offsetWidth)
      await page.keyboard.press('Control+k');await page.waitForTimeout(420)
      report.actions.menuSearch=await page.locator('.el-dialog:visible').count()
      await page.keyboard.press('Escape');await page.waitForTimeout(450)
      await page.setViewportSize({width:390,height:844});await page.waitForTimeout(370)
      report.actions.scrolled=await page.locator('#measurement #workspace-content').evaluate(node=>{node.scrollTop=node.scrollHeight;return node.scrollTop})
      console.log(report.actions,report.productionGuards.length,report.errors,report.network)
    }
  }finally{save();await browser.close()}
}
run().catch(error=>{save();console.error(error.message.slice(0,750),report.errors);process.exitCode=1})
