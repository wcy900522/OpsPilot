async page => {
 const routes=[{"path": "/automation/overview", "name": "AutomationOverview", "file": "automation/Overview.vue", "title": "自动化概览", "meta": {"title": "自动化概览", "icon": "DataAnalysis", "order": 1, "permissions": ["automation:view"]}}, {"path": "/automation/scripts", "name": "AutomationScripts", "file": "automation/Scripts.vue", "title": "脚本库", "meta": {"title": "脚本库", "icon": "Folder", "order": 2, "permissions": ["automation_script:view"]}}, {"path": "/automation/jobs", "name": "AutomationJobs", "file": "automation/Jobs.vue", "title": "作业模板", "meta": {"title": "作业模板", "icon": "Grid", "order": 3, "permissions": ["automation_job:view"]}}, {"path": "/automation/templates", "name": "AutomationTemplates", "file": "automation/Templates.vue", "title": "场景模板", "meta": {"title": "场景模板", "icon": "Tickets", "order": 4, "permissions": ["automation_template:view"]}}, {"path": "/automation/schedules", "name": "AutomationSchedules", "file": "automation/Schedules.vue", "title": "调度计划", "meta": {"title": "调度计划", "icon": "Clock", "order": 5, "permissions": ["automation_schedule:view"]}}, {"path": "/automation/executions", "name": "AutomationExecutions", "file": "automation/Executions.vue", "title": "执行中心", "meta": {"title": "执行中心", "icon": "SetUp", "order": 6, "permissions": ["automation_execution:view"]}}, {"path": "/automation/approvals", "name": "AutomationApprovals", "file": "automation/Approvals.vue", "title": "执行审批", "meta": {"title": "执行审批", "icon": "CircleCheckFilled", "order": 7, "permissions": ["automation_approval:manage"]}}],checks=[],errors=[],layouts=[];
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