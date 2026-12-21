import {chromium,expect as baseExpect} from '@playwright/test'
import fs from 'node:fs/promises'
import path from 'node:path'
const expect=baseExpect.configure({timeout:45000})
const data=JSON.parse(await fs.readFile('/tmp/knowledge-phase1-acceptance.json','utf8'))
const out=path.resolve('../output/playwright/knowledge-phase1');await fs.mkdir(out,{recursive:true})
const browser=await chromium.launch({headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--renderer-process-limit=1']})
const context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage()
page.setDefaultTimeout(45000);page.setDefaultNavigationTimeout(120000)
const url='http://127.0.0.1:5179',errors=[],network=[],checks=[]
page.on('pageerror',e=>errors.push(e.message));page.on('response',r=>{const p=new URL(r.url()).pathname;if(p.startsWith('/api/'))network.push({method:r.request().method(),path:p,status:r.status()})})
async function goto(p){await page.goto(url+p,{waitUntil:'domcontentloaded'})}
async function api(method,p,body){return page.evaluate(async({method,p,body})=>{const response=await fetch('/api/knowledge'+p,{method,headers:{Authorization:`Bearer ${sessionStorage.getItem('opspilot_token')}`,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});return{status:response.status,...await response.json()}},{method,p,body})}
async function shot(name){await expect(page.locator('.el-loading-mask:visible')).toHaveCount(0);await page.screenshot({path:path.join(out,name+'.png'),fullPage:true})}
async function check(name,fn){try{await fn();checks.push({name,status:'passed'})}catch(e){checks.push({name,status:'failed',message:e.message});throw e}}
try{
 await goto('/login?redirect=/knowledge/overview');await page.getByPlaceholder('用户名').fill(data.users.owner.username);await page.getByPlaceholder('密码').fill(data.users.owner.password);await page.getByRole('button',{name:'登录',exact:true}).click();await expect(page.getByRole('heading',{name:'文档与知识库',exact:true})).toBeVisible()
 const did=1
 await check('image-attachment-task-table-code-roundtrip',async()=>{
  await goto(`/knowledge/documents/${did}/edit`);await expect(page.getByRole('textbox',{name:'Markdown 正文'})).toBeVisible();
  const existing=(await api('GET',`/documents/${did}?draft=true`)).data;
  if (!existing.attachments.some(a=>a.filename==='knowledge-acceptance-diagram.png')) await page.locator('input[type=file][accept*=".png"]').setInputFiles('/tmp/knowledge-acceptance-diagram.png');await expect(page.locator('.kc-attachment-list')).toContainText('knowledge-acceptance-diagram.png');await expect(page.locator('.knowledge-markdown img')).toHaveJSProperty('naturalWidth',360);
  const before=await page.getByRole('textbox',{name:'Markdown 正文'}).inputValue();expect(before).toContain('runbook.txt');expect(before).toContain('systemctl status nginx');
  await page.getByText('可视化',{exact:true}).click();await expect(page.locator('.vditor-wysiwyg')).toBeVisible();await expect(page.locator('.vditor-wysiwyg table')).toBeVisible();await page.getByText('Markdown',{exact:true}).click();
  const after=await page.getByRole('textbox',{name:'Markdown 正文'}).inputValue();expect(after).toContain('runbook.txt');expect(after).toContain('knowledge-acceptance-diagram.png');expect(after).toContain('systemctl status nginx');expect(after).toContain('检查监听端口');expect(after).toContain('| 参数');await expect(page.locator('.knowledge-markdown img')).toHaveJSProperty('naturalWidth',360);await shot('editor-image-roundtrip');
 })
 await check('xss-sanitization-source-visual-reading',async()=>{
  const text=await page.getByRole('textbox',{name:'Markdown 正文'}).inputValue();await page.getByRole('textbox',{name:'Markdown 正文'}).fill(text+'\n<script>window.KNOWLEDGE_XSS=1</script>\n<img src=x onerror="window.KNOWLEDGE_XSS=2">\n[恶意链接](javascript:alert(1))\n![外部跟踪](https://invalid.example/tracker.png)\n');
  await expect(page.getByRole('status').filter({hasText:'全部修改已保存'})).toBeVisible();expect(await page.evaluate(()=>window.KNOWLEDGE_XSS)).toBeUndefined();expect(await page.locator('.knowledge-markdown [onerror],.knowledge-markdown script,.knowledge-markdown a[href^="javascript:"]').count()).toBe(0);
  await page.getByText('可视化',{exact:true}).click();await expect(page.locator('.vditor-wysiwyg')).toBeVisible();expect(await page.evaluate(()=>window.KNOWLEDGE_XSS)).toBeUndefined();expect(await page.locator('.vditor-wysiwyg [onerror],.vditor-wysiwyg script,.vditor-wysiwyg a[href^="javascript:"]').count()).toBe(0);await page.getByText('Markdown',{exact:true}).click();
  // Remove the hostile fixture after proving it cannot execute, then publish real content.
  await page.getByRole('textbox',{name:'Markdown 正文'}).fill(text);await expect(page.getByRole('status').filter({hasText:'全部修改已保存'})).toBeVisible();await page.getByRole('button',{name:'发布文档',exact:true}).click();await page.getByRole('button',{name:'确认发布'}).click();await page.waitForURL(new RegExp(`/documents/${did}$`));await expect(page.locator('.knowledge-markdown img')).toHaveJSProperty('naturalWidth',360);await shot('document-reading-image');
 })
 await check('concurrent-editor-conflict-and-navigation-protection',async()=>{
  await goto(`/knowledge/documents/${did}/edit`);await expect(page.getByRole('textbox',{name:'Markdown 正文'})).toBeVisible();const before=(await api('GET',`/documents/${did}?draft=true`)).data.draft;
  const changed=await api('PUT',`/documents/${did}/draft`,{title:before.title,markdown:before.markdown+'\n服务器并发更新\n',document_type:before.document_type,environment:before.environment,tags:before.tags,revision:before.revision});expect(changed.status).toBe(200);
  await page.getByRole('textbox',{name:'Markdown 正文'}).fill(before.markdown+'\n本地并发修改\n');await expect(page.getByRole('status')).toContainText('发现编辑冲突');expect(await page.getByRole('textbox',{name:'Markdown 正文'}).inputValue()).toContain('本地并发修改');await shot('editor-conflict');
  await page.getByRole('button',{name:'返回阅读',exact:true}).click();await expect(page.getByText('离开编辑页',{exact:true})).toBeVisible();await page.getByRole('button',{name:'继续编辑',exact:true}).click();await expect(page.getByRole('textbox',{name:'Markdown 正文'})).toBeVisible();
  await page.getByRole('button',{name:'返回阅读',exact:true}).click();await page.getByRole('button',{name:'仍然离开',exact:true}).click();await page.waitForURL(new RegExp(`/documents/${did}$`));expect((await api('GET',`/documents/${did}`)).data.markdown).not.toContain('服务器并发更新');
 })
 await check('screenshots-loaded-and-light-theme',async()=>{
  await goto('/knowledge/spaces');await expect(page.locator('.space-item').first()).toBeVisible();await shot('spaces-list');
  await goto('/knowledge/overview');await expect(page.getByRole('heading',{name:'文档与知识库',exact:true})).toBeVisible();await expect(page.locator('.space-row').first()).toBeVisible();await shot('knowledge-home');
  await goto('/knowledge/templates');await expect(page.locator('.kc-template-grid article')).toHaveCount(4);await shot('templates');
  await page.evaluate(()=>document.documentElement.setAttribute('data-theme','light'));await goto(`/knowledge/documents/${did}`);await expect(page.locator('.knowledge-markdown img')).toHaveJSProperty('naturalWidth',360);await page.evaluate(()=>document.documentElement.setAttribute('data-theme','light'));await shot('reading-light');
  await page.setViewportSize({width:390,height:844});await goto(`/knowledge/documents/${did}`);await expect(page.locator('.knowledge-markdown img')).toHaveJSProperty('naturalWidth',360);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2)).toBeTruthy();await shot('reading-mobile');
 })
 await check('console-clean-and-no-unexpected-server-errors',async()=>{expect(errors).toEqual([]);expect(network.filter(r=>r.status>=500)).toEqual([])})
}catch(e){console.error(e.message);try{await shot('supplemental-failure')}catch{}}finally{await fs.writeFile(path.join(out,'security-results.json'),JSON.stringify({checks,errors,network},null,2));await browser.close()}
if(checks.some(x=>x.status==='failed')||checks.length!==5)process.exitCode=1
