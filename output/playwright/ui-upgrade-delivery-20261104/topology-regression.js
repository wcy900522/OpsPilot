async page => {
  const checks=[],errors=[];page.on('pageerror',e=>errors.push(e.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name)};
  try {
    await page.goto('http://127.0.0.1:5181/applications/topology');await page.locator('.topology-node').first().waitFor();
    for(const width of [1920,1440,1280,980,760,390]){
      await page.setViewportSize({width,height:900});
      const size=await page.evaluate(()=>({document:document.documentElement.scrollWidth,viewport:innerWidth,canvas:document.querySelector('.graph-canvas').scrollWidth,workspace:document.querySelector('.topology-workspace').clientWidth}));
      verify(`${width}px 拓扑滚动位于画布容器`,size.document===width);
      verify(`${width}px 拓扑画布限制高度`,await page.locator('.topology-workspace').evaluate(n=>n.clientHeight<=480));
      if([1440,390].includes(width))await page.screenshot({path:`output/playwright/ui-upgrade-delivery-20261104/topology-${width}.png`});
    }
    await page.setViewportSize({width:1440,height:900});
    const search=page.getByRole('textbox',{name:'搜索节点'});await search.fill('production-resource-name');
    verify('拓扑搜索只保留匹配节点',await page.locator('.topology-node').count()===1);
    verify('长节点名有完整标题',await page.locator('.topology-node').first().getAttribute('title')==='production-resource-name-with-a-very-long-identifier-001');
    await page.locator('.topology-node').first().click();await page.locator('.el-drawer').waitFor();verify('拓扑节点详情可打开',true);
    await page.keyboard.press('Escape');await page.locator('.el-drawer').waitFor({state:'hidden'});await search.fill('');
    await page.getByRole('button',{name:'全屏',exact:true}).click();verify('拓扑全屏可进入',await page.locator('.topology-page.fullscreen').count()===1);
    await page.getByRole('button',{name:'退出全屏',exact:true}).click();verify('拓扑全屏可退出',await page.locator('.topology-page.fullscreen').count()===0);
    verify('拓扑布局回归无脚本异常',errors.length===0);
  } catch(e) { return {checks,errors,failure:e.message,url:page.url()} }
  return {checks,errors};
}
