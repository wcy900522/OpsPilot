async(page)=>{
  const checks=[],errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name);};
  await page.setViewportSize({width:1440,height:900});
  await page.goto('http://127.0.0.1:5178/cloud-resource-center/resources');
  await page.getByRole('heading',{name:'全部云资源',exact:true}).waitFor();
  await page.waitForFunction(()=>document.querySelector('.list-count strong')?.textContent==='43');
  verify('全部资源入口提供类型筛选',await page.locator('.list-filters .el-select').count()===3);
  await page.locator('.list-filters .el-select').nth(1).click();
  await page.getByRole('option',{name:'云盘',exact:true}).click();
  await page.getByRole('button',{name:'查询',exact:true}).click();
  await page.waitForFunction(()=>window.__uiRequests.some(r=>r.path.endsWith('/resources')&&r.params.resource_type==='DISK'));
  verify('全部资源入口可筛选云盘',await page.evaluate(()=>window.__uiRequests.filter(r=>r.path==='/api/cloud-resource-center/resources').at(-1).params.resource_type==='DISK'));
  await page.getByRole('button',{name:'重置',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('.list-surface')?.getAttribute('aria-busy')==='false');
  verify('重置恢复全部类型',await page.evaluate(()=>!window.__uiRequests.filter(r=>r.path==='/api/cloud-resource-center/resources').at(-1).params.resource_type));
  await page.setViewportSize({width:390,height:844});
  verify('全部资源入口手机无横向溢出',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.querySelector('.content').scrollWidth<=document.querySelector('.content').clientWidth));
  verify('全部资源入口无脚本异常',errors.length===0);
  return {checks,errors};
}
