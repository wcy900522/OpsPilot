async page => {
 const routes=[{"path": "/log-center/overview", "name": "LogOverview", "file": "log-center/Overview.vue", "title": "日志概览", "meta": {"title": "日志概览", "icon": "DataAnalysis", "order": 1, "permissions": ["log:view"]}}, {"path": "/log-center/search", "name": "LogSearch", "file": "log-center/Search.vue", "title": "日志检索", "meta": {"title": "日志检索", "icon": "Search", "order": 2, "permissions": ["log:view"]}}, {"path": "/log-center/linux", "name": "LinuxLogs", "file": "log-center/Sources.vue", "title": "Linux日志", "meta": {"title": "Linux日志", "icon": "Monitor", "order": 3, "permissions": ["log:view"], "sourceType": "linux"}}, {"path": "/log-center/windows", "name": "WindowsLogs", "file": "log-center/Sources.vue", "title": "Windows日志", "meta": {"title": "Windows日志", "icon": "Monitor", "order": 4, "permissions": ["log:view"], "sourceType": "windows"}}, {"path": "/log-center/kubernetes", "name": "KubernetesLogs", "file": "log-center/Sources.vue", "title": "Kubernetes日志", "meta": {"title": "Kubernetes日志", "icon": "Platform", "order": 5, "permissions": ["log:view"], "sourceType": "kubernetes"}}, {"path": "/log-center/applications", "name": "ApplicationLogs", "file": "log-center/Sources.vue", "title": "应用日志", "meta": {"title": "应用日志", "icon": "Box", "order": 6, "permissions": ["log:view"], "sourceType": "application"}}, {"path": "/log-center/audit", "name": "UnifiedAuditLogs", "file": "log-center/Audit.vue", "title": "审计日志", "meta": {"title": "审计日志", "icon": "DocumentCopy", "order": 7, "permissions": ["log:view"]}}, {"path": "/log-center/analysis", "name": "LogAnalysis", "file": "log-center/Analysis.vue", "title": "日志分析", "meta": {"title": "日志分析", "icon": "TrendCharts", "order": 9, "permissions": ["log:view"]}}, {"path": "/log-center/archives", "name": "LogArchives", "file": "log-center/Archives.vue", "title": "日志归档", "meta": {"title": "日志归档", "icon": "FolderOpened", "order": 10, "permissions": ["log_archive:manage"]}}, {"path": "/log-center/settings", "name": "LogSettings", "file": "log-center/Settings.vue", "title": "日志配置", "meta": {"title": "日志配置", "icon": "Setting", "order": 11, "permissions": ["log_provider:manage"]}}],checks=[],errors=[],layouts=[];
 page.on('pageerror',e=>errors.push(e.message));
 const check=(name,pass,detail)=>{checks.push({name,pass,...(detail?{detail}:{})});if(!pass)throw new Error(name)};
 const settled=()=>page.waitForFunction(()=>[...document.querySelectorAll('.query-feedback')].every(n=>n.getAttribute('aria-busy')==='false'));
 try {
 for(const route of routes){
  await page.goto('http://127.0.0.1:5182'+route.path);await page.locator('.ui-workbench').waitFor();await settled();
  check(route.path+' 正常读取',await page.locator('.query-feedback__error').count()===0);
  check(route.path+' 统一标题',await page.locator('.page-header .ph-title').count()===1);
  for(const width of [1440,1280,980,760,390]){
   await page.setViewportSize({width,height:width===390?844:900});
   await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
   const size=await page.evaluate(()=>({document:document.documentElement.scrollWidth,content:document.querySelector('.content').scrollWidth,client:document.querySelector('.content').clientWidth}));
   layouts.push({path:route.path,width,...size});check(route.path+' '+width+'px 无横向溢出',size.document<=width&&size.content<=size.client+1,size);
   if([1440,390].includes(width)&&['/automation/overview','/automation/schedules','/automation/scripts','/log-center/search','/log-center/overview','/system/users','/system/roles'].includes(route.path))await page.screenshot({path:'output/playwright/ui-operations-admin-20261105/'+route.path.slice(1).replaceAll('/','-')+'-'+width+'.png'});
  }
  for(const scenario of ['empty','error','forbidden']){
   await page.goto('http://127.0.0.1:5182'+route.path+'?scenario='+scenario);await page.locator('.ui-workbench').waitFor();await settled();
   check(route.path+' '+scenario+' 状态明确',scenario==='empty'?await page.locator('.query-feedback__error').count()===0:await page.locator('.query-feedback__error').first().isVisible());
   if(scenario!=='empty')check(route.path+' '+scenario+' 不显示旧列表',await page.locator('.el-table__body-wrapper tbody tr').count()===0);
  }
 }
 check('页面无脚本异常',errors.length===0);
 }catch(e){return {checks,layouts,errors,failure:e.message,url:page.url()}}
 return {checks,layouts,errors,routes:routes.length};
}