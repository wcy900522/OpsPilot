const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const {createRouter, createMemoryHistory} = require('vue-router')
const {compile} = require('./dashboard-partitions.cjs')

async function main() {
  const file = 'src/views/applications/Architecture.vue'
  const router = createRouter({history: createMemoryHistory(), routes: [
    {path:'/apps', name:'ApplicationArchitecture', component:{}}, {path:'/assets', name:'Assets', component:{}},
  ]})
  await router.push('/apps?app_id=9&tab=bindings&ref=test')
  const route = new Proxy({}, {get: (_,key) => router.currentRoute.value[key]})
  const bindingReads = [], candidates = []
  const rows = [{id:11, cloud_resource_id:304, confidence:'confirmed'}, {id:12, confidence:'pending'}, {id:13, confidence:'confirmed',valid_to:'2025-01-01'}]
  const empty = async () => []
  const modules = {
    '@/composables/usePermission': {usePermission:()=>({can:()=>true})},
    '@/utils/finops-context': await import('../../src/utils/finops-context.js'),
    vue: {...vue, onMounted() {}}, 'vue-router': {useRouter:()=>router,useRoute:()=>route},
    '@/api/applications': {listAllApplications:async()=>({items:[{id:5,name:'same'},{id:9,name:'same'}]}), listApplicationEnvironments:empty,
      listResourceCandidates:async()=>{candidates.push(1);return {items:[]}}},
    '@/api/finops': {listBindings:async id=>{bindingReads.push(id);return rows},listComponents:empty,listRequirements:empty,getReconciliation:async()=>({}),getApplicationCostOverview:async()=>({total:0})},
    '@/composables/usePageQuery': {usePageQuery:()=>({run:async (_,fn)=>fn(()=>true)})},
  }
  const scope = vue.effectScope()
  try {
    const state = scope.run(()=>compile(file,modules).setup({}, {expose(){}}))
    await state.loadInitial(); await new Promise(setImmediate)
    assert.deepEqual(bindingReads,[9]); assert.equal(state.tab.value,'bindings')
    assert.deepEqual(state.activeBindings.value.map(r=>r.cloud_resource_id),[304]); assert.deepEqual(candidates,[])
    const refs = [...fs.readFileSync(file,'utf8').matchAll(/<AssetReference\b[^>]*:resource-id="([^"]+)"/g)].map(m=>m[1])
    assert.deepEqual(refs,['row.cloud_resource_id','row.cloud_resource_id'])
    state.applicationId.value=5; await new Promise(setImmediate); state.tab.value='reconciliation'; await new Promise(setImmediate)
    assert.deepEqual(route.query,{app_id:'5',tab:'reconciliation',ref:'test'})
    await router.push('/assets?resource_id=304'); router.back(); await new Promise(setImmediate)
    assert.equal(state.applicationId.value,5); assert.equal(state.tab.value,'reconciliation')
    const count=bindingReads.length
    await router.replace('/apps?app_id=999&tab=bogus'); await vue.nextTick()
    assert.equal(state.applicationId.value,null); assert.equal(state.tab.value,'components'); assert.equal(bindingReads.length,count)
    await router.replace('/apps?app_id=9&tab=bindings&billing_cycle=2026-06')
    await vue.nextTick()
    assert.equal(state.costCycle.value,'2026-06')
    state.bindingDialog.value=true; await vue.nextTick(); assert.deepEqual(candidates,[1])
    console.log('Application binding IDs, confirmed count, scoped selection, return route and lazy candidates passed')
  } finally { scope.stop() }
}
main().catch(err=>{console.error(err);process.exitCode=1})
