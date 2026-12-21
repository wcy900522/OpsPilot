const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {execFileSync} = require('node:child_process')
const {chromium} = require('playwright')
const {parse, compileScript, compileTemplate} = require('@vue/compiler-sfc')
const esbuild = require('esbuild')
const origin = 'http://129.211.221.190'
const release = path.resolve('..')
const repository = path.resolve('../../../../')
const record = JSON.parse(execFileSync(path.join(repository,'backend/venv/release-20261102/bin/python'),['../check_data.py','--browser'],{cwd:path.join(release,'backend'),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:'+path.join(repository,'output/releases/knowledge-center-phase1-20261209/python-deps')}}))
assert.equal(record.user.role,'site_viewer')
assert.ok(record.accounts.length>0)
async function component() {
  const result = await esbuild.build({stdin:{contents:`import {createApp} from 'vue'
  import Accounts from './src/views/cmdb/Accounts.vue'
  import ElementPlus from 'element-plus'
  import {Key} from '@element-plus/icons-vue'
  createApp(Accounts).use(ElementPlus).component('Key',Key).mount('#app')`,resolveDir:process.cwd()},
  bundle:true,write:false,alias:{'@':path.resolve('src')},define:{'process.env.NODE_ENV':'"production"'},
  plugins:[{name:'reader',setup(build){
    build.onResolve({filter:/^@\/(api\/accounts|stores\/auth)$/},args=>({path:args.path,namespace:'reader'}))
    build.onLoad({filter:/.*/,namespace:'reader'},args=>({contents:args.path.endsWith('auth') ? `export const useAuthStore=()=>({user:record.user})` : `window.reads=0; export const listAccounts=()=>{window.reads++;return record.accounts}; export function createAccount(){throw Error('write')}; export {createAccount as updateAccount, createAccount as deleteAccount, createAccount as testConnection, createAccount as syncAccount}` }))
    build.onLoad({filter:/\.vue$/},args=>{
      const {descriptor} = parse(fs.readFileSync(args.path,'utf8'),{filename:args.path})
      const id = path.basename(args.path,'.vue')
      const contents = descriptor.scriptSetup ? compileScript(descriptor,{id,inlineTemplate:true}).content : compileTemplate({source:descriptor.template.content,filename:args.path,id}).code+'\nexport default {render}'
      return {contents,loader:'ts'}
    })
  }}]})
  return result.outputFiles[0].text
}
async function run(){
  const bundle=await component()
  const browser=await chromium.launch({args:['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server','--renderer-process-limit=1']})
  try {
    const page=await browser.newPage({viewport:{width:1440,height:900}})
    page.setDefaultTimeout(12000)
    const errors=[]
    page.on('pageerror',err=>{errors.push(err.message);console.log(err.message)})
    page.on('console',entry=>{if(entry.type()==='error')errors.push(entry.text().slice(0,140))})
    await page.setContent('<div id="app"></div>')
    await page.addStyleTag({path:'node_modules/element-plus/dist/index.css'})
    await page.evaluate(data=>window.record=data,record)
    await page.addScriptTag({content:bundle})
    await page.locator('.account-card').first().waitFor()
    await page.locator('button[title="刷新"]').click()
    await page.waitForFunction(()=>window.reads===2)
    assert.deepEqual(await page.locator('.ac-name').allTextContents(),record.accounts.map(row=>row.name))
    assert.deepEqual(await page.locator('.ac-metric-value').allTextContents(),record.accounts.map(row=>String(row.last_sync_resource_count??'—')))
    assert.equal(await page.locator('input,.ac-actions,.el-dialog').count(),0)
    assert.equal(await page.locator('button').count(),1)
    assert.equal(await page.getByText('AccessKey').count(),0)
    assert.deepEqual(errors,[])
    await page.screenshot({path:path.join(release,'accounts-component.png'),mask:[page.locator('.ac-name')]})
    console.log('Accounts.vue real summaries',record.accounts.length,'refresh OK, no edit actions or credentials')
    let candidate=true
    await page.route('**/*',async route=>{
      const url=new URL(route.request().url())
      assert.equal(url.origin,origin)
      assert.equal(route.request().method(),'GET')
      if(candidate) return route.fulfill({path:path.join(release,'dist',url.pathname.startsWith('/assets/')?url.pathname:'index.html')})
      const result=await route.fetch({url:'http://127.0.0.1'+url.pathname+url.search,headers:{host:url.host}})
      assert.equal(result.status(),200)
      return route.fulfill({response:result})
    })
    async function checkLogin(target){
      await page.goto(origin+target)
      await page.getByPlaceholder('用户名').waitFor()
      assert.equal(new URL(page.url()).pathname,'/login')
      assert.equal(new URL(page.url()).searchParams.get('redirect'),target)
      assert.equal(await page.getByPlaceholder('密码').count(),1)
      assert.deepEqual(errors,[])
      console.log(candidate?'candidate':'production',target,'login redirect OK, no browser errors')
    }
    const targets=['/cmdb/accounts','/cmdb/sync-tasks','/dashboard']
    for(const target of targets) await checkLogin(target)
    if(process.argv.includes('--publish')) execFileSync('bash',[path.join(release,'deploy.sh')],{cwd:repository,stdio:'inherit'})
    candidate=false
    for(const target of targets) await checkLogin(target)
    await page.screenshot({path:path.join(release,'production-login.png')})
  } finally {await browser.close()}
}
run().catch(error=>{console.error(error);process.exitCode=1})
