async page => {
 const routes=[{"path": "/finops/cost-analysis", "name": "FinOpsCostAnalysis", "file": "finops/CostAnalysis.vue", "title": "费用分析", "meta": {"title": "费用分析", "icon": "TrendCharts", "order": 2, "permissions": ["finops:cost_read"]}}, {"path": "/finops/business-costs", "name": "FinOpsBusinessCosts", "file": "finops/BusinessCosts.vue", "title": "业务系统成本", "meta": {"title": "业务系统成本", "icon": "PieChart", "order": 3, "permissions": ["finops:cost_read"]}}, {"path": "/finops/billing", "name": "FinOpsBilling", "file": "finops/Billing.vue", "title": "账单与分摊", "meta": {"title": "账单与分摊", "icon": "Tickets", "order": 4, "permissions": ["finops:cost_read"]}}, {"path": "/finops/efficiency", "name": "FinOpsEfficiency", "file": "finops/Efficiency.vue", "title": "资源效率", "meta": {"title": "资源效率", "icon": "TrendCharts", "order": 5, "permissions": ["finops:recommendation_read"]}}, {"path": "/finops/optimization", "name": "FinOpsOptimization", "file": "finops/Optimization.vue", "title": "优化执行", "meta": {"title": "优化执行", "icon": "CircleCheck", "order": 6, "permissions": ["finops:recommendation_read"]}}, {"path": "/finops/governance", "name": "FinOpsGovernance", "file": "finops/Governance.vue", "title": "预算与治理配置", "meta": {"title": "预算与治理配置", "icon": "SetUp", "order": 7, "permissions": ["finops:governance_manage"]}}],checks=[],errors=[],layouts=[];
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
   if([1440,390].includes(width)&&['/finops/cost-analysis', '/finops/business-costs', '/finops/billing', '/finops/efficiency', '/finops/optimization', '/finops/governance'].includes(route.path))await page.screenshot({path:'output/playwright/ui-assets-costs-20261105/'+route.path.slice(1).replaceAll('/','-')+'-'+width+'.png'});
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