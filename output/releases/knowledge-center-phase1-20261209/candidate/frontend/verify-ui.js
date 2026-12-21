async page => {
  const origin = 'http://127.0.0.1:4178';
  const output = '/work/my_cmdb/cloudcmdb/output/playwright/resource-status-visible-20261208';
  const user = {id:1,username:'fixture',role:'admin',permissions:[]};
  const requests=[], errors=[];
  let empty=false;
  page.on('pageerror',error=>errors.push(error.message));
  await page.setViewportSize({width:1366,height:768});
  await page.addInitScript(user=>{sessionStorage.setItem('opspilot_token','fixture');sessionStorage.setItem('opspilot_user',JSON.stringify(user))},user);
  const resources=[
    {id:1,instance_name:'运行中实例',instance_id:'running-1',resource_type:'ECS',status:'Running'},
    {id:2,instance_name:'可用资源',instance_id:'available-2',resource_type:'EIP',status:'Available'},
    {id:3,instance_name:'运行中实例二',instance_id:'running-3',resource_type:'ECS',status:'Running'},
    {id:4,instance_name:'不应显示的资源',instance_id:'unreported-4',resource_type:'DNS',status:'Unreported'},
  ];
  await page.route('**/api/**',route=>{
    const u=new URL(route.request().url()); requests.push(u.pathname+u.search);
    let data=[];
    if(u.pathname.endsWith('/auth/me')) data=user;
    if(u.pathname.endsWith('/resources/filters')) data={cloud_types:[],resource_types:[],statuses:['Running','Available','Unreported'],regions:[]};
    if(u.pathname.endsWith('/cloud-resource-center/overview')) {
      if(u.searchParams.get('operational_only')!=='true')throw new Error('Overview missing visibility scope');
      data={total_resources:empty?0:3,new_resources_24h:0,active_accounts:empty?0:1,running_resources:empty?0:2,
        stopped_resources:0,abnormal_resources:0,missing_resources:0,untagged_resources:0,snapshots:0,images:0,drifted_resources:0,
        by_cloud:empty?[]:[{name:'aliyun',value:3}],by_type:empty?[]:[{name:'ECS',value:2},{name:'EIP',value:1}],
        by_region:empty?[]:[{name:'cn-test',value:3}],by_status:empty?[]:[{name:'Running',value:2},{name:'Available',value:1}]};
    }
    if(u.pathname.endsWith('/cloud-resource-center/resources')){
      if(u.searchParams.get('operational_only')!=='true')throw new Error('List missing visibility scope');
      const items=empty?[]:resources.filter(row=>['Running','Available'].includes(row.status)&&(!u.searchParams.get('status')||row.status===u.searchParams.get('status')));
      data={total:items.length,items};
    }
    return route.fulfill({json:{code:0,data}});
  });
  const check=async(value,message)=>{if(!value)throw new Error(message)};
  await page.goto(origin+'/cloud-resource-center/overview');
  await page.locator('.status-row').first().waitFor();
  await check(await page.locator('.status-row').count()===2,'Expected two lifecycle states');
  await check(await page.locator('.status-row .is-success').count()===2,'Lifecycle states should be green');
  await check((await page.locator('.status-name').allTextContents()).sort().join(',')==='可用,运行中','Unexpected state labels');
  await check(await page.getByText(/Unreported|未提供状态|未提供运行状态|异常资源|停机资源|失联资源/).count()===0,'Excluded state still visible');
  await page.locator('.status-panel').screenshot({path:output+'/preview-states.png'});
  await page.locator('.status-row').filter({hasText:'可用'}).click();
  await page.locator('.el-table__body .status-badge').first().waitFor();
  await check(await page.locator('.el-table__body .status-badge').count()===1,'Available drilldown count');
  await check((await page.locator('.el-table__body .status-badge').allTextContents()).every(text=>text.trim()==='可用'),'Available drilldown state');
  await page.getByRole('button',{name:'重置',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.el-table__body .status-badge').length===3);
  await check(!(await page.locator('body').innerText()).includes('未提供状态'),'Unreported shown after reset');
  await page.locator('.el-select').filter({has:page.getByRole('combobox',{name:'云资源状态'})}).click();
  await check((await page.getByRole('option').allTextContents()).map(x=>x.trim()).sort().join(',')==='可用,运行中','Status selector allows hidden states');
  await page.getByRole('option',{name:'运行中',exact:true}).click();
  await page.getByRole('button',{name:'查询',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.el-table__body .status-badge').length===2);
  await page.screenshot({path:output+'/preview-list.png'});
  await page.goto(origin+'/cloud-resource-center/resources?status=Unreported');
  await page.waitForFunction(()=>document.querySelectorAll('.el-table__body .status-badge').length===3);
  await check(!new URL(origin+requests.filter(x=>x.includes('/cloud-resource-center/resources?')).at(-1)).searchParams.has('status'),'Old hidden-state link overrides visibility');
  await page.setViewportSize({width:390,height:844});
  await page.goto(origin+'/cloud-resource-center/overview');
  await page.locator('.status-row').first().waitFor();
  await check(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),'Mobile overflow');
  await page.locator('.status-panel').screenshot({path:output+'/preview-mobile-states.png'});
  empty=true;
  await page.getByRole('button',{name:'刷新数据',exact:true}).click();
  await page.locator('.status-panel .el-empty').waitFor();
  await check(await page.locator('.status-row').count()===0,'Empty scope retains lifecycle rows');
  await page.goto(origin+'/cloud-resource-center/resources');
  await page.getByText('当前范围内暂无运行中或可用的资源',{exact:true}).waitFor();
  await check(!errors.length,'Browser errors: '+errors.join(';'));
  return {browser_api_data:'synthetic',operational_only_default:true,no_unreported_ui:true,status_filter_labels:true,drilldown_and_reset:true,old_link_scoped:true,empty_scope:true,mobile_width:390,errors};
}
