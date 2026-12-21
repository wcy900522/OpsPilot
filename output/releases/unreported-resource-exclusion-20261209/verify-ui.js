async page => {
  const origin='http://129.211.221.190';
  const output='/work/my_cmdb/cloudcmdb/output/playwright/unreported-resource-exclusion-20261209';
  const user={id:1,username:'fixture',role:'admin',permissions:[]};
  const errors=[],requests=[];
  const states=['Running','Available','Stopped','Unknown','Normal','Error'];
  page.on('pageerror',e=>errors.push(e.message));
  await page.setViewportSize({width:1366,height:900});
  await page.addInitScript(user=>{sessionStorage.setItem('opspilot_token','fixture');sessionStorage.setItem('opspilot_user',JSON.stringify(user))},user);
  await page.route('**/api/**',route=>{
    const url=new URL(route.request().url());requests.push(url.pathname+url.search);
    let data=[];
    if(url.pathname.endsWith('/auth/me')) data=user;
    if(url.pathname.endsWith('/resources/filters')) data={cloud_types:[{value:'aliyun',label:'阿里云'}],resource_types:[{value:'ECS',label:'云服务器'}],statuses:states,regions:[{value:'cn-test',label:'测试地域'}]};
    if(['/api/resources','/api/cloud-resource-center/resources'].includes(url.pathname)){
      const rows=states.map((status,i)=>({id:i+1,account_id:1,account_name:'验收账号',instance_id:'fixture-'+i,instance_name:'测试资源 '+i,resource_type:'ECS',cloud_type:'aliyun',region:'cn-test',status}));
      const filtered=rows.filter(row=>(!url.searchParams.get('status')||url.searchParams.get('status')===row.status)&&(url.searchParams.get('operational_only')!=='true'||['Running','Available'].includes(row.status)));
      data={items:filtered,total:filtered.length,page:1,page_size:20};
    }
    if(url.pathname.endsWith('/dashboard/summary')) data={total_resources:6,running_resources:1,stopped_resources:1,account_count:1,region_count:1,resource_type_count:1};
    if(url.pathname.endsWith('/dashboard/types')) data=[{resource_type:'ECS',name:'云服务器',value:6}];
    if(url.pathname.endsWith('/product-catalog/versions')) data=[{provider:'aliyun'}];
    if(url.pathname.endsWith('/product-catalog')) data={items:[{provider:'aliyun',product_code:'ecs',name:'云服务器 ECS',category:'compute',resource_count:6,resource_type_count:1,collection_status:'supported'}],total:1,categories:[{code:'compute',name:'计算',count:1}],summary:{resource_types:1,supported_products:1},versions:[]};
    if(url.pathname.endsWith('/type-catalog')) data={items:[{account_id:1,cloud_type:'aliyun',native_type:'ECS',resource_type:'ECS',label:'云服务器',service:'ecs',source:'product_api',status:'observed',inventory_count:2,resource_count:2,message:'已查询'}],total:1,page:1,page_size:50};
    return route.fulfill({json:{code:0,data}});
  });
  const check=(v,m)=>{if(!v)throw new Error(m)};
  await page.goto(origin+'/cmdb/assets');
  await page.locator('.el-table__body .status-badge').first().waitFor();
  check(await page.locator('.el-table__body .status-badge').count()===6,'CMDB inventory missing');
  check(await page.getByText('未提供状态',{exact:true}).count()===0,'Hidden label in CMDB');
  const status=page.locator('.el-select').filter({has:page.getByText('状态',{exact:true})}).first();
  await status.click();
  check(await page.getByRole('option',{name:'未提供状态',exact:true}).count()===0,'Hidden status in filter');
  await page.getByRole('option',{name:'正常',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.el-table__body .status-badge').length===1);
  await page.getByRole('button',{name:'重置',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.el-table__body .status-badge').length===6);
  await page.screenshot({path:output+'/cmdb-assets.png'});
  await page.goto(origin+'/cloud-resource-center/product-catalog');
  await page.getByText('云服务器 ECS',{exact:true}).waitFor();
  check(requests.some(x=>x.includes('/product-catalog?')&&x.includes('only_with_resources=true')),'Product catalog default scope missing');
  check(await page.locator('.el-table__body tbody tr').count()===1,'Unexpected inventory products');
  await page.screenshot({path:output+'/products.png'});
  await page.goto(origin+'/cloud-resource-center/resources');
  await page.locator('.el-table__body .status-badge').first().waitFor();
  check(await page.locator('.el-table__body .status-badge').count()===2,'Operational scope changed');
  await page.getByRole('button',{name:'资源类型目录',exact:true}).click();
  const drawer=page.getByRole('dialog',{name:'资源类型与采集范围'});
  await drawer.getByText('云服务器',{exact:true}).waitFor();
  check(requests.some(x=>x.includes('/resources/type-catalog?')&&x.includes('only_with_resources=true')),'Type catalog scope missing');
  check(await drawer.locator('.el-table__body tbody tr').count()===1,'Unexpected inventory types');
  check(await page.getByText('未提供状态',{exact:true}).count()===0,'Hidden state shown');
  await page.screenshot({path:output+'/resource-types.png'});
  check(!errors.length,'Browser errors: '+errors.join(';'));
  return {browser_api_data:'synthetic',cmdb_hides_unreported:true,filter_hides_unreported:true,reset_verified:true,product_catalog_scope:true,type_catalog_scope:true,operational_scope_retained:true,errors};
}
