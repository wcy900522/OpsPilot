async(page)=>{
  const checks=[],layouts=[],errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name);};
  const pages=[['tasks','/cloud-resource-center/tasks','异步任务中心'],['operations','/cloud-resource-center/operations','操作记录'],['events','/cloud-resource-center/events','运营事件流'],['history','/cloud-resource-center/history','资源变更历史'],['providers','/cloud-resource-center/providers','云适配器'],['tags','/cloud-resource-center/tags','标签管理'],['ecs','/cloud-resource-center/ecs','ECS / CVM'],['applications','/applications','应用管理'],['environments','/applications/environments','环境管理']];
  for(const [key,path,title] of pages){
    await page.setViewportSize({width:1440,height:900});
    await page.goto('http://127.0.0.1:5178'+path);
    await page.getByRole('heading',{name:title,exact:true}).waitFor({timeout:15000});
    await page.waitForFunction(()=>document.querySelector('.list-surface')?.getAttribute('aria-busy')==='false'&&document.querySelector('.list-count strong')?.textContent!=='—',{timeout:15000});
    for(const width of [1440,1280,980,760,390]){
      await page.setViewportSize({width,height:width===390?844:900});
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
      const sizes=await page.evaluate(()=>({viewport:innerWidth,document:document.documentElement.scrollWidth,content:document.querySelector('.content').scrollWidth,client:document.querySelector('.content').clientWidth}));
      layouts.push({page:key,width,...sizes});
      verify(`${key} ${width}px 无页面横向溢出`,sizes.document<=width&&sizes.content<=sizes.client+1);
      verify(`${key} ${width}px 保留内容留白`,await page.locator('.list-workbench').evaluate(node=>parseFloat(getComputedStyle(node).paddingLeft)>=12));
      verify(`${key} ${width}px 过滤控件位于筛选区域`,await page.locator('.list-filters').evaluate(node=>{const box=node.getBoundingClientRect();return [...node.children].every(child=>{const c=child.getBoundingClientRect();return c.left>=box.left-1&&c.right<=box.right+1;});}));
      if([1440,390].includes(width))await page.screenshot({path:`output/playwright/ui-upgrade-cloud-apps-20261103/${key}-${width}.png`});
    }
  }
  await page.setViewportSize({width:1440,height:900});
  for(const [path,type] of [['rds','RDS'],['redis','REDIS'],['oss','OSS'],['lb','LB'],['vpc','VPC'],['eip','EIP'],['dns','DNS'],['kubernetes','K8S'],['security-groups','SECURITY_GROUP'],['disks','DISK'],['snapshots','SNAPSHOT'],['images','IMAGE']]){
    await page.goto('http://127.0.0.1:5178/cloud-resource-center/'+path);
    await page.locator('.el-table__body-wrapper tbody tr').first().waitFor({timeout:15000});
    const requests=await page.evaluate(()=>window.__uiRequests.filter(r=>r.path==='/api/cloud-resource-center/resources'));
    verify(`${path} 保留固定资源类型`,requests.at(-1)?.params.resource_type===type);
  }
  verify('所有布局页面无脚本异常',errors.length===0);
  return {checks,layouts,errors};
}
