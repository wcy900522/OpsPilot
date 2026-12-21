// Read-only query contract for the compiled view; no browser credentials or network.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const sfc = require('@vue/compiler-sfc')
const {transformSync} = require('esbuild')

async function main() {
  const filename='src/views/cmdb/SyncTasks.vue', id='sync', source=fs.readFileSync(filename,'utf8')
  const {descriptor,errors}=sfc.parse(source,{filename}); assert.deepEqual(errors,[])
  assert.deepEqual(sfc.compileTemplate({source:descriptor.template.content,filename,id}).errors,[])
  const route=vue.reactive({path:'/cmdb/sync-tasks',query:{account_id:'7',status:'failed',observed_at:'2026-11-01T00:00:00Z'}})
  let mounted; const reads=[]
  const modules={vue:{...vue,onMounted:f=>{mounted=f}},'vue-router':{useRoute:()=>route,useRouter:()=>({replace:r=>{route.query=r.query}})},
    '@/api/syncTasks':{listSyncTasks:async p=>{reads.push(p);return {items:[],total:0}}},'@/api/accounts':{listAccounts:async()=>[]},
    '@/composables/usePageQuery':{usePageQuery:()=>({run:(_key,f)=>f(()=>true)})}}
  const mod={exports:{}}
  new Function('module','exports','require',transformSync(sfc.compileScript(descriptor,{id}).content,{format:'cjs'}).code)(mod,mod.exports,k=>modules[k]??{})
  const scope=vue.effectScope()
  try {
    const state=scope.run(()=>mod.exports.default.setup({}, {expose(){}}));await mounted()
    assert.deepEqual(reads,[{page:1,page_size:20,account_id:7,status:'failed',observed_at:route.query.observed_at}])
    state.page.value=2;state.updateFilter('observed_at',null);await vue.nextTick()
    assert.deepEqual(reads[1],{page:1,page_size:20,account_id:7,status:'failed'})
    route.query={};await vue.nextTick();assert.deepEqual(reads[2],{page:1,page_size:20});assert.equal(reads.length,3)
  } finally {scope.stop()}
  console.log('sync list: initial window, cleared window and direct unfiltered route passed')
}
main().catch(e=>{console.error(e);process.exitCode=1})
