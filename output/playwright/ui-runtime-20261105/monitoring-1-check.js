async page => {
 const routes=[{"path": "/monitoring/hosts", "name": "MonitoringHosts", "file": "monitoring/Objects.vue", "title": "主机监控", "meta": {"title": "主机监控", "icon": "Monitor", "order": 2, "permissions": ["monitor:view"], "monitorObjectType": "hosts"}}, {"path": "/monitoring/kubernetes", "name": "MonitoringKubernetes", "file": "monitoring/Objects.vue", "title": "Kubernetes监控", "meta": {"title": "Kubernetes监控", "icon": "Platform", "order": 3, "permissions": ["monitor:view"], "monitorObjectType": "kubernetes"}}, {"path": "/monitoring/applications", "name": "MonitoringApplications", "file": "monitoring/Objects.vue", "title": "应用监控", "meta": {"title": "应用监控", "icon": "Box", "order": 4, "permissions": ["monitor:view"], "monitorObjectType": "applications"}}, {"path": "/monitoring/databases", "name": "MonitoringDatabases", "file": "monitoring/Targets.vue", "title": "数据库监控", "meta": {"title": "数据库监控", "icon": "Coin", "order": 5, "permissions": ["monitor:view"], "targetType": "database"}}, {"path": "/monitoring/middleware", "name": "MonitoringMiddleware", "file": "monitoring/Targets.vue", "title": "中间件监控", "meta": {"title": "中间件监控", "icon": "Connection", "order": 6, "permissions": ["monitor:view"], "targetType": "middleware"}}, {"path": "/monitoring/custom", "name": "MonitoringCustom", "file": "monitoring/Targets.vue", "title": "自定义监控", "meta": {"title": "自定义监控", "icon": "Operation", "order": 7, "permissions": ["monitor:view"], "targetType": "custom"}}, {"path": "/monitoring/dashboards", "name": "MonitoringDashboards", "file": "monitoring/Dashboards.vue", "title": "Dashboard", "meta": {"title": "Dashboard", "icon": "Grid", "order": 8, "permissions": ["dashboard:view"]}}, {"path": "/monitoring/alerts", "name": "MonitoringAlerts", "file": "monitoring/Alerts.vue", "title": "告警中心", "meta": {"title": "告警中心", "icon": "Bell", "order": 9, "permissions": ["alert:view"]}}],checks=[],errors=[],layouts=[];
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