// Run in frontend/ with the audit issue inventory path as the only argument.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {createRequire} = require('node:module')
const parser = createRequire(path.resolve('package.json'))('@babel/parser')
const out = path.resolve(__dirname,'../phase-0-baseline')
const code = fs.readFileSync('src/router/index.ts','utf8')
const ast = parser.parse(code,{sourceType:'module',plugins:['typescript']})
const routes = ast.program.body.flatMap(n=>n.declarations??[]).find(d=>d.id.name==='routes').init
const prop = (o,k)=>o?.properties?.find(p=>p.key?.name===k)?.value
const raw = n=>n ? code.slice(n.start,n.end).replace(/\s+/g,' ').replaceAll('|','\\|') : ''
const rows=[]
function walk(a,parent='') {
  for(const r of a.elements) {
    const p=path.posix.join(parent||'/',prop(r,'path').value), meta=prop(r,'meta')
    rows.push([p,raw(prop(r,'name')),raw(prop(r,'component'))||raw(prop(r,'redirect')),raw(prop(meta,'permissions')),raw(prop(meta,'roles')),raw(prop(meta,'hidden'))||'false'])
    if(prop(r,'children')) walk(prop(r,'children'),p)
  }
}
walk(routes)
const table=(head,body)=>[head,head.map(()=> '---'),...body].map(r=>'| '+r.join(' | ')+' |').join('\n')+'\n'
fs.writeFileSync(path.join(out,'Route-Inventory.md'),`# 当前路由 · ${rows.length} 条记录 / ${new Set(rows.map(r=>r[0])).size} 个地址\n\n静态解析 router/index.ts；权限仅列本层，不代表最终授权或实测可访问。\n\n`+table(['路由','名称','视图或重定向','权限','角色','隐藏'],rows))
const inventory=fs.readFileSync(process.argv[2],'utf8').split('\n').filter(l=>l.startsWith('| I'))
const assignments=[
 ['03','dashboard','按三来源核对24h'],['03','dashboard','回滚/治理各查真实对象'],['04','resources','只读角色菜单、直达、返回'],['05','resources/applications','已绑定/未绑定/过期 CI'],['04','cloudResourceCenter','跨账号同名对象'],['07','finops','非默认账期与币种'],['07','finops','失败对照真实零'],['01','auth','空提交与键盘焦点'],['13','无','375px 菜单关闭回焦'],['07','finops','大账单及次级 tab 请求'],['02','resources/kubernetes','长 ID 与局部滚动'],['04','resources','跨厂商状态对照'],['04','cloudResourceCenter','目录/库存口径对照'],['08','kubernetes','轨道与对象关联对照'],['08','kubernetes','异常 Pod、事件、拒绝日志'],['09','cicd','失败步骤与真实构建 ID'],['10','monitoring','覆盖计数与趋势单位'],['05/06','applications','双向绑定及缺失'],['14','finops','小屏图表单位及读数'],['01','无','暗色状态、对比与减弱动效'],['13','auth','手机品牌及空账号'],['12','无','受限角色直链与返回'],['16','无','同机同数据生产包前后对照'],['02/10','monitoring','告警来源与确定性对象'],['15','无','品牌文案不覆盖诊断信息'],['15','无','工作/演示/reduce'],['04','cloudResourceCenter','多厂商文字回退与标识'],['11','logCenter/automation','跨来源记录与原始证据'],['13','auth','横屏及44px触达'],['03','monitoring/syncTasks','比较 URL、首次请求、窗口与数量']]
assert.equal(inventory.length, assignments.length)
const mapped=inventory.map((l,i)=>{
  const [,id,route,current,,,goal,evidence]=l.split('|').map(s=>s.trim())
  assert(id.startsWith('I'+String(i+1).padStart(2,'0')))
  const files=[...evidence.matchAll(/cloudcmdb\/frontend\/(src\/[^)#]+)/g)].map(m=>m[1]); if(!files.length) files.push('src/views/Login.vue')
  for(const f of files) assert(fs.statSync(f).isFile())
  const [task,api,test]=assignments[i]
  return [id,task,route,files.join(', '),api,current,goal,test]
})
fs.writeFileSync(path.join(out,'Issue-Task-Mapping.md'),'# 30 项审计问题及验收索引\n\n表现与目标摘自原清单，已核对所引源码存在；不代表每条已重新浏览器复现。P1/P2/P3 按原清单而非路线图分组。API 为 src/api 下模块。凡涉业务数据均依赖相应只读角色与真实样本；纯 UI 依赖可达前端。风险以原始等级排列。详见 API-Dependency-Map 与任务台账。\n\n'+table(['编号/风险','TASK','路由','源码','API','原始表现','目标','复验'],mapped))
console.log(`${rows.length} route records; ${mapped.length} audit rows with existing source files`)
