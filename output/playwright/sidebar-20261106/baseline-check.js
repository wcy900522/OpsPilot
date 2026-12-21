async page => {
  await page.goto('http://127.0.0.1:5186/cmdb/accounts');
  await page.locator('.account-card').first().waitFor();
  const group=page.locator('.sidebar .el-sub-menu[aria-label="容器平台"]');
  await group.locator(':scope > .el-sub-menu__title').click();
  for(const name of ['工作负载','网络','存储','配置中心']) {
    await group.locator(`.el-sub-menu[aria-label="${name}"] > .el-sub-menu__title`).click();
  }
  await page.waitForTimeout(350);
  await group.locator('[aria-label="工作负载"] > .el-sub-menu__title').scrollIntoViewIfNeeded();
  await page.locator('.sidebar').screenshot({path:'output/playwright/sidebar-20261106/before-expanded.png'});
  return {checks:[{name:'baseline captured',pass:true}],measurements:await group.locator('.el-menu-item[aria-label="Pod"]').evaluate(el=>({height:el.offsetHeight,font:getComputedStyle(el).fontSize,padding:getComputedStyle(el).paddingLeft,menuScroll:document.querySelector('.menu-container').scrollHeight}))};
}
