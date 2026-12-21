async page=>{
 const checks=[],errors=[];page.on('pageerror',e=>errors.push(e.message));
 const check=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name)};
 const rows=()=>page.locator('.el-table__body-wrapper tbody tr');
 const settled=()=>page.waitForFunction(()=>[...document.querySelectorAll('.query-feedback')].every(n=>n.getAttribute('aria-busy')==='false'));
 const go=async(path,scenario='normal')=>{await page.goto('http://127.0.0.1:5184'+path+'?scenario='+scenario);await page.locator('.ui-workbench').waitFor();await settled()};
 const values=()=>page.locator('.finops-metric strong').allTextContents();
 try{
  await page.setViewportSize({width:1440,height:900});
  await go('/finops/business-costs');
  check('正常费用显示已读取金额',(await values())[0].includes('1,200.64'));
  await page.evaluate(()=>history.replaceState({},'',location.pathname+'?scenario=error'));await page.getByRole('button',{name:'刷新',exact:true}).click();await settled();
  check('费用失败显示未知而非零值',(await values()).every(v=>v.trim()==='—'));
  check('费用失败不宣称归属已完成',await page.getByText('费用归属读取失败',{exact:true}).count()===1&&await page.getByText('当前账期成本已完成责任归属',{exact:true}).count()===0);
  await page.evaluate(()=>history.replaceState({},'',location.pathname+'?scenario=normal'));await page.locator('.query-feedback__error').first().getByRole('button',{name:'重新读取',exact:true}).click();await settled();
  check('费用失败后可重试恢复',(await values())[0].includes('1,200.64'));
  await go('/finops/business-costs','empty');
  check('真实零费用保留零金额',(await values())[0].includes('0.00'));
  check('零费用覆盖率不适用',(await values())[2].trim()==='—');
  await go('/finops/business-costs','unmatched-error');
  check('队列失败保留成功费用结果',(await values())[0].includes('1,200.64'));
  check('队列失败数量为未知',(await page.getByRole('heading',{name:'待匹配资源账单',exact:true}).locator('xpath=ancestor::section[1]').textContent()).includes('— 条待处理'));
  await go('/finops/cost-analysis','matrix-error');
  check('厂商矩阵失败不掩盖费用总额',(await values())[0].includes('1,432.78'));
  await go('/finops/cost-analysis','analytics-error');
  check('费用分析失败指标为未知',(await values()).every(v=>v.trim()==='—'));
  check('费用分析失败保留厂商矩阵',await rows().count()>0);
  await go('/finops/cost-analysis');
  await page.locator('.header-filters .el-select').nth(1).click();await page.getByRole('option',{name:'USD 美元',exact:true}).click();
  await page.locator('.header-filters .el-select').nth(0).click();await page.getByRole('option',{name:'应付金额',exact:true}).click();
  await page.getByText('月费用',{exact:true}).click();
  await page.waitForFunction(()=>window.__uiRequests.some(r=>r.path==='/api/finops/cost-analytics/summary'&&r.params.currency==='USD'&&r.params.amount_basis==='payable'&&r.params.granularity==='month'));
  check('币种口径和粒度传给同一事实接口',true);await settled();
  await go('/applications/architecture','cost-error');
  check('应用成本失败不显示零金额',(await page.locator('.cost-summary strong').textContent()).trim()==='—');
  check('应用成本失败保留服务组件',(await page.locator('.architecture-metrics strong').first().textContent()).trim()==='1');
  await go('/applications/architecture','app-race');
  const choose=async name=>{await page.locator('.application-select').click();await page.getByRole('option',{name,exact:true}).click()};
  await choose('支付服务 (payment-service)');await settled();
  await choose('订单服务 (order-service)');await page.waitForTimeout(80);await choose('支付服务 (payment-service)');
  await page.getByText('应用 102 服务组件',{exact:true}).waitFor();await page.waitForTimeout(900);
  check('快速切换应用不被旧组件覆盖',await page.getByText('应用 101 服务组件',{exact:true}).count()===0);
  check('快速切换应用保留新成本',(await page.locator('.cost-summary strong').textContent()).includes('280.22'));
  await go('/cmdb/assets','stats-error');
  check('资产摘要失败保留资产列表',await rows().count()>0);
  check('资产摘要失败不显示健康零值',(await page.locator('.asset-kpi-card').first().textContent()).includes('—'));
  await go('/cmdb/assets');
  await page.route('**/api/cloud-resource-center/resources/*',route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({code:403,message:'模拟无详情权限',data:null})}));
  await rows().first().getByRole('button',{name:'详情',exact:true}).click();await page.locator('.el-drawer .query-feedback__error').waitFor();
  check('资产详情403在抽屉内提示',true);await page.keyboard.press('Escape');await page.unroute('**/api/cloud-resource-center/resources/*');
  await go('/cmdb/sync-tasks');
  check('同步成功率区分部分成功',(await page.locator('.metric-rail').textContent()).includes('33%'));
  await go('/finops/governance','error');await page.getByRole('tab',{name:'数据质量',exact:true}).click();
  check('质量读取失败显示未知',(await page.locator('.quality-grid strong').allTextContents()).every(v=>v.trim()==='—'));
  check('质量读取失败不画零进度',await page.locator('.quality-grid .el-progress').count()===0);
  for(const [path,button]of [['/cmdb/accounts','新增云账号'],['/applications/architecture','新增组件'],['/finops/governance','新增业务系统']]){
   await page.setViewportSize({width:390,height:844});await go(path);await page.getByRole('button',{name:button,exact:true}).click();const box=await page.locator('.el-dialog').last().boundingBox();check(path+' 手机表单完整可见',box.x>=0&&box.x+box.width<=391);
  }
  check('成本与资产交互无脚本异常',errors.length===0);
 }catch(e){await page.screenshot({path:'output/playwright/ui-assets-costs-20261105/interaction-failure.png'});return {checks,errors,failure:e.message,url:page.url()}}
 return {checks,errors};
}
