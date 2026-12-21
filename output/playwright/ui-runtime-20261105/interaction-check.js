async page=>{
 const checks=[],errors=[];page.on('pageerror',e=>errors.push(e.message));
 const check=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name)};
 const rows=()=>page.locator('.el-table__body-wrapper tbody tr');
 const settled=()=>page.waitForFunction(()=>[...document.querySelectorAll('.query-feedback')].every(n=>n.getAttribute('aria-busy')==='false'));
 const go=async(path,scenario='normal')=>{await page.goto('http://127.0.0.1:5183'+path+'?scenario='+scenario);await page.locator('.ui-workbench').waitFor();await settled()};
 try{
  await page.setViewportSize({width:1440,height:900});
  await go('/monitoring/alerts');await page.locator('.btn-next').click();await settled();
  check('告警翻页使用第二页',await page.evaluate(()=>window.__uiRequests.some(r=>r.path==='/api/monitoring/alerts'&&r.params.page==='2')));
  await page.getByRole('textbox',{name:'搜索告警名称或摘要',exact:true}).fill('实例');await page.getByRole('textbox',{name:'搜索告警名称或摘要',exact:true}).press('Enter');await settled();
  check('告警新筛选回到第一页',await page.evaluate(()=>window.__uiRequests.filter(r=>r.path==='/api/monitoring/alerts').at(-1).params.page==='1'));
  await go('/monitoring/alerts','write-slow');await rows().first().locator('.el-checkbox').click();await page.getByRole('button',{name:'确认',exact:true}).click();
  await page.waitForFunction(()=>window.__uiRequests.some(r=>r.path==='/api/monitoring/alerts/ack'));
  check('批量告警提交中禁用重复操作',await page.getByRole('button',{name:'确认',exact:true}).isDisabled());await page.waitForTimeout(900);await settled();
  check('批量告警只提交一次',await page.evaluate(()=>window.__uiRequests.filter(r=>r.path==='/api/monitoring/alerts/ack').length===1));
  await page.evaluate(()=>history.replaceState({},'',location.pathname+'?scenario=error'));await page.getByRole('button',{name:'刷新',exact:true}).click();await settled();
  check('告警读取失败清除选择',await rows().count()===0&&await page.getByRole('button',{name:'确认',exact:true}).isDisabled());
  await page.route('**/api/kubernetes/clusters/*/resources/pods**',async route=>{
   const url=new URL(route.request().url());if(!url.pathname.endsWith('/pods'))return route.fallback();
   const keyword=url.searchParams.get('keyword');await page.waitForTimeout(keyword==='slow'?800:40);
   const name=keyword==='slow'?'slow 旧查询 Pod':keyword==='fast'?'fast 最新查询 Pod':'orders-7d9c';
   await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({code:0,data:{items:[{name,namespace:'production',uid:'pod-1',status:'Running',labels:{app:'orders'},ready:'1/1',restarts:0}],continue_token:'',observed_at:new Date().toISOString(),metrics:{available:false,message:'尚未配置指标来源'}}})});
  });
  await go('/kubernetes/workloads/pods');await rows().first().waitFor();
  await page.locator('.refresh-select').click();await page.getByRole('option',{name:'关闭自动刷新',exact:true}).click();
  const search=page.locator('.keyword-input input');await search.fill('slow');await search.press('Enter');await page.waitForTimeout(80);await search.fill('fast');await search.press('Enter');
  await page.getByText('fast 最新查询 Pod',{exact:true}).waitFor();await page.waitForTimeout(900);
  check('资源快速查询保留最新响应',await page.getByText('fast 最新查询 Pod',{exact:true}).count()===1);
  await page.unroute('**/api/kubernetes/clusters/*/resources/pods**');
  let mode='race';
  await page.route('**/api/kubernetes/exec-sessions/*',async route=>{
   const id=new URL(route.request().url()).pathname.split('/').at(-1);await page.waitForTimeout(mode==='race'&&id==='exec-1'?800:40);
   await route.fulfill({status:mode==='error'?403:200,contentType:'application/json',body:JSON.stringify({code:mode==='error'?403:0,data:mode==='error'?null:{username:'陈明',namespace:'production',pod:id==='exec-1'?'旧会话 Pod':'新会话 Pod',shell:'/bin/sh',started_at:new Date().toISOString(),commands:[{command:'ls -la',executed_at:new Date().toISOString()}]}})});
  });
  await go('/kubernetes/exec-audit');await rows().first().getByRole('button',{name:'详情',exact:true}).click();await page.keyboard.press('Escape');await page.locator('.el-drawer').waitFor({state:'hidden'});
  await rows().nth(1).getByRole('button',{name:'详情',exact:true}).click();await page.getByText('新会话 Pod',{exact:true}).waitFor();await page.waitForTimeout(900);
  check('审计详情不被旧响应覆盖',await page.getByText('旧会话 Pod',{exact:true}).count()===0);
  await page.keyboard.press('Escape');await page.locator('.el-drawer').waitFor({state:'hidden'});mode='error';await rows().first().getByRole('button',{name:'详情',exact:true}).click();await page.locator('.el-drawer .query-feedback__error').waitFor();
  check('审计详情403独立提示',await page.locator('.el-drawer .empty-command').count()===0);await page.keyboard.press('Escape');await page.unroute('**/api/kubernetes/exec-sessions/*');
  await go('/kubernetes/access-grants');await page.getByRole('button',{name:'新增授权',exact:true}).click();const dialog=page.getByRole('dialog',{name:'新增 Kubernetes 访问授权',exact:true});
  await dialog.locator('.el-select').nth(0).click();await page.getByRole('option',{name:'陈明 · operator',exact:true}).click();
  await dialog.locator('.el-select').nth(1).click();await page.getByRole('option',{name:'生产华东集群',exact:true}).click();await settled();await dialog.getByRole('button',{name:'创建授权',exact:true}).click();
  await page.getByText('请选择 Namespace 或明确选择集群级授权',{exact:true}).waitFor();
  check('未选择范围不能创建授权',await page.evaluate(()=>!window.__uiRequests.some(r=>r.path==='/api/kubernetes/access-grants'&&r.method==='POST')));
  await dialog.locator('.el-select').nth(2).click();await page.getByRole('option',{name:'production',exact:true}).click();await dialog.getByRole('button',{name:'创建授权',exact:true}).click();
  await page.waitForFunction(()=>window.__uiRequests.some(r=>r.path==='/api/kubernetes/access-grants'&&r.method==='POST'));
  check('授权使用明确选择的Namespace',await page.evaluate(()=>JSON.parse(window.__uiRequests.find(r=>r.path==='/api/kubernetes/access-grants'&&r.method==='POST').body).namespace==='production'));
  await dialog.waitFor({state:'hidden'});await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'新增授权',exact:true}).click();const box=await dialog.boundingBox();
  check('手机授权表单在视口内',box.x>=0&&box.x+box.width<=391);
  await go('/operations/statistics');await page.locator('.base-chart canvas').nth(1).waitFor();check('运维趋势采用公共图表',await page.locator('.base-chart canvas').count()===2);
  await go('/operations/statistics','error');check('失败趋势显示未知',await page.locator('.base-chart canvas').count()===0&&await page.getByText('登录趋势读取失败',{exact:true}).count()>0);
  check('关键交互无脚本异常',errors.length===0);
 }catch(e){await page.screenshot({path:'output/playwright/ui-runtime-20261105/interaction-failure.png'});return {checks,errors,failure:e.message,url:page.url()}}
 return {checks,errors};
}
