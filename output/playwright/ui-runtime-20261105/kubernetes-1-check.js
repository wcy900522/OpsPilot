async page => {
 const routes=[{"path": "/kubernetes/workloads/pods", "name": "K8sPods", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Pod", "meta": {"title": "Pod", "icon": "Box", "order": 1, "permissions": ["k8s:read"], "k8sResource": "pods"}}, {"path": "/kubernetes/workloads/deployments", "name": "K8sDeployments", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Deployment", "meta": {"title": "Deployment", "icon": "Operation", "order": 2, "permissions": ["k8s:read"], "k8sResource": "deployments"}}, {"path": "/kubernetes/workloads/statefulsets", "name": "K8sStatefulSets", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "StatefulSet", "meta": {"title": "StatefulSet", "icon": "Operation", "order": 3, "permissions": ["k8s:read"], "k8sResource": "statefulsets"}}, {"path": "/kubernetes/workloads/daemonsets", "name": "K8sDaemonSets", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "DaemonSet", "meta": {"title": "DaemonSet", "icon": "Operation", "order": 4, "permissions": ["k8s:read"], "k8sResource": "daemonsets"}}, {"path": "/kubernetes/workloads/replicasets", "name": "K8sReplicaSets", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "ReplicaSet", "meta": {"title": "ReplicaSet", "icon": "CopyDocument", "order": 5, "permissions": ["k8s:read"], "k8sResource": "replicasets"}}, {"path": "/kubernetes/workloads/jobs", "name": "K8sJobs", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Job", "meta": {"title": "Job", "icon": "Tickets", "order": 6, "permissions": ["k8s:read"], "k8sResource": "jobs"}}, {"path": "/kubernetes/workloads/cronjobs", "name": "K8sCronJobs", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "CronJob", "meta": {"title": "CronJob", "icon": "Clock", "order": 7, "permissions": ["k8s:read"], "k8sResource": "cronjobs"}}, {"path": "/kubernetes/network/services", "name": "K8sServices", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Service", "meta": {"title": "Service", "icon": "Connection", "order": 1, "permissions": ["k8s:read"], "k8sResource": "services"}}],checks=[],errors=[],layouts=[];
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