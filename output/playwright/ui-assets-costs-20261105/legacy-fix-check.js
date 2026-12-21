async page => {
 const routes=[{"path": "/cloud-resource-center/overview", "name": "CloudResourceOverview", "file": "cloud-resource-center/Overview.vue", "title": "云资源概览", "meta": {"title": "云资源概览", "icon": "DataAnalysis", "order": 1, "permissions": ["cloud_resource:view"]}}, {"path": "/cloud-resource-center/topology", "name": "CloudTopology", "file": "cloud-resource-center/Topology.vue", "title": "资源关系拓扑", "meta": {"title": "资源关系拓扑", "icon": "Share", "order": 2, "permissions": ["cloud_resource:view"], "menuGroup": {"key": "governance", "title": "资源治理", "icon": "PriceTag", "order": 7}}}, {"path": "/monitoring/overview", "name": "MonitoringOverview", "file": "monitoring/Overview.vue", "title": "监控总览", "meta": {"title": "监控总览", "icon": "DataAnalysis", "order": 1, "permissions": ["monitor:view"]}}],checks=[],errors=[],layouts=[];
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
   if([1440,390].includes(width)&&["/cloud-resource-center/overview", "/cloud-resource-center/topology", "/monitoring/overview"].includes(route.path))await page.screenshot({path:'output/playwright/ui-assets-costs-20261105/'+route.path.slice(1).replaceAll('/','-')+'-'+width+'.png'});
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