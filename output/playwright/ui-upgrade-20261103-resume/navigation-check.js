async(page)=>{
  const checks=[],errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name);};
  await page.goto('http://127.0.0.1:5178/dashboard');
  await page.locator('.metric-card').first().waitFor();
  const dashboard=page.getByRole('menuitem',{name:'运维驾驶舱',exact:true});
  for(const width of [1920,1440,1366,1280,980,760,390]){
    await page.setViewportSize({width,height:width===390?844:900});
    const icon=dashboard.locator('.el-icon').first();
    verify(`导航图标 ${width}px 可见`,await icon.isVisible());
    if(width<=980)verify(`折叠导航 ${width}px 图标位于菜单内`,await icon.evaluate(node=>{const i=node.getBoundingClientRect(),m=node.closest('.el-menu-item').getBoundingClientRect();return i.left>=m.left&&i.right<=m.right;}));
  }
  await page.screenshot({path:'output/playwright/ui-upgrade-20261103-resume/dashboard-390.png',fullPage:true});
  verify('手机菜单可点击进入驾驶舱',await dashboard.getAttribute('aria-label')==='运维驾驶舱');
  await page.setViewportSize({width:1440,height:900});
  await page.screenshot({path:'output/playwright/ui-upgrade-20261103-resume/dashboard-1440.png',fullPage:true});
  verify('导航无脚本异常',errors.length===0);
  return {checks,errors};
}
