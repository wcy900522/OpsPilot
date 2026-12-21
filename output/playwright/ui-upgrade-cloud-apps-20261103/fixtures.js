async(page)=>{
  await page.unroute('**/api/**');
  const user={id:9001,username:'ui-review',role:'admin',permissions:[],must_change_password:false};
  await page.evaluate(user=>{sessionStorage.setItem('opspilot_token','ui-fixture-only');sessionStorage.setItem('opspilot_user',JSON.stringify(user));localStorage.setItem('ich-ui-motion','reduced');window.__uiRequests=[];},user);
  await page.addInitScript(()=>{window.__uiRequests=[];});
  const time=new Date().toISOString();
  const apps=Array.from({length:37},(_,i)=>({id:i+101,name:i===0?'订单服务':i===1?'支付服务':`应用服务 ${i+1}`,code:i===0?'order-service':i===1?'payment-service':`service-${i+1}`,business_line:'交易业务',business_system_id:1,department:'产品研发',owner_id:8,owner_name:'陈明',level:'core',status:i%6===0?'inactive':'active',environment_count:3,resource_count:12+i,created_at:time,updated_at:time,description:'UI 验收夹具，非生产业务数据',access_url:'',tags:{name_patterns:['order*']}}));
  const paginate=(items,params)=>{const page=Number(params.page||1),size=Number(params.page_size||20);return {items:items.slice((page-1)*size,page*size),total:items.length};};
  await page.route('**/api/**',async route=>{
    const context=await page.evaluate(raw=>{const url=new URL(raw);return {path:url.pathname,params:Object.fromEntries(url.searchParams),scenario:new URL(location.href).searchParams.get('scenario')||'normal'};},route.request().url());
    const {path:p,params,scenario}=context;
    if(!p.startsWith('/api/'))return route.continue();
    const method=route.request().method();
    await page.evaluate(item=>window.__uiRequests.push(item),{path:p,params,method});
    const send=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify({code:status===200?0:status,message:status===200?'ok':'界面验收：模拟读取失败',data})});
    if(p==='/api/auth/me')return send(user);
    if(scenario==='error'||scenario==='forbidden')return send(null,scenario==='forbidden'?403:503);
    if(scenario==='options-error'&&(p==='/api/resources/filters'||p==='/api/applications'))return send(null,503);
    if(params.keyword==='slow')await page.waitForTimeout(900);
    if(params.keyword==='fast')await page.waitForTimeout(40);
    if(method!=='GET')return send(p.includes('/retry')?{id:99,task_no:'TASK-RETRY-99',status:'queued'}:p.endsWith('/providers/check')?{items:[{status:'healthy'}]}:p.endsWith('/regions/refresh')?{aliyun:{regions:[{}]}}:{id:999,status:'queued'});
    if(p==='/api/resources/filters')return send({cloud_types:[{value:'aliyun',label:'阿里云'},{value:'tencent',label:'腾讯云'}],resource_types:[{value:'ECS',label:'云服务器'},{value:'DISK',label:'云盘'}],statuses:['Running','Stopped'],regions:[]});
    if(p==='/api/finops/business-systems')return send([{id:1,name:'交易中台'}]);
    if(p==='/api/applications'){
      let items=apps.filter(item=>(!params.status||item.status===params.status)&&(!params.keyword||['slow','fast'].includes(params.keyword)||`${item.name} ${item.code}`.includes(params.keyword)));
      if(params.keyword==='slow')items=[{...apps[0],name:'旧查询结果'}];
      if(params.keyword==='fast')items=[{...apps[1],name:'最新查询结果'}];
      return send(paginate(scenario==='empty'?[]:items,params));
    }
    if(p==='/api/applications/environments'){
      let items=Array.from({length:43},(_,i)=>({id:501+i,name:i===0?'生产环境':`测试环境 ${i}`,application_id:101,application_name:'订单服务',env_type:i===0?'prod':'test',status:'active',resource_count:i+2,description:'现有环境与资源绑定',updated_at:time}));
      if(params.application_id)items=items.map(item=>({...item,application_id:Number(params.application_id),application_name:Number(params.application_id)===102?'支付服务':'订单服务'}));
      if(params.keyword)items=items.filter(item=>item.name.includes(params.keyword));
      if(params.env_type)items=items.filter(item=>item.env_type===params.env_type);
      return send(paginate(scenario==='empty'?[]:items,params));
    }
    if(/^\/api\/applications\/\d+\//.test(p)){
      const id=Number(p.split('/')[3]);
      if(scenario==='detail-race')await page.waitForTimeout(id===101?800:40);
      if(scenario==='detail-error'&&(p.endsWith('/cost-overview')||p.endsWith('/efficiency')))return send(null,403);
      if(p.endsWith('/cost-overview'))return send({total:id===101?1234.56:5678.90,currency:'CNY',resource_count:3,items:[{resource_name:`应用 ${id} 的资源`,product_name:'云服务器',amount:id===101?1234.56:5678.90}]});
      if(p.endsWith('/resource-reconciliation'))return send({items:[{resource_type:'ECS',expected:3,actual:3,state:'matched'}]});
      if(p.endsWith('/efficiency'))return send([{name:`resource-${id}`,type:'低利用率',evidence:'真实采样口径的验收示例'}]);
      if(p.endsWith('/recommendations'))return send([{title:`应用 ${id} 优化建议`,estimated_monthly_saving:58.4,status:'open'}]);
    }
    if(p==='/api/cloud-resource-center/providers')return send(scenario==='empty'?[]:[{provider_type:'aliyun',name:'阿里云',account_count:3,resource_count:146,region_count:8,status:'active',health_message:'最近连接检查正常',last_checked_at:time},{provider_type:'tencent',name:'腾讯云',account_count:1,resource_count:38,region_count:4,status:'available',health_message:null,last_checked_at:null},{provider_type:'huawei',name:'华为云',account_count:0,resource_count:0,region_count:0,status:'available',last_checked_at:null}]);
    if(p==='/api/cloud-resource-center/tags')return send(scenario==='empty'?[]:[{key:'environment',value:'production',count:127},{key:'owner',value:'platform-team',count:85},{key:'cost-center',value:'operations',count:63},{key:'retry-count',value:0,count:4}]);
    if(p==='/api/cloud-resource-center/resources'){
      const type=params.resource_type||'ECS';
      let items=Array.from({length:43},(_,i)=>({id:i+1,instance_name:`production-${type.toLowerCase()}-${String(i+1).padStart(2,'0')}`,instance_id:`i-review-${i+1}`,resource_type:type,cloud_type:'aliyun',region:'cn-hangzhou',status:i%3===0?'Stopped':'Running',drift_status:i%5===0?'drifted':'matched',private_ip:'10.0.1.12',public_ip:'192.0.2.10',sync_time:time,resource_summary:{size_gb:120,category:'SSD',image_type:'自定义镜像'}}));
      if(params.keyword)items=items.filter(item=>item.instance_name.includes(params.keyword));
      return send(paginate(scenario==='empty'?[]:items,params));
    }
    if(/^\/api\/cloud-resource-center\/resources\/\d+$/.test(p)){
      if(scenario==='detail-error')return send(null,503);
      return send({id:1,instance_name:'production-ecs-01',instance_id:'i-review-1',cloud_type:'aliyun',resource_type:'ECS',region:'cn-hangzhou',private_ip:'10.0.1.12',public_ip:'192.0.2.10',raw_data:{message:'资源原始数据',nested:{owner:'platform-team'}}});
    }
    if(p==='/api/cloud-resource-center/drift')return send({scanned:2,drifted:1,matched:1,unavailable:0,observed_at:time,items:[{instance_id:'i-review-1',resource_type:'ECS',status:'drifted',drift_count:2,details:{size:{before:2,after:4}}}]});
    if(p==='/api/cloud-resource-center/tasks'){
      let items=Array.from({length:43},(_,i)=>({id:i+1,task_no:`TASK-20261103-${String(i+1).padStart(4,'0')}`,action:i%2?'start':'restart',status:['failed','success','running','queued'][i%4],resource_id:i+1,cloud_type:'aliyun',resource_type:'ECS',region:'cn-hangzhou',duration_ms:i===0?0:125+i*83,error_message:i%4===0?'连接超时；请核对目标资源与云账号配置。'.repeat(8):null,created_at:time,ended_at:time}));
      if(params.status)items=items.filter(item=>item.status===params.status);
      if(params.action)items=items.filter(item=>item.action===params.action);
      return send(paginate(scenario==='empty'?[]:items,params));
    }
    if(p==='/api/cloud-resource-center/operations')return send(paginate(scenario==='empty'?[]:Array.from({length:43},(_,i)=>({id:i+1,operation:'restart',status:i%3?'success':'failed',resource_id:i+1,cloud_type:'aliyun',region:'cn-hangzhou',request_id:`request-ui-${i+1}`,duration_ms:0,error_message:i%3?null:'请求超时',created_at:time})).filter(item=>!params.status||item.status===params.status),params));
    if(p==='/api/cloud-resource-center/history')return send(paginate(scenario==='empty'?[]:Array.from({length:43},(_,i)=>({id:i+1,resource_id:i+1,event_type:'configuration.changed',operator_id:8,created_at:time,before_data:{cpu:2,memory:4},after_data:{cpu:4,memory:8}})).filter(item=>!params.resource_id||item.resource_id===Number(params.resource_id)),params));
    if(p==='/api/cloud-resource-center/events')return send(paginate(scenario==='empty'?[]:Array.from({length:43},(_,i)=>({id:`event-${i+1}`,source:i%2?'resource_change':'monitoring',title:i%2?'资源配置已更新':'生产实例连接异常',summary:'用于验证事件摘要和级别的界面夹具'.repeat(8),event_type:'monitor.alert',severity:i%2?'info':'critical',status:i%2?null:'active',created_at:time})).filter(item=>(!params.source||item.source===params.source)&&(!params.severity||item.severity===params.severity)),params));
    return send({items:[],total:0});
  });
  await page.goto('http://127.0.0.1:5178/cloud-resource-center/tasks');
  await page.getByRole('heading',{name:'异步任务中心',exact:true}).waitFor();
  await page.locator('.list-count strong').filter({hasText:'43'}).waitFor();
  return {fixtureReady:true,productionData:false};
}
