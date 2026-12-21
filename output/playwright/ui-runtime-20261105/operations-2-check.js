async page => {
 const routes=[{"path": "/operations/permissions", "name": "OpsPermissions", "file": "operations/PermissionGrant.vue", "title": "权限授权", "meta": {"title": "权限授权", "icon": "Lock", "order": 8}}, {"path": "/operations/statistics", "name": "OpsStatistics", "file": "operations/Statistics.vue", "title": "运维统计", "meta": {"title": "运维统计", "icon": "DataAnalysis", "order": 9}}, {"path": "/operations/windows-commands", "name": "OpsWindowsCommands", "file": "operations/WindowsCommandAudit.vue", "title": "Windows命令审计", "meta": {"title": "Windows命令审计", "icon": "DocumentCopy", "order": 10, "hidden": true}}, {"path": "/operations/windows-services", "name": "OpsWindowsServices", "file": "operations/WindowsServiceManagement.vue", "title": "Windows服务管理", "meta": {"title": "Windows服务管理", "icon": "Tools", "order": 11, "hidden": true}}, {"path": "/operations/windows-files", "name": "OpsWindowsFiles", "file": "operations/WindowsFileAudit.vue", "title": "Windows文件审计", "meta": {"title": "Windows文件审计", "icon": "DocumentCopy", "order": 12, "hidden": true}}],checks=[],errors=[],layouts=[];
 page.on('pageerror',e=>errors.push(e.message));
 const check=(name,pass,detail)=>{checks.push({name,pass,...(detail?{detail}:{})});if(!pass)throw new Error(name)};
 const settled=()=>page.waitForFunction(()=>[...document.querySelectorAll('.query-feedback')].every(n=>n.getAttribute('aria-busy')==='false'));
 try {
 for(const route of routes){
  await page.goto('http://127.0.0.1:5183'+route.path);await page.locator('.ui-workbench').waitFor();await settled();
  check(route.path+' 正常读取',await page.locator('.query-feedback__error').count()===0);
  check(route.path+' 统一标题',await page.locator('.page-header .ph-title').count()===1);
  for(const width of [1440,1280,980,760,390]){
   await page.setViewportSize({width,height:width===390?844:900});
   await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
   const size=await page.evaluate(()=>({document:document.documentElement.scrollWidth,content:document.querySelector('.content').scrollWidth,client:document.querySelector('.content').clientWidth}));
   layouts.push({path:route.path,width,...size});check(route.path+' '+width+'px 无横向溢出',size.document<=width&&size.content<=size.client+1,size);
   if([1440,390].includes(width)&&['/monitoring/alerts','/monitoring/dashboards','/operations/statistics','/operations/files','/operations/ssh-terminal','/kubernetes/workloads/pods','/kubernetes/access-grants'].includes(route.path))await page.screenshot({path:'output/playwright/ui-runtime-20261105/'+route.path.slice(1).replaceAll('/','-')+'-'+width+'.png'});
  }
  for(const scenario of ['empty','error','forbidden']){
   await page.goto('http://127.0.0.1:5183'+route.path+'?scenario='+scenario);await page.locator('.ui-workbench').waitFor();await settled();
   check(route.path+' '+scenario+' 状态明确',scenario==='empty'?await page.locator('.query-feedback__error').count()===0:await page.locator('.query-feedback__error').first().isVisible());
   if(scenario!=='empty')check(route.path+' '+scenario+' 不显示旧列表',await page.locator('.el-table__body-wrapper tbody tr').count()===0);
  }
 }
 check('页面无脚本异常',errors.length===0);
 }catch(e){return {checks,layouts,errors,failure:e.message,url:page.url()}}
 return {checks,layouts,errors,routes:routes.length};
}