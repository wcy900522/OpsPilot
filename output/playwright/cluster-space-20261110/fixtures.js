async(page)=>{
  const user={id:9001,username:'cluster-ui-review',role:'admin',permissions:[],must_change_password:false};
  await page.addInitScript(user=>{sessionStorage.setItem('opspilot_token','cluster-ui-fixture-only');sessionStorage.setItem('opspilot_user',JSON.stringify(user));localStorage.setItem('ich-ui-motion','work')},user);
  const time=new Date().toISOString();
  const cluster={cluster_id:41,name:'生产华东集群',provider:'self',version:'v1.32.4',health:'healthy',observed_at:time,counts:{nodes:6,namespaces:12,pods:137,deployments:28,statefulsets:4,daemonsets:7,services:32,ingresses:8,persistentvolumeclaims:16},access_scope:{all_namespaces:true,namespaces:[]}};
  const items=[cluster,{...cluster,cluster_id:42,name:'预发布集群',health:'unavailable',counts:{},error:'UI 验收：模拟集群连接不可用'},{...cluster,cluster_id:43,name:'已停用集群',health:'disabled',counts:{}},{...cluster,cluster_id:44,name:'受限命名空间',counts:{nodes:null,namespaces:1,pods:0},access_scope:{all_namespaces:false,namespaces:['team-a']}}];
  await page.route('**/api/**',async route=>{
    const path=new URL(route.request().url()).pathname;
    const send=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify({code:status===200?0:status,message:status===200?'ok':'UI 验收：模拟读取失败',data})});
    if(path==='/api/auth/me')return send(user);
    if(path==='/api/kubernetes/overview'){
      const scenario=await page.evaluate(()=>window.__fleetScenario);
      if(scenario==='error')return send(null,503);
      return send({items:scenario==='empty'?[]:items,health:{total:scenario==='empty'?0:4,healthy:2,unavailable:1,disabled:1},totals:cluster.counts,observed_at:time});
    }
    if(path==='/api/k8s-clusters/')return send({items:items.map(c=>({...c,id:c.cluster_id,status:'connected'})),total:items.length});
    if(path.includes('/resources/'))return send({items:[],total:0,observed_at:time});
    if(path.endsWith('/overview'))return send({cluster,counts:cluster.counts});
    return send([]);
  });
  return {ready:true,fixtureOnly:true};
}
