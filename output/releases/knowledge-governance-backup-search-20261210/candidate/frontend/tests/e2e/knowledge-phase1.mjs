// Real browser against isolated PostgreSQL/FastAPI/Vite. No mocked API responses.
import { chromium, expect as baseExpect } from '@playwright/test'
const expect=baseExpect.configure({timeout:45000})
import fs from 'node:fs/promises'
import path from 'node:path'
const data=JSON.parse(await fs.readFile('/tmp/knowledge-phase1-acceptance.json','utf8'))
const out=path.resolve('../output/playwright/knowledge-phase1')
await fs.mkdir(out,{recursive:true})
const browser=await chromium.launch({headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--renderer-process-limit=1']})
const context=await browser.newContext({viewport:{width:1440,height:1000}})
const page=await context.newPage()
page.setDefaultTimeout(45000)
page.setDefaultNavigationTimeout(120000)
const originalGoto=page.goto.bind(page)
page.goto=(target,options={})=>originalGoto(target,{waitUntil:'domcontentloaded',...options})
const failures=[],network=[],checks=[],consoleErrors=[]
page.on('requestfailed',request=>console.log('requestfailed',new URL(request.url()).pathname,request.failure()?.errorText))
page.on('domcontentloaded',()=>console.log('dom-ready',new URL(page.url()).pathname))
page.on('pageerror',e=>consoleErrors.push(e.message))
page.on('response',r=>{const u=new URL(r.url());if(u.pathname.startsWith('/api/'))network.push({method:r.request().method(),path:u.pathname,status:r.status()})})
page.on('console',m=>{if(m.type()==='error'&&!m.text().includes('Failed to load resource'))consoleErrors.push(m.text())})
const url='http://127.0.0.1:5179'
let did,sid,attachmentId
async function shot(name){await page.screenshot({path:path.join(out,`${name}.png`),fullPage:false,timeout:20000,animations:'disabled'})}
async function setLoginValue(selector,value){const input=page.locator(selector);await input.waitFor({state:'visible'});await input.evaluate((element,next)=>{const setter=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;setter.call(element,next);element.dispatchEvent(new Event('input',{bubbles:true}));element.dispatchEvent(new Event('change',{bubbles:true}))},value);await expect(input).toHaveValue(value)}
async function auth(name,interactive=false){if(interactive){await page.goto(url+'/login');await page.evaluate(()=>{sessionStorage.clear();localStorage.clear()});await page.goto(url+'/login?redirect=/knowledge/overview');await setLoginValue('input[autocomplete="username"]',data.users[name].username);await setLoginValue('input[autocomplete="current-password"]',data.users[name].password);await page.getByRole('button',{name:'登录',exact:true}).click()}else{const accessToken=await page.evaluate(async credentials=>{const response=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(credentials)});const result=await response.json();if(!response.ok)throw new Error(result.message||'role login failed');return result.data.access_token},{username:data.users[name].username,password:data.users[name].password});await page.evaluate(token=>{sessionStorage.clear();localStorage.clear();sessionStorage.setItem('opspilot_token',token)},accessToken);await page.goto(url+'/knowledge/overview')}await page.waitForURL('**/knowledge/overview',{timeout:45000});await expect(page.getByRole('heading',{name:'文档与知识库',exact:true})).toBeVisible()}
async function api(method,p,body){return page.evaluate(async({method,p,body})=>{const r=await fetch('/api/knowledge'+p,{method,headers:{Authorization:`Bearer ${sessionStorage.getItem('opspilot_token')}`,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});const result=await r.json();return{status:r.status,...result}}, {method,p,body})}
async function check(name,fn){try{await fn();checks.push({name,status:'passed'})}catch(e){checks.push({name,status:'failed',message:e.message});failures.push(name);await shot('failure-'+checks.length);throw e}}
try{
 await auth('owner',true)
 await check('create-space-members-and-folders',async()=>{
  await page.getByRole('button',{name:'新建知识空间',exact:true}).click();await page.getByPlaceholder('如：平台工程、支付系统').fill('平台运维手册');await page.getByPlaceholder('如：SRE、业务系统名称').fill('平台工程');await page.getByRole('button',{name:'创建',exact:true}).click();await page.waitForURL(/\/knowledge\/spaces\/\d+/);sid=Number(page.url().split('/').at(-1));
  await page.getByRole('button',{name:'成员管理'}).click();await expect(page.getByRole('dialog',{name:'空间成员与权限'})).toBeVisible();await shot('space-members');await page.getByRole('dialog').locator('.el-dialog__headerbtn').click();
  for(const role of ['reader','editor','publisher']){const r=await api('PUT',`/spaces/${sid}/members`,{user_id:data.users[role].id,role});expect(r.status).toBe(200)}
  await page.getByRole('button',{name:'新增',exact:true}).click();await page.getByRole('dialog').locator('input').first().fill('生产环境');await page.getByRole('button',{name:'保存目录'}).click();await expect(page.getByRole('tree').getByText('生产环境')).toBeVisible();
  const tree=await api('GET',`/spaces/${sid}/folders`);const root=tree.data[0];const child=await api('POST',`/spaces/${sid}/folders`,{name:'数据库',parent_id:root.id,position:1});expect(child.status).toBe(200);await page.reload();await expect(page.getByRole('tree').getByText('数据库')).toBeVisible();await shot('space-detail')
 })
 await check('template-create-editor-autosave-and-mode-roundtrip',async()=>{
  await page.goto(url+'/knowledge/templates');await page.getByRole('button',{name:'使用模板新建'}).first().click();const dialog=page.getByRole('dialog');await dialog.getByLabel('文档标题').fill('数据库连接故障处理');await dialog.locator('.el-select').first().click();await page.getByRole('option',{name:'平台运维手册'}).click();await page.getByRole('button',{name:'创建并编辑'}).click();await page.waitForURL(/\/documents\/\d+\/edit/);did=Number(page.url().split('/').at(-2));await expect(page.getByRole('textbox',{name:'Markdown 正文'})).toContainText('');
  const markdown='# 数据库连接排查\n\n中文故障正文：连接超时。ERR_CONNECTION_RESET 10.0.0.1 example.test\n\n## 排查步骤\n\n- [x] 检查监听端口\n- [ ] 验证恢复\n\n| 参数 | 期望 |\n| --- | --- |\n| 状态 | 正常 |\n\n```bash\nsystemctl status nginx\n```\n\n> 验证完成后记录结果。\n';
  await page.getByRole('textbox',{name:'Markdown 正文'}).fill(markdown);await expect(page.getByRole('status').filter({hasText:'全部修改已保存'})).toBeVisible({timeout:15000});await page.reload();await expect(page.getByRole('textbox',{name:'Markdown 正文'})).toHaveValue(markdown);
  await page.getByText('可视化',{exact:true}).click();await expect(page.locator('.vditor-wysiwyg')).toBeVisible({timeout:30000});await expect(page.locator('.vditor-wysiwyg table')).toBeVisible();await page.getByText('Markdown',{exact:true}).click();const roundtrip=await page.getByRole('textbox',{name:'Markdown 正文'}).inputValue();expect(roundtrip).toContain('systemctl status nginx');expect(roundtrip).toContain('| 参数');expect(roundtrip).toContain('ERR_CONNECTION_RESET');await shot('document-editor');
  const dir=path.join(out,'fixtures');await fs.mkdir(dir,{recursive:true});await fs.writeFile(path.join(dir,'runbook.txt'),'Synthetic acceptance attachment.');
  const uploaded=page.waitForResponse(response=>response.request().method()==='POST'&&new URL(response.url()).pathname.endsWith(`/documents/${did}/attachments`));await page.locator('input[type=file][accept*=".png"]').setInputFiles(path.join(dir,'runbook.txt'));const uploadResponse=await uploaded;expect(uploadResponse.status()).toBe(200);attachmentId=(await uploadResponse.json()).data.id;await expect.poll(async()=>{const response=await api('GET',`/documents/${did}?draft=true`);return response.data.draft.markdown}).toContain(attachmentId);
 })
 await check('publish-read-history-search-and-attachments',async()=>{
  await page.getByRole('button',{name:'发布文档',exact:true}).click();await page.getByPlaceholder('填写变更说明').fill('首次发布：故障处理手册');await page.getByRole('button',{name:'确认发布'}).click();await page.waitForURL(new RegExp(`/documents/${did}$`));await expect(page.locator('.knowledge-markdown table')).toBeVisible();await expect(page.getByRole('button',{name:'复制代码'})).toBeVisible();await shot('document-reading');
  await page.getByRole('button',{name:'收藏文档',exact:true}).click();await expect(page.getByRole('button',{name:'取消收藏',exact:true})).toBeVisible();
  await page.goto(url+'/knowledge/search?q=连接超时');await expect(page.locator('.kc-doc-row')).toHaveCount(1);await expect(page.locator('mark').filter({hasText:'连接超时'})).toBeVisible();await shot('search-results');
  await page.goto(url+`/knowledge/documents/${did}/edit`);await page.getByRole('textbox',{name:'Markdown 正文'}).fill('## 第二版\n\n只在新草稿中出现 DRAFT_ONLY_SENTINEL\n');await expect(page.getByRole('status').filter({hasText:'全部修改已保存'})).toBeVisible({timeout:15000});const published=await api('GET',`/documents/${did}`);expect(published.data.markdown).not.toContain('DRAFT_ONLY_SENTINEL');expect((await api('GET','/search?q=DRAFT_ONLY_SENTINEL')).data.total).toBe(0);
  await page.getByRole('button',{name:'发布文档',exact:true}).click();await page.getByRole('button',{name:'确认发布'}).click();await page.waitForURL(new RegExp(`/documents/${did}$`));await page.getByRole('button',{name:'版本历史'}).click();await expect(page.getByRole('heading',{name:'发布历史'})).toBeVisible();await shot('version-history');await page.getByRole('button',{name:'对比版本'}).click();await expect(page.locator('.kc-diff')).toContainText('第二版');await shot('version-diff');
  await page.locator('.kc-history-list button').filter({hasText:'v1'}).click();await page.getByRole('button',{name:'恢复 v1 为草稿'}).click();await page.getByRole('button',{name:'恢复为草稿',exact:true}).click();await page.waitForURL('**/edit');await expect(page.getByRole('textbox',{name:'Markdown 正文'})).toContainText('');expect(await page.getByRole('textbox',{name:'Markdown 正文'}).inputValue()).toContain('ERR_CONNECTION_RESET');await page.getByRole('button',{name:'发布文档',exact:true}).click();await page.getByRole('button',{name:'确认发布'}).click();await page.waitForURL(new RegExp(`/documents/${did}$`));
 })
 await check('application-cmdb-bidirectional-relations-and-governance',async()=>{
  for(const [kind,id] of [['application',data.application_id],['resource',data.resource_id]])expect((await api('POST',`/documents/${did}/relations`,{kind,target_id:id})).status).toBe(200)
  await page.reload();const relationProbe=await api('GET',`/documents?application_id=${data.application_id}`);console.log('relation-probe',JSON.stringify(relationProbe));await page.getByRole('link',{name:/知识验收应用/}).click();await expect(page.getByRole('tab',{name:'文档与知识'})).toBeVisible();await page.getByRole('tab',{name:'文档与知识'}).click();await expect(page.locator('.el-drawer .kc-doc-row')).toHaveCount(1,{timeout:15000});await shot('application-knowledge');await page.locator('.el-drawer .kc-doc-row').click();await page.waitForURL(new RegExp(`/documents/${did}$`));
  await page.getByRole('link',{name:/知识验收服务器/}).click();await expect(page.locator('.el-drawer .kc-doc-row')).toHaveCount(1);await shot('cmdb-knowledge');await page.locator('.el-drawer .kc-doc-row').click();await page.waitForURL(new RegExp(`/documents/${did}$`));
  const doc=(await api('GET',`/documents/${did}`)).data;expect((await api('PUT',`/documents/${did}/governance`,{revision:doc.revision,owner_id:data.users.owner.id,verified_at:'2025-01-01',review_due:'2025-02-01'})).status).toBe(200);await page.goto(url+'/knowledge/governance');await expect(page.locator('.kc-doc-row')).toHaveCount(1);await shot('governance');
  await page.goto(url+'/knowledge/favorites');await expect(page.locator('.kc-doc-row')).toHaveCount(1);await shot('favorites');await page.goto(url+'/knowledge/overview');await expect(page.getByText('数据库连接故障处理',{exact:true}).first()).toBeVisible();await shot('knowledge-home');await page.goto(url+'/knowledge/spaces');await shot('spaces-list');
 })
 await check('reader-editor-outsider-and-revocation',async()=>{
  await auth('reader');await page.goto(url+`/knowledge/documents/${did}`);await expect(page.locator('.knowledge-markdown')).toContainText('数据库连接排查');await expect(page.getByRole('button',{name:'编辑草稿'})).toHaveCount(0);expect((await api('GET',`/documents/${did}?draft=true`)).status).toBe(403);await shot('reader-permissions');
  await auth('editor');await page.goto(url+`/knowledge/documents/${did}/edit`);await expect(page.getByRole('textbox',{name:'Markdown 正文'})).toBeVisible();await expect(page.getByRole('button',{name:'发布文档',exact:true})).toHaveCount(0);expect((await api('POST',`/documents/${did}/publish`,{revision:1})).status).toBe(404);expect((await api('PUT',`/spaces/${sid}/members`,{user_id:data.users.stranger.id,role:'admin'})).status).toBe(404);await shot('editor-permissions');
  await auth('stranger');expect((await api('GET','/search?q=数据库')).data.total).toBe(0);expect((await api('GET',`/documents/${did}`)).status).toBe(404);expect((await api('GET',`/attachments/${attachmentId}`)).status).toBe(404);await page.goto(url+`/knowledge/documents/${did}`);await expect(page.getByText('文档不可用或无访问权限',{exact:true})).toBeVisible();await shot('unauthorized-direct-url');
  await auth('owner');expect((await api('DELETE',`/spaces/${sid}/members/${data.users.reader.id}`)).status).toBe(200);await auth('reader');expect((await api('GET',`/documents/${did}`)).status).toBe(404)
 })
 await check('trash-restore-and-responsive-layout',async()=>{
  await auth('owner');await page.goto(url+`/knowledge/documents/${did}`);await page.getByRole('button',{name:'移入回收站'}).click();await page.getByRole('button',{name:'确定',exact:true}).click();await page.waitForURL('**/knowledge/trash');await expect(page.getByRole('button',{name:'恢复为草稿'})).toBeVisible();await shot('trash');await page.getByRole('button',{name:'恢复为草稿'}).click();await page.getByRole('button',{name:'恢复',exact:true}).click();await expect(page.getByText('没有可管理的文档')).toBeVisible();await page.goto(url+`/knowledge/documents/${did}/edit`);await expect(page.getByRole('textbox',{name:'Markdown 正文'})).toBeVisible();
  await page.goto(url+'/knowledge/overview');await page.setViewportSize({width:390,height:844});await shot('home-mobile');expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2)).toBeTruthy();await page.setViewportSize({width:1440,height:1000});
 })
 await check('controlled-space-review-is-independent-and-publishes-atomically',async()=>{
  await auth('owner')
  const created=await api('POST','/spaces',{name:'受控复核验收空间',review_required:true})
  expect(created.status).toBe(200)
  const controlledId=created.data.id
  expect((await api('PUT',`/spaces/${controlledId}/members`,{user_id:data.users.publisher.id,role:'publisher'})).status).toBe(200)
  const draft=await api('POST','/documents',{space_id:controlledId,title:'异人复核验收手册'})
  const saved=await api('PUT',`/documents/${draft.data.id}/draft`,{title:'异人复核验收手册',markdown:'REVIEW_GATE_SYNTHETIC_CONTENT',revision:draft.data.draft.revision,document_type:'deployment'})
  expect((await api('POST',`/documents/${draft.data.id}/publish`,{revision:saved.data.draft.revision,change_note:'作者直发尝试'})).status).toBe(409)
  const submitted=await api('POST',`/documents/${draft.data.id}/review`,{revision:saved.data.draft.revision})
  expect(submitted.data.review.status).toBe('pending')
  expect((await api('GET','/reviews/pending')).data.total).toBe(0)
  await auth('publisher')
  await page.goto(url+'/knowledge/governance')
  await page.getByText('发布复核队列',{exact:true}).click()
  const row=page.getByRole('row').filter({hasText:'异人复核验收手册'})
  await expect(row).toBeVisible()
  await row.getByRole('button',{name:'打开复核'}).click()
  await page.waitForURL(/\/documents\/\d+\/review\?review_id=/)
  await expect(page.locator('.knowledge-markdown')).toContainText('REVIEW_GATE_SYNTHETIC_CONTENT')
  await page.getByRole('button',{name:'复核并发布'}).click()
  await page.waitForURL(new RegExp(`/documents/${draft.data.id}$`))
  const versions=(await api('GET',`/documents/${draft.data.id}/versions`)).data
  expect(versions).toHaveLength(1)
  expect(versions[0].published_by).toBe(data.users.publisher.id)
  await shot('controlled-review-published')
 })
 await check('browser-console',async()=>{expect(consoleErrors).toEqual([])})
}catch(e){failures.push(e.message);console.error(e.message);try{await shot('last-failure')}catch{}}finally{await fs.writeFile(path.join(out,'results.json'),JSON.stringify({checks,failures,consoleErrors,network},null,2));await browser.close()}
if(failures.length)process.exitCode=1
