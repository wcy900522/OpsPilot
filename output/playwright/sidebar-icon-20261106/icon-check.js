async page=>{
 const checks=[],samples=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 const verify=(name,pass,detail)=>{checks.push({name,pass,detail});if(!pass)throw Error(name)};
 const row=page.locator('.sidebar .el-sub-menu[aria-label="平台管理"] > .el-sub-menu__title');
 async function probe(name){
  await row.scrollIntoViewIfNeeded();
  const sample=await row.evaluate(el=>{const icon=el.querySelector(':scope > .el-icon:not(.el-sub-menu__icon-arrow)'),svg=icon?.querySelector('svg'),path=svg?.querySelector('path');const css=node=>node?{w:node.getBoundingClientRect().width,h:node.getBoundingClientRect().height,display:getComputedStyle(node).display,visibility:getComputedStyle(node).visibility,opacity:getComputedStyle(node).opacity,color:getComputedStyle(node).color,fill:getComputedStyle(node).fill}:null;return {icon:css(icon),svg:css(svg),path:css(path),d:path?.getAttribute('d'),html:!svg?el.innerHTML:null}});
  samples.push({name,...sample});
  verify(name,!!sample.svg&&sample.svg.w>=16&&sample.svg.h>=16&&sample.path.w>10&&sample.path.h>10&&sample.svg.visibility==='visible'&&sample.svg.opacity!=='0'&&sample.path.fill!=='none',sample);
 }
 try{
 await page.goto('http://127.0.0.1:5187/cmdb/accounts');await row.waitFor();await page.waitForTimeout(280);await probe('初始加载');
 for(const path of ['/system/users','/system/roles','/system/permissions','/system/dictionaries','/system/audit-logs','/monitoring/settings','/log-center/settings','/cmdb/accounts']){
  await page.evaluate(path=>document.querySelector('#app').__vue_app__.config.globalProperties.$router.push(path),path);await page.waitForTimeout(280);await probe('切换'+path);
 }
 for(let i=0;i<12;i++){
  await page.getByRole('button',{name:'折叠导航',exact:true}).click();await page.waitForTimeout(260);await probe('折叠'+i);
  await row.hover();await page.waitForTimeout(350);await probe('折叠悬停'+i);
  await page.mouse.move(600,300);
  await page.getByRole('button',{name:'展开导航',exact:true}).click();await page.waitForTimeout(260);await probe('展开'+i);
 }
 for(let i=0;i<4;i++){
  await page.reload();await row.waitFor();await page.waitForTimeout(280);await probe('刷新'+i);
 }
 for(const height of [520,720,900]){
  await page.setViewportSize({width:1440,height});await page.waitForTimeout(260);await probe('窗口'+height);
 }
 await row.screenshot({path:'output/playwright/sidebar-icon-20261106/platform-icon.png'});
 verify('SVG路径始终一致',samples.every(s=>s.d===samples[0].d));
 verify('无脚本异常',errors.length===0,errors);
 }catch(e){return {checks,samples,errors,failure:e.message}}
 return {checks,samples,errors};
}
