async(page)=>{
  await page.unroute('**/api/**');
  const user={id:9001,username:'ui-review',role:'admin',permissions:[],must_change_password:false};

  await page.addInitScript(user=>{sessionStorage.setItem('opspilot_token','ui-fixture-only');sessionStorage.setItem('opspilot_user',JSON.stringify(user));localStorage.setItem('ich-ui-motion','reduced');window.__uiRequests=[];},user);
  const time=new Date().toISOString();
  const apps=Array.from({length:37},(_,i)=>({id:i+101,name:i===0?'订单服务':i===1?'支付服务':`应用服务 ${i+1}`,code:i===0?'order-service':i===1?'payment-service':`service-${i+1}`,business_line:'交易业务',business_system_id:1,department:'产品研发',owner_id:8,owner_name:'陈明',level:'core',status:i%6===0?'inactive':'active',environment_count:3,resource_count:12+i,created_at:time,updated_at:time,description:'UI 验收夹具，非生产业务数据',access_url:'',tags:{name_patterns:['order*']}}));
  const paginate=(items,params)=>{const page=Number(params.page||1),size=Number(params.page_size||20);return {items:items.slice((page-1)*size,page*size),total:items.length};};
  await page.route('**/api/**',async route=>{
    const context=await page.evaluate(raw=>{const url=new URL(raw);return {path:url.pathname,params:Object.fromEntries(url.searchParams),scenario:new URL(location.href).searchParams.get('scenario')||'normal'};},route.request().url());
    const {path:p,params,scenario}=context;
    if(!p.startsWith('/api/'))return route.continue();
    const method=route.request().method();
    await page.evaluate(item=>window.__uiRequests.push(item),{path:p,params,method,body:route.request().postData()});
    const send=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify({code:status===200?0:status,message:status===200?'ok':'界面验收：模拟读取失败',data})});
    if(p==='/api/auth/me')return send(user);
    if(scenario==='error'||scenario==='forbidden')return send(null,scenario==='forbidden'?403:503);
    if(scenario==='options-error'&&(p==='/api/resources/filters'||p==='/api/applications'))return send(null,503);
    if(params.keyword==='slow')await page.waitForTimeout(900);
    if(params.keyword==='fast')await page.waitForTimeout(40);
    if(scenario==='job-options-error'&&p==='/api/automation/scripts')return send(null,503);
    if(scenario==='provider-options-error'&&p==='/api/log-center/providers')return send(null,503);
    if(scenario==='role-options-error'&&/^\/api\/roles\/?$/.test(p))return send(null,503);
    if(scenario==='permission-options-error'&&/^\/api\/permissions\/?$/.test(p))return send(null,503);
    if(scenario==='write-error'&&method!=='GET')return send(null,503);
    if(scenario==='write-slow'&&method!=='GET')await page.waitForTimeout(800);
    if(/^\/api\/roles\/\d+\/permissions$/.test(p)&&method==='GET')return send([]);

    const q=p.replace(/\/$/,''),none=scenario==='empty';
    const one={id:1,name:'生产订单服务',status:'active',created_at:time,updated_at:time};
    const resource={...one,resource_id:1,hostname:'orders-east-01',instance_id:'instance-01',resource_name:'生产订单主机',name:'生产订单主机',instance_name:'生产订单主机',os_type:'linux',os:'Linux',primary_ip:'10.20.1.11',private_ip:'10.20.1.11',public_ip:'',ip_address:'10.20.1.11',ip_addresses:['10.20.1.11'],port:22,region:'cn-shanghai',cloud_type:'aliyun',credential_count:0};
    const cluster={...one,name:'生产华东集群',version:'v1.32.4',status:'connected',node_count:3,pod_count:17,api_server:'https://cluster.example.invalid:6443',access_scope:{all_namespaces:true,namespaces:[]}};
    const list=items=>({items:none?[]:items,total:none?0:items.length});
    const paged=seed=>{const all=none?[]:Array.from({length:43},(_,i)=>({...seed,id:i+1,name:seed.name+' '+(i+1)}));const page=Number(params.page||1),size=Number(params.page_size||params.limit||20);return {items:all.slice((page-1)*size,page*size),total:all.length}};
    if(q==='/api/k8s-clusters')return send(list([cluster,{...cluster,id:2,name:'预发布集群'}]));
    if(q==='/api/kubernetes/access-subjects')return send({users:none?[]:[{id:8,name:'陈明',role:'operator'}],roles:none?[]:[{id:2,name:'运维人员',code:'operator'}],clusters:none?[]:[cluster,{...cluster,id:2,name:'预发布集群'}]});
    if(q==='/api/kubernetes/access-grants')return method==='GET'?send(list([{...one,cluster_id:1,cluster_name:cluster.name,namespace:'production',subject_type:'user',subject_name:'陈明',user_id:8,note:'生产值班访问'}])):send({id:99});
    if(q==='/api/kubernetes/exec-sessions')return send(list([{...one,session_id:'exec-1',username:'陈明',namespace:'production',pod:'orders-7d9c',container:'orders',shell:'/bin/sh',status:'closed',started_at:time,duration_seconds:0},{...one,id:2,session_id:'exec-2',username:'李华',namespace:'production',pod:'payment-5c7d',container:'payment',status:'closed',started_at:time,duration_seconds:42}]));
    if(q.startsWith('/api/kubernetes/exec-sessions/'))return send({session_id:q.split('/').at(-1),username:'陈明',namespace:'production',pod:q.endsWith('exec-1')?'orders-7d9c':'payment-5c7d',started_at:time,status:'closed',commands:[{command:'ls -la',executed_at:time}]});
    if(q==='/api/kubernetes/argocd/servers')return send(list([{...one,name:'生产交付集群',base_url:'https://argocd.example.invalid',version:'v2.14.0',cluster_id:1}]));
    if(/\/argocd\/servers\/\d+\/applications$/.test(q))return send(list([{...one,name:'orders',project:'production',destination_namespace:'production',health_status:'Healthy',sync_status:'Synced',revision:'c3d83f2',target_revision:'main',reconciled_at:time},{...one,id:2,name:'payments',project:'production',destination_namespace:'production',health_status:'Degraded',sync_status:'OutOfSync',revision:'d5e9a23',target_revision:'main'}]));
    if(/\/argocd\/servers\/\d+\/applications\/[^/]+$/.test(q))return send({summary:{name:q.split('/').at(-1),health_status:'Healthy',sync_status:'Synced'},resources:[],history:[],application:{metadata:{name:q.split('/').at(-1)}}});
    if(q.includes('/argocd/')&&/\/(projects|repositories|operations)$/.test(q))return send(list([]));
    if(q.endsWith('/discovery-runs'))return send(list([{...one,started_at:time,trigger:'manual',status:'succeeded',duration_ms:720,resource_total:17,added:2,updated:1,removed:0,failed:0,resource_counts:{pods:12,nodes:3,namespaces:2},resources:[],errors:{}}]));
    if(/\/discovery-runs\/\d+\/changes$/.test(q))return send(list([{...one,resource_key:'pods',namespace:'production',change_type:'updated',name:'orders-7d9c',current_resource_version:'128'}]));
    if(q.endsWith('/helm/releases'))return send({...list([{...one,name:'orders',namespace:'production',chart:'orders-1.8.3',app_version:'v2.4.8',revision:3,status:'deployed',updated_at:time}]),observed_at:time,management_available:false,management_reason:'尚未配置 Helm 管理执行器'});
    if(q.endsWith('/helm/operations'))return send(list([]));
    if(q.includes('/helm/')&&q.endsWith('/history'))return send(list([{revision:3,status:'deployed',chart:'orders-1.8.3',updated_at:time}]));
    if(q.includes('/helm/')&&q.endsWith('/values'))return send({values_yaml:'replicaCount: 2'});
    if(q.includes('/resources/')&&q.endsWith('/watch'))return route.fulfill({status:200,contentType:'text/event-stream',body:': heartbeat\n\n'});
    if(/\/kubernetes\/clusters\/\d+\/resources\/[^/]+$/.test(q)){
      const kind=q.split('/').at(-1),item={...one,name:kind==='namespaces'?'production':kind==='nodes'?'worker-east-01':'orders-7d9c',namespace:kind==='namespaces'||kind==='nodes'?'':'production',uid:'uid-1',resource_version:'128',status:kind==='nodes'?'Ready':kind==='namespaces'?'Active':'Running',ready:'1/1',restarts:0,age:'3d',labels:{app:'orders'},node_name:'worker-east-01',containers:[{name:'orders',ready:true}],ports:[],replicas:2,available_replicas:2};
      return send({...list([item,{...item,name:kind==='namespaces'?'staging':kind==='nodes'?'worker-east-02':'payments-5c7d',uid:'uid-2'}]),continue_token:'',remaining_item_count:0,resource_version:'128',observed_at:time,metrics:{available:false,reason:'not_configured',message:'尚未配置指标来源'}});
    }
    if(/\/kubernetes\/clusters\/\d+\/resources\/[^/]+\/[^/]+$/.test(q))return send({summary:{name:q.split('/').at(-1),namespace:params.namespace||'production',status:'Running',labels:{app:'orders'}},manifest:{apiVersion:'v1',kind:'Pod',metadata:{name:q.split('/').at(-1)},spec:{containers:[{name:'orders'}]}},yaml:'apiVersion: v1\nkind: Pod\nmetadata:\n  name: '+q.split('/').at(-1)});
    if(q==='/api/monitoring/datasources')return send(list([{...one,name:'生产指标数据源',datasource_type:'prometheus',base_url:'https://metrics.example.invalid',enabled:true}]));
    if(q==='/api/monitoring/alerts')return send(paged({...one,name:'实例连接异常',severity:'warning',source:'prometheus',summary:'实例心跳超过采样窗口未更新',status:'active',starts_at:time}));
    if(q==='/api/monitoring/alert-rules')return send(paged({...one,name:'订单实例存活检查',severity:'warning',promql:'up == 0',enabled:true,duration:'5m'}));
    if(q.startsWith('/api/monitoring/objects/'))return send(paged({...resource,object_type:q.split('/').at(-1),metadata:{应用:'订单服务'}}));
    if(q==='/api/monitoring/targets')return send(paged({...one,name:'订单服务指标',address:'10.20.1.11:9100',target_type:params.target_type||'custom',status:'up',last_scrape_at:time,labels:{job:'orders'},resource_id:1}));
    if(q==='/api/monitoring/dashboards')return send(list([{...one,name:'生产运行概览',scope:'global',refresh_interval:60,is_public:false}]));
    if(/\/monitoring\/dashboards\/\d+\/widgets$/.test(q))return send(list([{...one,title:'订单请求速率',widget_type:'line',datasource_id:1,promql:'rate(http_requests_total[5m])',sort_order:0}]));
    if(q==='/api/monitoring/sla')return send(list([{...one,scope_type:'global',scope_id:null,start_time:time,end_time:time,availability:99.82,uptime_seconds:86244,downtime_seconds:156}]));
    if(q.startsWith('/api/ops/statistics/')&&q.endsWith('/dashboard'))return send({total_resources:none?0:43,online_resources:none?0:39,active_sessions:none?0:2,today_logins:none?0:7,today_commands:none?0:27,today_risky_commands:none?0:1,today_anomalies:0});
    if(q.startsWith('/api/ops/statistics/'))return send(none?[]:q.endsWith('-trend')?[{date:'2026-11-03',count:7,safe_count:6,risky_count:1,danger_count:0},{date:'2026-11-04',count:9,safe_count:7,risky_count:2,danger_count:0}]:[{...one,username:'陈明',resource_name:'生产订单主机',count:7,command:'systemctl status nginx'}]);
    if(q.endsWith('/statistics')&&q.startsWith('/api/ops/'))return send({total_logins:none?0:17,success_logins:none?0:15,failed_logins:none?0:2,success_rate:none?0:88.24,total_commands:none?0:27,safe_commands:none?0:25,risky_commands:none?0:2,dangerous_commands:0,total_servers:none?0:43,linux_servers:none?0:37,windows_servers:none?0:6,online_servers:none?0:39});
    if(q==='/api/ops/resources')return send(paged(resource));
    if(q==='/api/ops/credentials')return send([]);
    if(q==='/api/ops/files/list')return send({files:none?[]:[{name:'application.log',size:0,type:'file',is_dir:false,permissions:'0644',modified:time}],path:'/var/log'});
    if(q.startsWith('/api/windows/'))return send(none?[]:[{...one,resource_id:1,resource_name:'生产 Windows 主机',service_name:'W32Time',display_name:'Windows Time',state:'Running',name:'W32Time',operation:'list',result:'success',executed_at:time}]);
    if(q.startsWith('/api/ops/'))return send(paged({...one,session_id:'session-1',username:'陈明',user_id:8,resource_id:1,resource_name:resource.name,command:'ls -la',client_ip:'10.20.0.8',status:'success',login_at:time,started_at:time,duration_seconds:0,risk_level:'safe',output:'应用日志目录',permission_type:'read',expires_at:null}));

    if(method==='POST'&&p==='/api/log-center/search')return send({items:scenario==='empty'?[]:[{timestamp:time,level:'info',message:'订单处理完成'}],total:scenario==='empty'?0:1});
    if(method!=='GET')return send(p.includes('/retry')?{id:99,task_no:'TASK-RETRY-99',status:'queued'}:p.endsWith('/providers/check')?{items:[{status:'healthy'}]}:p.endsWith('/regions/refresh')?{aliyun:{regions:[{}]}}:{id:999,status:'queued'});
    const blank=scenario==='empty';
    const pageData=items=>paginate(blank?[]:items.length===1?Array.from({length:43},(_,i)=>({...items[0],id:i+1,name:items[0].name+' '+(i+1)})):items,params);
    const common={id:1,name:'生产订单服务',status:'active',enabled:true,created_at:time,updated_at:time};
    if(/^\/api\/roles\/?$/.test(p))return send(blank?[]:[{id:1,name:'运维管理员',code:'admin',description:'平台运维管理',permissions:[]}]);
    if(/^\/api\/permissions\/?$/.test(p))return send(blank?[]:[{id:1,name:'查看资源',code:'cloud_resource:view',resource:'cloud_resource',action:'view',description:'只读资源查询'}]);
    if(/^\/api\/users\/?$/.test(p))return send(pageData([{...common,username:'operations-review',email:'review@example.invalid',full_name:'李明',role:'operator'}]));
    if(/^\/api\/dictionaries\/?$/.test(p))return send(pageData([{...common,code:'environment',type:'system',description:'环境字典',value:'production',category:'environment'}]));
    if(/^\/api\/audit-logs\/?$/.test(p))return send(pageData([{...common,user_id:8,action:'GET',resource:'/api/resources',status:'success',changes:'读取资源列表'}]));
    if(/^\/api\/ci-platforms\/?$/.test(p))return send(blank?[]:[{...common,name:'生产交付平台',platform_type:'gitlab',base_url:'https://git.example.invalid',status:'active'}]);
    if(p==='/api/releases/statistics')return send({summary:{today_count:blank?0:3,total_releases:blank?0:17,success_count:blank?0:14,failed_count:blank?0:2,running_count:blank?0:1,success_rate:blank?null:82.4,rollback_count:blank?0:1,avg_duration_seconds:132},trend:blank?[]:[{date:'2026-11-01',total:5,success:4,failed:1},{date:'2026-11-02',total:9,success:8,failed:1},{date:'2026-11-03',total:3,success:2,failed:0}],status_distribution:blank?[]:[{status:'success',count:14},{status:'failed',count:2}],top_applications:blank?[]:[{name:'订单服务',count:8}],top_pipelines:blank?[]:[{name:'生产发布',count:8}],recent_releases:[]});
    if(/^\/api\/pipelines\/?$/.test(p))return send(pageData([{...common,name:'订单生产发布',platform_id:1,platform_type:'gitlab',application_id:101,application_name:'订单服务',environment_id:501,environment_name:'生产环境',remote_pipeline_id:'project-1',branch:'main',last_build_status:'success',enabled:true}]));
    if(/^\/api\/releases(?:\/approvals|\/rollback-candidates|\/rollbacks)?\/?$/.test(p))return send(pageData([{...common,version:'v2026.11.03',build_number:'108',application_id:101,application_name:'订单服务',environment_id:501,environment_name:'生产环境',pipeline_id:1,pipeline_name:'生产交付',creator_name:'李明',approval_status:'pending',status:p.includes('rollbacks')?'success':'pending',rollback_status:'none',approval_flow:{steps:[]},history:[]}]));
    if(/^\/api\/releases\/\d+$/.test(p))return send({...common,version:'v2026.11.03',approval_status:'pending',application_name:'订单服务',environment_name:'生产环境',approval_flow:{steps:[{index:1,name:'生产审批',status:'pending',role:'operator'}]},history:[{id:1,action:'申请发布',status:'pending',created_at:time,message:'等待审批'}]});
    if(p==='/api/automation/overview')return send({script_count:blank?0:7,job_count:blank?0:4,execution_count:blank?0:23,success_count:blank?0:19,failed_count:blank?0:2});
    if(p==='/api/automation/scripts')return send(pageData([{...common,name:'生产主机巡检',script_type:params.script_type||'shell',version:'1.2.1',risk_level:'normal',content:'echo status',description:'仅读取主机状态'}]));
    if(p==='/api/automation/jobs')return send(pageData([{...common,name:'主机巡检作业',script_id:1,strategy:'parallel',require_approval:true,target_scope:{resource_ids:[1]}}]));
    if(p==='/api/automation/schedules')return send(pageData([{...common,name:'每日主机巡检',job_id:1,job_name:'主机巡检作业',cron_expr:'0 2 * * *',timezone:'Asia/Shanghai',last_run_status:'success',last_run_at:time,next_run_at:time,trigger_count:12,misfire_count:0}]));
    if(p==='/api/automation/templates')return send(pageData([{...common,name:'标准主机巡检',template_type:'inspection',config:{}}]));
    if(p==='/api/automation/executions')return send(pageData([{...common,name:'生产巡检执行',execution_id:'EXEC-20261103-001',status:params.status||'success',script_id:1,job_id:1,approval_status:'approved',duration_ms:1300,error_message:null},{...common,id:2,execution_id:'EXEC-20261103-002',status:params.status||'failed',script_id:1,approval_status:'pending',duration_ms:0,error_message:'连接超时'}]));
    if(/^\/api\/automation\/executions\/\d+\/logs/.test(p))return send(pageData([{id:1,created_at:time,stream:'stdout',content:'主机巡检完成，连接状态正常。',status:'success',exit_code:0}]));
    if(p==='/api/log-center/overview')return send({provider_count:blank?0:2,source_count:blank?0:5,archive_count:blank?0:3});
    if(p==='/api/log-center/providers')return send(pageData([{...common,name:'生产日志数据源',provider_type:'loki',base_url:'https://logs.example.invalid',status:'active',last_checked_at:time}]));
    if(p==='/api/log-center/sources')return send(pageData([{...common,name:'生产应用日志',provider_id:1,source_type:params.source_type||'linux',collection_mode:'provider',path_pattern:'/var/log/app/*.log'}]));
    if(p==='/api/log-center/archives')return send(pageData([{...common,name:'订单日志归档',storage_type:'oss',compression:'gzip',status:'success',storage_path:'archives/order/2026-11-03'}]));
    if(p==='/api/cloud-resource-center/audit-views')return send(pageData([{...common,event_type:'resource.read',source:'operation_log',severity:'info',title:'查询资源',summary:'运维人员查询资源列表',actor_id:8,resource_id:1}]));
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
  await page.goto('http://127.0.0.1:5183/monitoring/alerts');
  await page.getByRole('heading',{name:'告警中心',exact:true}).waitFor();
  return {fixtureReady:true,productionData:false};
}
