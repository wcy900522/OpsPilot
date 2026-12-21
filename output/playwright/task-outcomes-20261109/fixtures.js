async (page) => {
  await page.unroute('**/api/**');
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const now=new Date().toISOString(),expires=new Date(Date.now()+180000).toISOString();
  const user={id:1,username:'ui-review',role:'admin',permissions:[],must_change_password:false};
  await page.addInitScript(user=>{sessionStorage.setItem('opspilot_token','ui-fixture-only');sessionStorage.setItem('opspilot_user',JSON.stringify(user))},user);
  const summary={observed_at:now,window_hours:24,alerts:{active:12,critical:2},cloud_sync:{failed:1},cloud_operations:{backlog:8,failed:1},automation:{failed:1},delivery:{failed:1,rollback:1},kubernetes:{configured:6,unhealthy:0,status:'healthy'},monitoring:{configured:3,healthy:3,status:'healthy'}};
  const taskSeries=[['successful_executions','成功执行','success'],['successful_syncs','成功同步','info'],['failed_tasks','失败任务','danger']].map(([key,label,tone],i)=>({key,label,tone,points:Array.from({length:24},(_,n)=>({bucket:new Date(Date.now()-(23-n)*3600000).toISOString(),value:i===2?0:Math.round(6+5*Math.sin(n*.52+i)+n*.7)}))}));
  const success=taskSeries.slice(0,2).reduce((sum,s)=>sum+s.points.reduce((a,b)=>a+b.value,0),0);
  const activity={observed_at:now,expires_at:expires,window_start:taskSeries[0].points[0].bucket,window_end:now,completeness:'complete',unclassified:0,success,failed:0,success_rate:100,series:taskSeries};
  const events=Array.from({length:14},(_,i)=>({source_type:['alert','cloud_sync','automation','delivery','kubernetes'][i%5],source_id:i,title:['生产数据库连接告警','华东云账号资源同步完成','生产主机巡检任务完成','订单服务发布完成','容器事件已恢复'][i%5],summary:'界面验证夹具 · 非生产数据',status:i%5===0?'firing':'success',severity:i%5===0?'critical':'info',occurred_at:now,route:'/monitoring/alerts'}));
  const resource={id:1,cloud_type:'aliyun',resource_type:'ECS',instance_name:'production-api-01',instance_id:'i-ui-review',status:'Running',public_ip:'192.0.2.10',private_ip:'10.8.2.16',region:'cn-hangzhou',account_name:'生产资源账号',sync_time:now,tags:{Environment:'production'}};
  const finops={observed_at:now,billing_cycle:'2026-11',total:186245.37,allocated:169127.18,unallocated:17118.19,allocation_coverage:90.8,budget_total:200000,budget_variance:-13754.63,month_end_forecast:198820,forecast_basis_days:3,month_over_month:8.4,estimated_saving:12384.2,verified_saving:3200,recommendation_progress:42,overdue_recommendation_count:2,budget_warning_count:1,budget_alerts:[{budget_id:1,scope_name:'订单服务',actual:62000,budget:65000,ratio:.95,status:'warning'}],recommendations:{open:5,approved:2},top_business_systems:[{business_system:'订单服务',amount:62000}],by_cloud:[{cloud_type:'aliyun',amount:136000},{cloud_type:'tencent',amount:50245.37}],by_environment:[{environment:'生产',amount:169000},{environment:'测试',amount:17245.37}]};
  const fleet={observed_at:now,health:{total:2,healthy:1,unavailable:1,disabled:0},totals:{nodes:12,namespaces:18,pods:146},items:[{cluster_id:1,name:'生产集群 · 华东',provider:'aliyun',version:'v1.31.6',health:'healthy',observed_at:now,counts:{nodes:12,namespaces:18,pods:146,deployments:32,statefulsets:4,daemonsets:6,services:38,ingresses:9,persistentvolumeclaims:18},access_scope:{all_namespaces:true}},{cluster_id:2,name:'测试集群',health:'unavailable',counts:{},observed_at:now,error:'连接超时'}]};
  await page.route('**/api/**',async route=>{
    const {p,scenario}=await page.evaluate(raw=>({p:new URL(raw).pathname,scenario:new URL(location.href).searchParams.get('scenario') || 'normal'}),route.request().url());
    if(!p.startsWith('/api/')) return route.continue();
    
    let data=[];
    if(p.endsWith('/auth/me'))data=user;
    else if(p.endsWith('/operations-summary'))data=summary;
    else if(p.endsWith('/task-activity'))data=activity;
    else if(p.endsWith('/activity-feed'))data={items:events,observed_at:now};
    else if(p.endsWith('/service-health'))data={observed_at:now,items:[['cloud_sync','多云同步'],['monitoring','监控接入'],['kubernetes','Kubernetes'],['delivery','交付平台'],['automation','自动化']].map(([key,name],i)=>({key,name,status:i===4?'degraded':'healthy',detail:i===4?'调度队列延迟':'接入连接可用',observed_at:now,expires_at:expires,freshness:'fresh',source:'ui_fixture',route:'/dashboard'}))};
    else if(p.endsWith('/governance-summary'))data={available:true,budget_warning_count:2,cost_anomaly_count:1,optimization_count:5,observed_at:now};
    else if(p.endsWith('/signal-trends'))data={observed_at:now,series:[{key:'critical_alerts',label:'严重告警',tone:'danger',points:taskSeries[0].points.map((p,i)=>({...p,value:i%7}))}]};
    else if(p.endsWith('/resources/filters'))data={cloud_types:[{value:'aliyun',label:'阿里云'}],resource_types:[{value:'ECS',label:'云服务器'}],statuses:['Running','Stopped'],regions:[]};
    else if(p.endsWith('/cloud-resource-center/resources'))data={items:[resource],total:1};
    else if(p.endsWith('/cloud-resource-center/resources/1'))data=resource;
    else if(p.endsWith('/executive-summary'))data=finops;
    else if(p.endsWith('/cost-analytics/summary'))data={trend:Array.from({length:12},(_,i)=>({bucket:`${i<10?'2025':'2026'}-${String(i%12+1).padStart(2,'0')}`,amount:110000+i*6200}))};
    else if(p.endsWith('/cost-flow'))data={nodes:[{name:'阿里云'},{name:'计算'},{name:'订单服务'}],links:[{source:'阿里云',target:'计算',value:62000},{source:'计算',target:'订单服务',value:62000}]};
    else if(p.endsWith('/kubernetes/overview'))data=fleet;
    else if(p.endsWith('/applications'))data={items:[]};
    if (scenario === 'all-error' || scenario === 'events-error' && p.endsWith('/activity-feed') || scenario === 'task-error' && p.endsWith('/task-activity') || scenario === 'signal-error' && p.endsWith('/signal-trends')) {
      return route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({code:503,message:'界面验收：模拟采集失败'})});
    }
    data=JSON.parse(JSON.stringify(data));
    if(data && !Array.isArray(data) && 'observed_at' in data)data.observed_at=new Date().toISOString();
    if(data && !Array.isArray(data) && 'expires_at' in data)data.expires_at=new Date(Date.now()+180000).toISOString();
    if(p.endsWith('/service-health'))data.items.forEach(item=>{item.observed_at=new Date().toISOString();item.expires_at=new Date(Date.now()+180000).toISOString();});
    if(p.endsWith('/task-activity')) {
      if(['zero','partial'].includes(scenario)) {
        data.series.forEach(s=>s.points.forEach(point=>point.value=0));
        data.success=0;data.failed=0;data.success_rate=null;
      }
      if(scenario==='partial'){data.completeness='partial';data.unclassified=3;data.success_rate=100;}
      if(scenario==='mixed'){data.series[2].points[23].value=3;data.failed=3;data.success_rate=Math.round(data.success/(data.success+3)*1000)/10;}
      if(scenario==='stale')data.expires_at=new Date(Date.now()-60000).toISOString();
    }
    if(scenario==='stale' && data && !Array.isArray(data) && 'observed_at' in data)data.observed_at=new Date(Date.now()-600000).toISOString();
    if(['stale','service-expired'].includes(scenario) && p.endsWith('/service-health')) data.items.forEach(item=>{item.freshness='stale';item.expires_at=new Date(Date.now()-60000).toISOString();});
    if(scenario==='invalid-service' && p.endsWith('/service-health')) data.items.forEach(item=>item.expires_at='invalid-date');
    if(scenario==='gov-expired' && p.endsWith('/governance-summary'))data.observed_at=new Date(Date.now()-600000).toISOString();
    if(scenario==='sync-only' && p.endsWith('/activity-feed'))data.items=data.items.filter(item=>item.source_type==='cloud_sync');
    if(scenario==='unconfigured' && p.endsWith('/service-health'))data.items.forEach(item=>item.status='unconfigured');
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({code:0,data,message:'ok'})});
  });
  await page.goto('http://127.0.0.1:5188/dashboard');
  await page.getByRole('heading',{name:'运维驾驶舱',exact:true}).waitFor();
  await page.locator('.metric-card').first().waitFor();
  await page.screenshot({path:'output/playwright/task-outcomes-20261109/dashboard-normal-1440.png'});
  return ({title:await page.title(),metrics:await page.locator('.metric-card').count(),errors,overflow:await page.evaluate(()=>({body:document.body.scrollWidth,viewport:innerWidth,content:document.querySelector('.content').scrollWidth,client:document.querySelector('.content').clientWidth}))});
}
