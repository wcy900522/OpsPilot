async page => {
  const checks=[], layouts=[], errors=[];
  page.on('pageerror', e=>errors.push(e.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name)};
  for(const [key,title] of [['platforms','CI 平台管理'],['pipelines','流水线管理'],['releases','发布管理'],['approvals','发布审批'],['history','发布历史'],['rollback','回滚中心'],['statistics','发布统计']]){
    await page.goto('http://127.0.0.1:5181/cicd/'+key);
    await page.getByRole('heading',{name:title,exact:true}).waitFor();
    await page.locator('.el-table__body-wrapper tbody tr').first().waitFor();
    for(const width of [1920,1440,1280,980,760,390]){
      await page.setViewportSize({width,height:width===390?844:900});
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
      const size=await page.evaluate(()=>({document:document.documentElement.scrollWidth,content:document.querySelector('.content').scrollWidth,client:document.querySelector('.content').clientWidth}));
      layouts.push({key,width,...size});
      verify(`${key} ${width}px 无横向溢出`,size.document<=width && size.content<=size.client+1);
      verify(`${key} ${width}px 保留内容留白`,await page.locator('.page-container').last().evaluate(n=>parseFloat(getComputedStyle(n).paddingLeft)>=12));
      if([1440,390].includes(width)) await page.screenshot({path:`output/playwright/ui-upgrade-delivery-20261104/${key}-${width}.png`});
    }
  }
  verify('布局无脚本异常',errors.length===0);
  return {checks,layouts,errors};
}
