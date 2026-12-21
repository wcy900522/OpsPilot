async page => {
 const routes=[{"path": "/kubernetes/configuration/secrets", "name": "K8sSecrets", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Secret", "meta": {"title": "Secret", "icon": "Key", "order": 2, "permissions": ["k8s:read"], "k8sResource": "secrets"}}, {"path": "/kubernetes/clusters", "name": "Clusters", "file": "kubernetes/Clusters.vue", "title": "集群管理", "meta": {"title": "集群管理", "icon": "Monitor", "order": 2, "permissions": ["k8s:read"]}}, {"path": "/kubernetes/nodes", "name": "K8sNodes", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "节点管理", "meta": {"title": "节点管理", "icon": "Cpu", "order": 3, "permissions": ["k8s:read"], "k8sResource": "nodes"}}, {"path": "/kubernetes/namespaces", "name": "Namespaces", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Namespace管理", "meta": {"title": "Namespace管理", "icon": "FolderOpened", "order": 4, "permissions": ["k8s:read"], "k8sResource": "namespaces"}}, {"path": "/kubernetes/helm", "name": "Helm", "file": "kubernetes/KubernetesHelm.vue", "title": "Helm Releases", "meta": {"title": "Helm Releases", "icon": "Coin", "order": 9, "permissions": ["k8s:read"]}}, {"path": "/kubernetes/argocd", "name": "ArgoCD", "file": "kubernetes/KubernetesArgoCD.vue", "title": "ArgoCD", "meta": {"title": "ArgoCD", "icon": "Compass", "order": 10, "permissions": ["k8s:read"]}}, {"path": "/kubernetes/events", "name": "K8sEvents", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Events", "meta": {"title": "Events", "icon": "Bell", "order": 11, "permissions": ["k8s:read"], "k8sResource": "events"}}, {"path": "/kubernetes/discovery", "name": "K8sDiscovery", "file": "kubernetes/KubernetesDiscovery.vue", "title": "资源发现与同步", "meta": {"title": "资源发现与同步", "icon": "RefreshRight", "order": 12, "permissions": ["k8s:read"]}}],checks=[],errors=[],layouts=[];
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