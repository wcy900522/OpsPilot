const assert=require('node:assert/strict'),vue=require('vue')
const {compile}=require('./dashboard-partitions.cjs')
async function main(){
  const helpers=await import('../../src/utils/finops-context.js')
  const {createRouter,createMemoryHistory}=require('vue-router')
  const paths=['/finops/cost-analysis','/finops/billing'],router=createRouter({history:createMemoryHistory(),routes:paths.map(path=>({path,component:{}}))})
  const query={billing_cycle:'2024-02',cloud_type:'aliyun',currency:'CNY'}
  await router.push({path:paths[0],query})
  const route=new Proxy({}, {get:(_,k)=>router.currentRoute.value[k]})
  const reads=[],bills=[]
  const mods={vue,'vue-router':{useRouter:()=>router,useRoute:()=>route},'@/utils/finops-context':helpers,
    '@/composables/usePermission':{usePermission:()=>({can:()=>false})},'@/composables/usePageQuery':{usePageQuery:()=>({run:(_key,f)=>f(()=>true)})},
    '@/api/finops':{getCostAnalytics:async p=>{reads.push(p);return {}},getProviderCostMatrix:async()=>({}),listCostLineItems:async p=>{bills.push(p);return {items:[],total:0}}}}
  const scope=vue.effectScope(), setup=file=>scope.run(()=>compile(`src/views/finops/${file}.vue`,mods).setup({}, {expose(){}}))
  try {
    const analysis=setup('CostAnalysis');assert.equal(reads.length,1);assert.equal(reads[0].end_date,'2024-02-29')
    analysis.granularity.value='year';analysis.currency.value='USD';analysis.amountBasis.value='paid';analysis.cloudTypes.value=['aliyun','tencent']
    await analysis.saveQuery();await vue.nextTick();assert.equal(reads.at(-1).start_date,'2020-01-01')
    await router.push(analysis.billingTarget.value);const billing=setup('Billing');assert.deepEqual(bills,[{billing_cycle:'2024-02',currency:'USD',cloud_type:['aliyun','tencent'],unmatched_only:false,page:1,limit:50}]);assert.equal(billing.basis.value,'paid')
    const returned=new Promise(resolve=>{const stop=router.afterEach(()=>{stop();resolve()})});router.back();await returned;await vue.nextTick()
    assert.equal(analysis.granularity.value,'year');assert.deepEqual(analysis.cloudTypes.value,['aliyun','tencent']);assert.equal(analysis.amountBasis.value,'paid')
    assert.equal(helpers.readCostContext({anchor_date:'2025-02-30',billing_cycle:'2024-12'}).anchor,'2024-12-01')
    console.log('memory router: leap-month entry, annual analysis, two providers, USD/paid, monthly first request and Back passed')
  }finally{scope.stop()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
