async page => {
  const checks=[],errors=[];page.on('pageerror',e=>errors.push(e.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name)};
  try {
  await page.setViewportSize({width:1440,height:900});
  for(const key of ['platforms','pipelines','releases','approvals','history','rollback','statistics']){
    for(const scenario of ['empty','error','forbidden']){
      await page.goto(`http://127.0.0.1:5181/cicd/${key}?scenario=${scenario}`);
      if(scenario==='empty'){
        await page.getByText(/暂无|尚未配置|没有匹配/).first().waitFor();
        verify(`${key} 空态无记录`,await page.locator('.el-table__body-wrapper tbody tr').count()===0);
        if(key==='statistics')verify('零发布成功率不适用',await page.locator('.metric-value').nth(1).textContent()==='—');
      }else{
        await page.getByRole('alert').filter({hasText:scenario==='forbidden'?'无权':'失败'}).first().waitFor();
        verify(`${key} ${scenario} 明确错误`,await page.getByRole('alert').count()>0);
        verify(`${key} ${scenario} 不显示旧记录`,await page.locator('.el-table__body-wrapper tbody tr').count()===0);
        if(key==='statistics'){
          verify(`${scenario} 指标未知`,(await page.locator('.metric-value').allTextContents()).every(v=>v==='—'));
          verify(`${scenario} 隐藏旧曲线`,await page.locator('.base-chart-empty').count()===2);
        }
      }
    }
  }
  for(const key of ['pipelines','releases','history','rollback']){
    await page.goto(`http://127.0.0.1:5181/cicd/${key}?scenario=options-error`);
    await page.getByRole('alert').first().waitFor();
    await page.locator('.el-table__body-wrapper tbody tr').first().waitFor();
    verify(`${key} 选项失败保留独立主列表`,await page.locator('.el-table__body-wrapper tbody tr').count()>0);
  }
  for(const [scenario,unknownIndex,validIndex] of [['candidates-error',0,1],['rollbacks-error',1,0]]){
    await page.goto(`http://127.0.0.1:5181/cicd/rollback?scenario=${scenario}`);
    await page.getByRole('alert').first().waitFor();
    verify(`${scenario} 失败面板未知`,await page.locator('.summary-value').nth(unknownIndex).textContent()==='—');
    verify(`${scenario} 另一面板正常`,await page.locator('.summary-value').nth(validIndex).textContent()!=='—');
  }
  verify('状态场景无脚本异常',errors.length===0); } catch(e) { return {checks,errors,failure:e.message,url:page.url()} }
  return {checks,errors};
}
