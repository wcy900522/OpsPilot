async(page)=>{
  const errors=[],checks=[],failures=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('requestfailed',request=>failures.push({url:request.url(),error:request.failure()?.errorText}));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name);};
  await page.goto('http://129.211.221.190/login');
  await page.getByRole('heading',{name:'登录控制台',exact:true}).waitFor();
  verify('正式环境加载指定版本',await page.locator('script[src="/assets/index-G51sCt29.js"]').count()===1);
  verify('登录表单可用',await page.getByRole('textbox',{name:'用户名',exact:true}).isVisible() && await page.getByRole('textbox',{name:'密码',exact:true}).isVisible() && await page.getByRole('button',{name:'登录',exact:true}).isEnabled());
  for(const width of [1440,390]){
    await page.setViewportSize({width,height:width===390?844:900});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    verify(`正式登录页 ${width}px 无横向溢出`,await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.body.scrollWidth<=innerWidth));
    await page.screenshot({path:`output/releases/ui-20261105-phase4-runtime/production-login-${width}.png`,fullPage:true});
  }
  for(const path of ["/dashboard", "/kubernetes/workloads/pods", "/kubernetes/workloads/deployments", "/kubernetes/workloads/statefulsets", "/kubernetes/workloads/daemonsets", "/kubernetes/workloads/replicasets", "/kubernetes/workloads/jobs", "/kubernetes/workloads/cronjobs", "/kubernetes/network/services", "/kubernetes/network/endpoints", "/kubernetes/network/endpointslices", "/kubernetes/network/ingresses", "/kubernetes/network/networkpolicies", "/kubernetes/storage/persistentvolumes", "/kubernetes/storage/persistentvolumeclaims", "/kubernetes/storage/storageclasses", "/kubernetes/configuration/configmaps", "/kubernetes/configuration/secrets", "/kubernetes/clusters", "/kubernetes/nodes", "/kubernetes/namespaces", "/kubernetes/helm", "/kubernetes/argocd", "/kubernetes/events", "/kubernetes/discovery", "/kubernetes/access-grants", "/kubernetes/exec-audit", "/monitoring/hosts", "/monitoring/kubernetes", "/monitoring/applications", "/monitoring/databases", "/monitoring/middleware", "/monitoring/custom", "/monitoring/dashboards", "/monitoring/alerts", "/monitoring/alert-rules", "/monitoring/sla", "/monitoring/settings", "/operations/resources", "/operations/management", "/operations/files", "/operations/ssh-terminal", "/operations/command-audit", "/operations/login-audit", "/operations/sessions", "/operations/replay", "/operations/permissions", "/operations/statistics", "/operations/windows-commands", "/operations/windows-services", "/operations/windows-files"]){
    await page.evaluate(async path=>{const router=document.querySelector('#app').__vue_app__.config.globalProperties.$router;await router.push(path)},path);
    await page.getByRole('heading',{name:'登录控制台',exact:true}).waitFor();
    verify(`未登录访问 ${path} 保留登录守卫`,new URL(page.url()).pathname==='/login'&&new URL(page.url()).searchParams.get('redirect')===path);
  }
  verify('正式页面无脚本异常',errors.length===0);
  verify('正式页面无资源加载失败',failures.length===0);
  return {checks,errors,failures,mockedRequests:false,authenticatedBusinessFlowsTested:false};
}
