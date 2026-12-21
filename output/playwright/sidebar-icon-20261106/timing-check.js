async page=>{
 const checks=[],traces=[];
 await page.goto('http://127.0.0.1:5187/cmdb/accounts');
 const row=page.locator('.sidebar .el-sub-menu[aria-label="平台管理"] > .el-sub-menu__title');
 await row.waitFor();await row.scrollIntoViewIfNeeded();
 const session=await page.context().newCDPSession(page);
 await session.send('Emulation.setCPUThrottlingRate',{rate:4});
 for(const path of ['/system/roles','/system/permissions','/kubernetes/workloads/pods','/cmdb/accounts']){
 const trace=await page.evaluate(async path=>{
  const nav=document.querySelector('.sidebar .el-sub-menu[aria-label="平台管理"]');
  const selector=':scope > .el-sub-menu__title > .el-icon:not(.el-sub-menu__icon-arrow) svg';
  const original=nav.querySelector(selector),start=performance.now();
  const changes=[],frames=[],longTasks=[];
  const read=()=>{const svg=nav.querySelector(selector);return {t:performance.now()-start,exists:!!svg,sameNode:svg===original,width:svg?.getBoundingClientRect().width,visibility:svg?getComputedStyle(svg).visibility:null}};
  const mutations=new MutationObserver(()=>changes.push(read()));mutations.observe(nav,{subtree:true,childList:true,attributes:true});
  const observer=new PerformanceObserver(list=>longTasks.push(...list.getEntries().map(e=>({start:e.startTime-start,duration:e.duration}))));observer.observe({type:'longtask'});
  let done=false;
  const sample=()=>{frames.push(read());if(!done)requestAnimationFrame(sample)};
  requestAnimationFrame(sample);
  await document.querySelector('#app').__vue_app__.config.globalProperties.$router.push(path);
  await new Promise(resolve=>setTimeout(resolve,700));done=true;mutations.disconnect();observer.disconnect();
  return {path,frames,changes,longTasks,duration:performance.now()-start};
 },path);
 traces.push(trace);checks.push({name:path+' 图标节点在切换各帧中保持存在',pass:trace.frames.length>0&&trace.frames.every(f=>f.exists&&f.sameNode&&f.width===18&&f.visibility==='visible')});
 }
 await session.send('Emulation.setCPUThrottlingRate',{rate:1});
 return {checks,traces,errors:[]};
}
