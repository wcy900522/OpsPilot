async page => {
  const user = { id: 9001, username: 'phase1-review', role: 'admin', permissions: [], must_change_password: false };
  await page.addInitScript(user => {
    const reader = location.search.includes('reader=1');
    sessionStorage.setItem('opspilot_token', 'phase1-fixture-only');
    sessionStorage.setItem('opspilot_user', JSON.stringify(reader ? { ...user, role: 'viewer', permissions: ['log:view'] } : user));
  }, user);
  const now = new Date().toISOString(), expires = new Date(Date.now() + 3600000).toISOString();
  const releases = ['pending','executing','success','failed','cancelled'].map((status,index) => ({id:index+1,status,version:`demo-${status}`,application_id:1,application_name:'示例应用',environment_id:1,environment_name:'生产',approval_status:'approved',creator_name:'验收用户',created_at:now}));
  const sources = ['linux','windows','kubernetes','application'].map((source_type,index) => ({id:index+1,provider_id:1,name:`${source_type} 日志源`,source_type,collection_mode:'provider',path_pattern:'/var/log/*',query_template:`{job="${source_type}"}`,enabled:true}));
  const checks = [{key:'actor',label:'执行配置',status:'unconfigured',detail:'尚未配置 FinOps 每日任务的专用执行账号，请由管理员配置。'}, {key:'dispatch',label:'最近计划触发',status:'blocked',detail:'每日计划因执行配置缺失而跳过。',observed_at:now}, {key:'notifications',label:'外部提醒',status:'unconfigured',detail:'未配置通知渠道，预算与到期风险暂不能发送邮件或 Webhook。'}];
  const services = [{key:'cloud_sync',name:'多云资源同步',status:'degraded',detail:'5/6 个账号最近同步成功；1 个账号部分成功',route:'/cmdb/sync-tasks'}, {key:'finops',name:'FinOps 每日计划',status:'unconfigured',detail:checks[0].detail,checks,route:'/finops/billing'}].map(row=>({...row,observed_at:now,expires_at:expires,freshness:'fresh',source:'fixture'}));
  await page.route('**/api/**', async route => {
    const url=route.request().url(), path=url.split('?')[0].replace(/^https?:\/\/[^/]+/,'');
    const param=key=>decodeURIComponent((url.match(new RegExp('[?&]'+key+'=([^&]*)'))||[])[1]||'');
    const send=data=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({code:0,message:'ok',data})});
    const paged=items=>({items,total:items.length,page:1,page_size:20,pages:1});
    if(path==='/api/auth/me')return send(user);
    if(path.startsWith('/api/releases')) {
      let rows=releases;
      const groups={pending:['pending'],running:['executing'],finished:['success','failed','cancelled','rolled_back']};
      if(groups[param('view')])rows=rows.filter(r=>groups[param('view')].includes(r.status));
      if(param('status'))rows=rows.filter(r=>r.status===param('status'));
      return send(paged(rows));
    }
    if(path.startsWith('/api/applications'))return send(paged([{id:1,name:'示例应用',code:'demo'}]));
    if(path==='/api/log-center/providers')return send(paged(await page.evaluate(()=>location.search.includes('empty=1'))?[]:[{id:1,name:'验收数据源',provider_type:'loki',status:'active'}]));
    if(path==='/api/log-center/sources')return send(paged(sources.filter(row=>!param('source_type')||row.source_type===param('source_type'))));
    if(path==='/api/log-center/search')return send({items:[],total:0});
    if(path==='/api/dashboard/service-health')return send({observed_at:now,source:'fixture',items:services});
    if(path==='/api/dashboard/operations-summary')return send({observed_at:now,window_hours:24,alerts:{active:0,critical:0},cloud_sync:{failed:0},cloud_operations:{backlog:0,failed:0},automation:{failed:0},delivery:{failed:0,rollback:0},kubernetes:{configured:1,unhealthy:0,status:'healthy'},monitoring:{configured:1,healthy:1,status:'healthy'}});
    if(path==='/api/dashboard/activity-feed')return send({observed_at:now,items:[]});
    if(path==='/api/dashboard/governance-summary')return send({observed_at:now,source:'fixture',available:true,budget_warning_count:0,cost_anomaly_count:0,optimization_count:0});
    if(path==='/api/dashboard/signal-trends')return send({observed_at:now,series:[]});
    if(path==='/api/dashboard/task-activity')return send({observed_at:now,expires_at:expires,success:0,failed:0,partial:0,completed:0,unclassified:0,success_rate:null,series:[]});
    if(path==='/api/ops/resources')return send({items:[{id:1,instance_name:'验收主机',instance_id:'fixture-host',os_type:param('os_type')||'linux',cloud_type:'aliyun',status:'running'}],total:param('os_type')?42:100,page:1,page_size:20});
    if(path.includes('statistics'))return send({total_servers:100,linux_servers:58,windows_servers:42,active_sessions:0});
    return send(paged([]));
  });
  await page.goto('http://127.0.0.1:5177/cicd/releases');
  return {fixtureOnly:true};
}
