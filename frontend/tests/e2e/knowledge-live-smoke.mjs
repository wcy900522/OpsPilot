import {chromium,expect} from '@playwright/test'
import fs from 'node:fs/promises'
const credentials=JSON.parse(await fs.readFile('/tmp/knowledge-live-check.json','utf8'))
const out='/work/my_cmdb/cloudcmdb/output/releases/knowledge-center-phase1-20261209'
const browser=await chromium.launch({headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--renderer-process-limit=1']})
const page=await browser.newPage({viewport:{width:1440,height:1000}})
const errors=[],checks=[];page.on('pageerror',error=>errors.push(error.message))
page.on('console',message=>{if(message.type()==='error'&&!message.text().includes('Failed to load resource'))errors.push(message.text())})
page.setDefaultTimeout(30000)
try{
 await page.goto('http://129.211.221.190/login?redirect=/knowledge/overview',{waitUntil:'domcontentloaded'})
 await page.getByPlaceholder('用户名').fill(credentials.username);await page.getByPlaceholder('密码').fill(credentials.password)
 await page.getByRole('button',{name:'登录',exact:true}).click()
 await expect(page.getByRole('heading',{name:'文档与知识库',exact:true})).toBeVisible()
 await expect(page.getByRole('button',{name:'新建知识空间',exact:true})).toHaveCount(0)
 await expect(page.getByRole('button',{name:'新建文档',exact:true})).toHaveCount(0)
 checks.push('real-login-and-read-only-capabilities')
 await page.screenshot({path:out+'/live-knowledge-home.png',fullPage:true})
 await page.goto('http://129.211.221.190/knowledge/templates',{waitUntil:'domcontentloaded'})
 await expect(page.locator('.kc-template-grid article')).toHaveCount(4)
 checks.push('four-builtin-templates')
 await page.goto('http://129.211.221.190/knowledge/spaces',{waitUntil:'domcontentloaded'})
 await expect(page.getByText('暂无可访问的知识空间')).toBeVisible()
 checks.push('authorized-empty-space-list')
 await page.setViewportSize({width:390,height:844})
 await page.goto('http://129.211.221.190/knowledge/overview',{waitUntil:'domcontentloaded'})
 await expect(page.getByRole('heading',{name:'文档与知识库',exact:true})).toBeVisible()
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2)).toBe(true)
 await page.screenshot({path:out+'/live-knowledge-mobile.png',fullPage:true})
 checks.push('mobile-layout')
 const api=await page.evaluate(async()=>{
  const token=sessionStorage.getItem('opspilot_token')
  const headers={Authorization:`Bearer ${token}`}
  const read=await fetch('/api/knowledge/templates',{headers})
  const write=await fetch('/api/knowledge/spaces',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({name:'Should be denied'})})
  const out=await fetch('/api/auth/logout',{method:'POST',headers})
  const revoked=await fetch('/api/knowledge/overview',{headers})
  return {read:read.status,write:write.status,logout:out.status,revoked:revoked.status}
 })
 expect(api).toEqual({read:200,write:403,logout:200,revoked:401});checks.push('write-denied-and-logout-revocation')
 expect(errors).toEqual([])
 await fs.writeFile(out+'/live-browser.json',JSON.stringify({passed:true,checks,errors,api},null,2))
 console.log(JSON.stringify({passed:true,checks:checks.length}))
}catch(error){await fs.writeFile(out+'/live-browser.json',JSON.stringify({passed:false,checks,errors,failure:error.message},null,2));throw error}
finally{await browser.close()}
