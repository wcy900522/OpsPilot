async(page)=>{
  const checks=[],errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name);};
  const paths=['/cloud-resource-center/tasks','/cloud-resource-center/operations','/cloud-resource-center/events','/cloud-resource-center/history','/cloud-resource-center/providers','/cloud-resource-center/tags','/cloud-resource-center/ecs','/applications','/applications/environments'];
  for(const path of paths){
    for(const scenario of ['error','forbidden','empty']){
      await page.goto(`http://127.0.0.1:5178${path}?scenario=${scenario}`);
      await page.locator('.list-surface').waitFor({timeout:15000});
      await page.waitForFunction(()=>document.querySelector('.list-surface')?.getAttribute('aria-busy')==='false',{timeout:15000});
      if(scenario==='empty'){
        verify(`${path} 真实空列表显示零`,await page.locator('.list-count strong').innerText()==='0');
        verify(`${path} 空列表不显示失败`,await page.locator('.query-error').count()===0);
      }else{
        verify(`${path} ${scenario} 不显示零结果`,await page.locator('.list-count strong').innerText()==='—');
        verify(`${path} ${scenario} 显示独立错误`,await page.locator('.query-error').isVisible());
        if(scenario==='forbidden')verify(`${path} 无权限解释`,await page.locator('.query-error').innerText().then(text=>text.includes('无权读取')));
        if(path==='/applications')verify(`应用 ${scenario} 不显示零指标`,await page.locator('.summary-value').allTextContents().then(values=>values.every(value=>value==='—')));
      }
    }
  }
  await page.goto('http://127.0.0.1:5178/applications/environments?scenario=options-error');
  await page.getByText('应用选项读取失败，环境列表仍可独立查看。').waitFor({timeout:15000});
  verify('环境选项失败不阻塞环境列表',await page.locator('.list-count strong').innerText()==='43');
  verify('选项失败时新增环境不可用',await page.getByRole('button',{name:'新增环境',exact:true}).isDisabled());
  await page.goto('http://127.0.0.1:5178/cloud-resource-center/ecs?scenario=options-error');
  await page.getByText('云厂商与类型选项读取失败，可刷新后重试。').waitFor({timeout:15000});
  verify('资源选项失败不阻塞资源列表',await page.locator('.list-count strong').innerText()==='43');
  await page.goto('http://127.0.0.1:5178/cloud-resource-center/providers');
  await page.getByText('未检查',{exact:true}).waitFor({timeout:15000});
  verify('无检查快照不标记健康',await page.getByText('未检查',{exact:true}).isVisible());
  verify('无账号保持独立状态',await page.getByText('未配置账号',{exact:true}).isVisible());
  await page.goto('http://127.0.0.1:5178/cloud-resource-center/tags');
  await page.getByText('retry-count',{exact:true}).waitFor({timeout:15000});
  verify('零值标签保留原始值',await page.locator('.el-table__body-wrapper tr').filter({has:page.getByText('retry-count',{exact:true})}).innerText().then(text=>text.includes('0')&&!text.includes('全部值')));
  verify('所有状态场景无脚本异常',errors.length===0);
  return {checks,errors};
}
