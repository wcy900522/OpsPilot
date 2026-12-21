async page => {
 const routes=[{"path": "/cmdb/assets", "name": "Assets", "file": "cmdb/Assets.vue", "title": "资产中心", "meta": {"title": "资产中心", "icon": "Briefcase", "order": 1, "permissions": ["cloud_resource:view"]}}, {"path": "/cmdb/accounts", "name": "Accounts", "file": "cmdb/Accounts.vue", "title": "云账号管理", "meta": {"title": "云账号管理", "icon": "User", "order": 2, "permissions": ["cloud_provider:manage"]}}, {"path": "/cmdb/sync-tasks", "name": "SyncTasks", "file": "cmdb/SyncTasks.vue", "title": "同步日志", "meta": {"title": "同步日志", "icon": "DocumentCopy", "order": 3, "permissions": ["cloud_resource:view"]}}, {"path": "/applications/topology", "name": "Topology", "file": "applications/Topology.vue", "title": "应用拓扑", "meta": {"title": "应用拓扑", "icon": "Share", "order": 3}}, {"path": "/applications/architecture", "name": "ApplicationArchitecture", "file": "applications/Architecture.vue", "title": "资源架构与归属", "meta": {"title": "资源架构与归属", "icon": "Connection", "order": 4, "permissions": ["app:read"]}}],checks=[],errors=[],layouts=[];
 page.on('pageerror',e=>errors.push(e.message));
 const check=(name,pass,detail)=>{checks.push({name,pass,...(detail?{detail}:{})});if(!pass)throw new Error(name)};
 const settled=()=>page.waitForFunction(()=>[...document.querySelectorAll('.query-feedback')].every(n=>n.getAttribute('aria-busy')==='false'));
 try {
 for(const route of routes){
  await page.goto('http://127.0.0.1:5184'+route.path);await page.locator('.ui-workbench').waitFor();await settled();
  check(route.path+' 正常读取',await page.locator('.query-feedback__error').count()===0);
  check(route.path+' 统一标题',await page.locator('.page-header .ph-title,.finops-page-header h1,.finops-header h1,.finops-page-header h2,.finops-header h2').count()===1);
  for(const width of [1440,1280,980,760,390]){
   await page.setViewportSize({width,height:width===390?844:900});
   await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
   const size=await page.evaluate(()=>({document:document.documentElement.scrollWidth,content:document.querySelector('.content').scrollWidth,client:document.querySelector('.content').clientWidth}));
   layouts.push({path:route.path,width,...size});check(route.path+' '+width+'px 无横向溢出',size.document<=width&&size.content<=size.client+1,size);
   if([1440,390].includes(width)&&['/cmdb/assets', '/cmdb/accounts', '/cmdb/sync-tasks', '/applications/topology', '/applications/architecture'].includes(route.path))await page.screenshot({path:'output/playwright/ui-assets-costs-20261105/'+route.path.slice(1).replaceAll('/','-')+'-'+width+'.png'});
  }
  for(const scenario of ['empty','error','forbidden']){
   await page.goto('http://127.0.0.1:5184'+route.path+'?scenario='+scenario);await page.locator('.ui-workbench').waitFor();await settled();
   check(route.path+' '+scenario+' 状态明确',scenario==='empty'?await page.locator('.query-feedback__error').count()===0:await page.locator('.query-feedback__error').first().isVisible());
   if(scenario!=='empty')check(route.path+' '+scenario+' 不显示旧列表',await page.locator('.el-table__body-wrapper tbody tr').count()===0);
  }
 }
 check('页面无脚本异常',errors.length===0);
 }catch(e){return {checks,layouts,errors,failure:e.message,url:page.url()}}
 return {checks,layouts,errors,routes:routes.length};
}