async page => {
 const routes=[{"path": "/kubernetes/network/endpoints", "name": "K8sEndpoints", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Endpoints", "meta": {"title": "Endpoints", "icon": "Link", "order": 2, "permissions": ["k8s:read"], "k8sResource": "endpoints"}}, {"path": "/kubernetes/network/endpointslices", "name": "K8sEndpointSlices", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "EndpointSlice", "meta": {"title": "EndpointSlice", "icon": "Link", "order": 3, "permissions": ["k8s:read"], "k8sResource": "endpointslices"}}, {"path": "/kubernetes/network/ingresses", "name": "K8sIngresses", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "Ingress", "meta": {"title": "Ingress", "icon": "Share", "order": 4, "permissions": ["k8s:read"], "k8sResource": "ingresses"}}, {"path": "/kubernetes/network/networkpolicies", "name": "K8sNetworkPolicies", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "NetworkPolicy", "meta": {"title": "NetworkPolicy", "icon": "Lock", "order": 5, "permissions": ["k8s:read"], "k8sResource": "networkpolicies"}}, {"path": "/kubernetes/storage/persistentvolumes", "name": "K8sPVs", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "PV", "meta": {"title": "PV", "icon": "Coin", "order": 1, "permissions": ["k8s:read"], "k8sResource": "persistentvolumes"}}, {"path": "/kubernetes/storage/persistentvolumeclaims", "name": "K8sPVCs", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "PVC", "meta": {"title": "PVC", "icon": "Tickets", "order": 2, "permissions": ["k8s:read"], "k8sResource": "persistentvolumeclaims"}}, {"path": "/kubernetes/storage/storageclasses", "name": "K8sStorageClasses", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "StorageClass", "meta": {"title": "StorageClass", "icon": "SetUp", "order": 3, "permissions": ["k8s:read"], "k8sResource": "storageclasses"}}, {"path": "/kubernetes/configuration/configmaps", "name": "K8sConfigMaps", "file": "kubernetes/KubernetesResourceExplorer.vue", "title": "ConfigMap", "meta": {"title": "ConfigMap", "icon": "Document", "order": 1, "permissions": ["k8s:read"], "k8sResource": "configmaps"}}],checks=[],errors=[],layouts=[];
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