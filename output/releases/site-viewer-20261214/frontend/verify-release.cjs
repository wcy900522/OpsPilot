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
const sql = `BEGIN READ ONLY;
SELECT json_build_object('role',row_to_json(target),'catalog',(SELECT json_agg(row_to_json(entry)) FROM (SELECT id,name,code,resource FROM permissions) entry),
'ids',(SELECT json_agg(permission_id) FROM role_permissions WHERE role_id=target.id)) FROM
(SELECT id,name,code,is_builtin,description,created_at FROM roles WHERE code=(SELECT role FROM users WHERE username='site_viewer' AND is_active)) target;
COMMIT;`
const record = JSON.parse(execFileSync('docker',['exec','cloudcmdb-pg','sh','-c','exec psql -qAtX -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" -c "$1"','read',sql],{encoding:'utf8'}))
assert.equal(record.role.code,'site_viewer')
assert.equal(record.role.is_builtin,true)
assert.equal(record.ids.length,30)
async function component() {
  const result = await esbuild.build({stdin:{contents:`import {createApp} from 'vue'
  import Roles from './src/views/system/Roles.vue'
  import ElementPlus from 'element-plus'
  import {Setting} from '@element-plus/icons-vue'
  createApp(Roles).use(ElementPlus).component('Setting',Setting).mount('#app')`,resolveDir:process.cwd()},
  bundle:true,write:false,alias:{'@':path.resolve('src')},define:{'process.env.NODE_ENV':'"production"'},
  plugins:[{name:'reader',setup(build){
    build.onResolve({filter:/^@\/(api\/system|stores\/auth)$/},args=>({path:args.path,namespace:'reader'}))
    build.onLoad({filter:/.*/,namespace:'reader'},args=>({contents:args.path.endsWith('auth') ? `export const useAuthStore=()=>({user:{role:record.role.code,permissions:record.catalog.filter(item=>record.ids.includes(item.id)).map(item=>item.code)}})` : `export const listRoles=()=>[record.role],listPermissions=()=>record.catalog,getRolePermissions=id=>{if(id!==record.role.id)throw Error('unexpected role');return record.ids}; export function createRole(){throw Error('write')}; export {createRole as updateRole, createRole as deleteRole, createRole as setRolePermissions}` }))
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
    await page.getByRole('button',{name:'查看权限'}).click()
    await page.locator('.el-tree-node__label').first().waitFor()
    const labels=await page.locator('.el-tree-node__label').allTextContents()
    const codes=record.catalog.filter(entry=>labels.some(label=>label.endsWith('（'+entry.code+'）'))).map(entry=>entry.id)
    assert.deepEqual(new Set(codes),new Set(record.ids))
    assert.equal(await page.locator('input[type=checkbox]').count(),0)
    assert.equal(await page.getByRole('button',{name:/新增角色|编辑|分配权限|删除|确定/}).count(),0)
    assert.deepEqual(errors,[])
    await page.screenshot({path:path.join(release,'role-component.png')})
    console.log('Roles.vue real catalog, 30 granted leaves, no edit actions or checkboxes')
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
    async function checkLogin(){
      await page.goto(origin+'/system/roles')
      await page.getByPlaceholder('用户名').waitFor()
      assert.equal(new URL(page.url()).pathname,'/login')
      assert.equal(new URL(page.url()).searchParams.get('redirect'),'/system/roles')
      assert.equal(await page.getByPlaceholder('密码').count(),1)
      assert.deepEqual(errors,[])
      console.log(candidate?'candidate':'production','protected roles redirect to login, no browser errors')
    }
    await checkLogin()
    if(process.argv.includes('--publish')) execFileSync('python3',[path.join(release,'publish.py')],{cwd:repository,stdio:'inherit'})
    candidate=false
    await checkLogin()
    await page.screenshot({path:path.join(release,'production-login.png')})
  } finally {await browser.close()}
}
run().catch(error=>{console.error(error);process.exitCode=1})
