// Renders the actual overview template with read-only fixture responses.
const assert=require('node:assert/strict'),fs=require('node:fs'),vue=require('vue')
const {renderToString}=require('vue/server-renderer')
const {parse,compileTemplate}=require('@vue/compiler-sfc'),{transformSync}=require('esbuild')
const {compile}=require('./dashboard-partitions.cjs')
const filename='src/views/finops/Overview.vue'
function load(src, loader='js') {
  const m={exports:{}};new Function('module','exports','require',transformSync(src,{loader,format:'cjs'}).code)(m,m.exports,()=>vue);return m.exports
}
async function main(){
  let response=null
  const api={getExecutiveSummary:async()=>{if(response===null)throw Error('fixture');return response},getCostAnalytics:async()=>({trend:[]}),getCostFlow:async()=>({nodes:[],links:[]})}
  const route=vue.reactive({query:{billing_cycle:'2024-02',focus:'risk'}})
  const modules={vue:{...vue,onMounted(){}},'vue-router':{useRoute:()=>route,useRouter:()=>({})},'@/api/finops':api,'@/utils/finops-format':load(fs.readFileSync('src/utils/finops-format.ts','utf8'),'ts')}
  modules['@/composables/usePermission']={usePermission:()=>({can:()=>true})}
  modules['@/utils/business-links']=load(fs.readFileSync('src/utils/business-links.ts','utf8'),'ts')
  const navigations=[]
  modules['vue-router'].useRouter=()=>({push:value=>navigations.push(value)})
  const state=compile(filename,modules).setup({}, {expose(){}})
  const markup=parse(fs.readFileSync(filename,'utf8')).descriptor.template.content
  const render=load(compileTemplate({id:'summary',filename,source:markup}).code).render
  async function html(){
    await state.load()
    const app=vue.createSSRApp({setup:()=>({...state}),render});app.config.warnHandler=()=>{}
    const tags=new Set(Array.from(markup.matchAll(/<([A-Z][\w]*|el-[\w-]+)\b/g),match=>match[1]))
    for(const name of tags)app.component(name,{inheritAttrs:false,setup:(_,{attrs,slots})=>()=>vue.h('section',{'data-kind':name,'data-meta':attrs.meta,'data-percentage':attrs.percentage},slots.default?.())})
    return renderToString(app)
  }
  let result=await html();assert.match(state.loadError.value,/成本摘要/);assert.equal(state.openRecommendations.value,null)
  assert.match(result,/预警数未知/);assert.doesNotMatch(result,/data-kind="el-progress"|当前账期没有预算预警|0 项需关注/)
  assert.match(result,/成本归属数据暂不可用/);assert.equal(state.metrics.value.find(i=>i.label==='优化空间').tone,'neutral')
  response={budget_warning_count:0,budget_alerts:[],recommendations:{},recommendation_progress:0,allocated:0,unallocated:0,estimated_saving:0}
  result=await html();assert.equal(state.openRecommendations.value,0);assert.match(result,/当前账期没有预算预警/);assert.match(result,/data-percentage="0"/);assert.match(result,/data-kind="AllocationCoverage"/)
  response={recommendations:{approved:2,open:3},recommendation_progress:25,budget_warning_count:1};result=await html()
  assert.equal(state.openRecommendations.value,5);assert.match(result,/data-percentage="25"/);assert.match(result,/预算预警明细暂不可用/)
  response={cost_anomalies:[{type:'month_over_month',change_percent:-25,current:75,baseline:100}],budget_alerts:[{scope_name:'finance-a',status:'exceeded',actual:110,budget:100},{scope_name:'finance-b',status:'normal'}]}
  result=await html();assert.match(result,/2024-02 治理风险明细/);assert.match(result,/成本环比：-25/);assert.deepEqual(state.warningBudgets.value.map(x=>x.scope_name),['finance-a'])
  response={top_business_systems:[{business_system_id:7,business_system:'Shop',amount:10}]}
  await state.load()
  state.openBusinessCost(state.businessRanking.value[0])
  assert.deepEqual(navigations,[{name:'FinOpsBusinessCosts',query:{business_system_id:7,billing_cycle:'2024-02'}}])
  console.log('finops overview: failed summary, true zero, sparse groups, partial fields and nonzero progress passed')
}
main().catch(e=>{console.error(e);process.exitCode=1})
