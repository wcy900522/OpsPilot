async (page) => {
  const checks=[], layouts=[], errors=[];
  page.on('pageerror', error=>errors.push(error.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name);};
  const pages=[['dashboard','/dashboard','运维驾驶舱'],['cmdb','/cmdb/resources','资源列表'],['finops','/finops/overview','成本总览'],['kubernetes','/kubernetes/overview','容器平台态势']];
  await page.emulateMedia({reducedMotion:'no-preference'});
  for(const [key,path,title] of pages){
    await page.setViewportSize({width:1440,height:900});
    await page.goto(`http://127.0.0.1:5178${path}`);
    await page.getByRole('heading',{name:title,exact:true}).waitFor();
    if(key==='dashboard')await page.locator('.metric-card').first().waitFor();
    if(key==='finops')await page.locator('.finops-metric strong').first().waitFor();
    if(key==='cmdb')await page.getByRole('button',{name:'查看资源 production-api-01'}).waitFor();
    if(key==='kubernetes')await page.getByRole('button').filter({has:page.getByText('生产集群 · 华东',{exact:true})}).first().waitFor();
    for(const width of [1920,1440,1366,1280,980,760,390]){
      await page.setViewportSize({width,height:width===390?844:900});
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
      const sizes=await page.evaluate(()=>({viewport:innerWidth,document:document.documentElement.scrollWidth,body:document.body.scrollWidth,content:document.querySelector('.content').scrollWidth,contentClient:document.querySelector('.content').clientWidth}));
      layouts.push({page:key,width,...sizes});
      verify(`${key} ${width}px 无页面横向溢出`,sizes.document<=width && sizes.body<=width && sizes.content<=sizes.contentClient+1);
      if(key==='dashboard')verify(`八项指标 ${width}px 无数字裁切`,await page.locator('.metric-copy strong').evaluateAll(nodes=>nodes.every(node=>node.scrollWidth<=node.clientWidth+1)));
      if(key==='finops')verify(`FinOps金额 ${width}px 无裁切`,await page.locator('.finops-metric strong').evaluateAll(nodes=>nodes.every(node=>node.scrollWidth<=node.clientWidth+1)));
      if([1440,390].includes(width))await page.screenshot({path:`output/playwright/ui-upgrade-20261103-resume/${key}-${width}.png`,fullPage:true});
    }
  }
  verify('四个核心页面无脚本异常',errors.length===0);
  return {checks,layouts,errors};
}
