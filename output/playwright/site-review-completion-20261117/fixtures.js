async page => {
  const user={id:9001,username:'completion-review',role:'admin',permissions:[],must_change_password:false};
  const profiles={reader:{...user,role:'viewer',permissions:['automation_job:view','automation_template:view','automation_script:view','ops:read','app:read','finops:recommendation_read']},auditor:{...user,role:'viewer',permissions:['audit:read','ops:audit_read']},delivery:{...user,role:'viewer',permissions:[]}};
  await page.addInitScript(({user,profiles})=>{const mode=new URL(location.href).searchParams.get('profile');sessionStorage.setItem('opspilot_token','completion-fixture-only');sessionStorage.setItem('opspilot_user',JSON.stringify(profiles[mode]||user))},{user,profiles});
  const now=new Date().toISOString();
  const script={id:5,name:'巡检脚本',script_type:'shell',content:'uptime',status:'active',version:'1',risk_level:'normal'};
  const template={id:7,name:'巡检场景',template_type:'inspection',enabled:true,config:{job:{script_id:5,target_scope:{resource_ids:[1]},strategy:'batch',batch_size:2,timeout_seconds:300,retry_count:1,require_approval:true,parameters:{region:'test'}}},created_at:now};
  const jobs=[{id:1,name:'现有作业',script_id:5,target_scope:{resource_ids:[1]},status:'active',strategy:'parallel',timeout_seconds:600,retry_count:0,require_approval:false,created_at:now}];
  const hosts=[{id:1,name:'Linux 巡检主机',instance_name:'Linux 巡检主机',instance_id:'host-linux',os_type:'linux',cloud_type:'aliyun',region:'cn-test',status:'running'},{id:2,name:'Windows 巡检主机',instance_name:'Windows 巡检主机',instance_id:'host-windows',os_type:'windows',cloud_type:'aliyun',region:'cn-test',status:'running'}];
  const systems=[{id:1,name:'核心业务',code:'core',department:'研发部门',business_line:'平台业务',cost_center_code:'CC-001',owner_id:1,owner_name:'验收负责人',criticality:'high',status:'active'}];
  const app={id:1,name:'示例应用',code:'demo',owner_id:1,owner_name:'验收负责人',status:'active',criticality:'standard',lifecycle_status:'active',business_system_id:1,created_at:now};
  await page.route('**/api/**',async route=>{
    const url=route.request().url(),path=url.split('?')[0].replace(/^https?:\/\/[^/]+/,''),method=route.request().method();
    const param=key=>decodeURIComponent((url.match(new RegExp('[?&]'+key+'=([^&]*)'))||[])[1]||'');
    const send=data=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({code:0,message:'ok',data})});
    const paged=(items,total=items.length)=>({items,total,page:1,page_size:20,pages:Math.ceil(total/20)});
    if(path==='/api/auth/me')return send(user);
    if(path==='/api/automation/scripts')return send(paged([script]));
    if(path==='/api/automation/templates/7/instantiate'){const data=route.request().postDataJSON();const job={...data,id:jobs.length+1,template_id:7,status:'draft',created_at:now};jobs.push(job);return send(job)}
    if(path==='/api/automation/templates/7')return send({...template,...(method==='PUT'?route.request().postDataJSON():{})});
    if(path==='/api/automation/templates')return send(paged([template]));
    if(path==='/api/automation/jobs')return send(paged(jobs));
    if(path==='/api/automation/targets')return send(paged(hosts.filter(row=>(!param('selected_ids')||param('selected_ids').split(',').includes(String(row.id)))&&(!param('keyword')||row.name.includes(param('keyword'))))));
    if(path==='/api/automation/executions')return send(paged([{id:1,execution_id:'fixture-exec',job_id:Number(param('job_id'))||1,script_id:5,status:'success',created_at:now,approval_status:'approved',duration_ms:300,target_scope:{resource_ids:[1]}}]));
    if(path==='/api/ops/resources')return send(paged(hosts.filter(row=>(!param('os_type')||row.os_type===param('os_type'))),42));
    if(path==='/api/ops/unified/statistics')return send({total_servers:42,linux_servers:40,windows_servers:2,active_sessions:1});
    if(path==='/api/ops/command-logs'||path==='/api/ops/login-logs')return send(paged([]));
    if(path.includes('statistics'))return send({});
    if(path==='/api/finops/business-systems')return send(method==='GET'?systems:{...route.request().postDataJSON(),id:2});
    if(path==='/api/system/assignees')return send([{id:1,name:'验收负责人'}]);
    if(path==='/api/cloud-resource-center/audit-views')return send(paged([{id:'operation_log:12',source:'operation_log',event_type:'update',title:'验收变更',summary:'原始事件关联',created_at:now,severity:'info',status:'success',actor_id:1}]));
    if(path==='/api/monitoring/datasources')return send(paged([{id:9,name:'共享 Prometheus',datasource_type:'prometheus',enabled:true,status:'active'}]));
    if(path==='/api/applications/'||path==='/api/applications')return send(paged([app]));
    if(path==='/api/applications/1/topology')return send({application:app,environments:[],resources:[],nodes:[{id:'app-1',label:'示例应用',node_type:'application'}],edges:[],summary:{}});
    if(path==='/api/applications/1/monitoring')return send({application_id:1,status:'unconfigured',integrations:[],metrics:[]});
    if(path==='/api/applications/1/monitoring/metrics')return send({status:'unconfigured',metrics:[]});
    if(path==='/api/applications/1/monitoring/integrations'&&method==='POST')return send({id:2,...route.request().postDataJSON()});
    if(path==='/api/pipelines/'||path==='/api/pipelines')return send(paged([]));
    if(path.includes('ci-platforms'))return send([]);
    if(path.startsWith('/api/dashboard/'))return send({items:[],series:[],alerts:{},cloud_sync:{},cloud_operations:{},automation:{},delivery:{},kubernetes:{},monitoring:{}});
    return send(paged([]));
  });
  await page.goto('http://127.0.0.1:5178/automation/templates');
  return {fixtureOnly:true};
}
