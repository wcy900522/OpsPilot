// Component contract with fixture reads only. No billing writes, exports or credentials.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const {transformSync} = require('esbuild')
const {compile} = require('./dashboard-partitions.cjs')

async function main() {
  const calls = [], queue = []
  const api = new Proxy({}, {get:(_, key) => params => {
    calls.push([key, params]); return new Promise((resolve,reject) => queue.push({resolve,reject}))
  }})
  const runtime = {...vue, onMounted(){}, onBeforeUnmount(){}}
  const query = {exports:{}}
  new Function('module','exports','require', transformSync(fs.readFileSync('src/composables/usePageQuery.js','utf8'),{format:'cjs'}).code)(query, query.exports, () => runtime)
  const scope = vue.effectScope()
  const helpers=await import('../../src/utils/finops-context.js')
  const route=vue.reactive({path:'/finops/billing',fullPath:'/finops/billing?billing_cycle=2024-03',query:{billing_cycle:'2024-03'}})
  try {
    const state = scope.run(() => compile('src/views/finops/Billing.vue', {
      vue:runtime, 'vue-router':{useRoute:()=>route}, '@/utils/finops-context':helpers, '@/api/finops':api, '@/composables/usePageQuery':query.exports,
      '@/composables/usePermission':{usePermission:()=>({can:()=>false})},
    }).setup({}, {expose(){}}))
    assert.deepEqual(calls,[['listCostLineItems',{billing_cycle:'2024-03',unmatched_only:false,page:1,limit:50}]])
    queue[0].resolve({total:1201,items:[{id:10}]}); await new Promise(setImmediate)
    const next = state.changePage(22); assert.equal(calls[1][1].page,22)
    state.filters.cloud_type=['aliyun']; const filtered = state.loadLines()
    assert.equal(calls[2][1].page,1); assert.deepEqual(calls[2][1].cloud_type,['aliyun'])
    queue[2].resolve({items:[],total:0}); await filtered
    queue[1].resolve({items:[{id:999}],total:1201}); await next
    assert.equal(state.lines.total,0); assert.deepEqual(state.lines.items,[])
    const resized = state.changeSize(20); assert.equal(calls[3][1].limit,20)
    queue[3].reject(Error('fixture')); await resized; assert.ok(state.pageQueryState.error); assert.equal(state.lines.total,null)
    const retry = state.pageQueryState.retry(); queue[4].resolve({items:[],total:0}); await retry
    assert.equal(state.pageQueryState.error,'')
    state.tab.value='comparison'; await vue.nextTick()
    assert.deepEqual(calls.slice(5).map(c=>c[0]),['getUnitCosts','getCloudCostComparison'])
    queue[5].resolve([{id:123}]); queue[6].reject(Error('fixture')); await new Promise(setImmediate)
    assert.equal(state.unitCosts.value[0].id,123); assert.ok(state.pageQueryState.error)
    state.tab.value='runs'; await vue.nextTick(); assert.deepEqual(calls[7],['listAllocationRuns',{billing_cycle:'2024-03'}]); queue[7].resolve([])
    state.tab.value='tasks'; await vue.nextTick(); assert.equal(calls[8][0],'listFinOpsTasks'); queue[8].resolve([])
    state.tab.value='reconciliation'; await vue.nextTick(); assert.deepEqual(calls[9],['getBillingReconciliation',{billing_cycle:'2024-03'}]); queue[9].resolve({items:[]})
    await new Promise(setImmediate); assert.equal(calls.length,10)
    console.log('billing: paged reads, nondefault cycle, stale response, retry, lazy tabs and partial comparison passed')
  } finally { scope.stop() }
}
main().catch(e=>{console.error(e);process.exitCode=1})
