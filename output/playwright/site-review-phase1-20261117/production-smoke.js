async page => {
  const live=await page.context().newPage(), errors=[];
  live.on('pageerror',error=>errors.push(error.message));
  await live.setViewportSize({width:1440,height:960});
  await live.goto('http://129.211.221.190/cicd/history?status=failed');
  await live.waitForURL('**/login?redirect=**');
  await live.locator('input').first().waitFor();
  const ready=await live.request.get('http://129.211.221.190/api/health/ready');
  if(ready.status()!==200)throw Error('Production readiness failed');
  for(const path of ['/api/dashboard/service-health','/api/releases/?view=finished','/api/log-center/sources']){
    const response=await live.request.get('http://129.211.221.190'+path);
    if(response.status()!==401)throw Error('Unauthenticated access guard failed: '+path);
  }
  await live.screenshot({path:'output/playwright/site-review-phase1-20261117/production-login-1440.png',animations:'disabled'});
  if(errors.length)throw Error(errors.join('\n'));
  await live.close();
  return {publicEntry:true,loginRedirect:true,apiReady:true,authenticationGuards:true,pageErrors:errors};
}
