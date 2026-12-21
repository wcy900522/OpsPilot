const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const {transformSync} = require('esbuild')
const {compile} = require('./dashboard-partitions.cjs')

async function check(view, api, method) {
  const stamp='2026-11-30T08:00:00+08:00', reads=[]
  const route=vue.reactive({query:{status:'failed', observed_at:stamp},meta:{}})
  if(method==='listReleases') route.query.rollback_triggered='true'
  const router={replace:({query})=>{route.query=Object.fromEntries(Object.entries(query).filter(([,v])=>v!=null))}}
  let mount
  const modules={vue:{...vue,onMounted:f=>{mount=f},onBeforeUnmount(){}},'vue-router':{useRoute:()=>route,useRouter:()=>router},
    [api]:{[method]:async params=>{reads.push(params);return {items:[],total:0}}},
    '@/composables/usePermission':{usePermission:()=>({can:()=>false})},
    '@/composables/useDeliveryActions':{useDeliveryActions:()=>({})},
    '@/composables/usePageQuery':{usePageQuery:()=>({run:(_,fn)=>fn(()=>true),clear(){}})},
    '@/composables/useAsyncResource':{useAsyncResource:()=>({load(){}})}}
  const mod={exports:{}}
  new Function('module','exports','require',transformSync(fs.readFileSync('src/composables/useListQuery.js','utf8'),{format:'cjs'}).code)(mod,mod.exports,key=>modules[key]);modules['@/composables/useListQuery']=mod.exports
  const scope=vue.effectScope()
  try {
    const s=scope.run(()=>compile(`src/views/${view}.vue`,modules).setup({},{expose(){}}));await mount()
    assert.equal(reads.length,1);assert.equal(reads[0].observed_at,stamp);assert.equal(reads[0].status,'failed')
    if(method==='listReleases')assert.equal(reads[0].rollback_triggered,'true')
    if(s.query) s.query.page=4;else s.page.value=4
    if(s.resetFilters) s.resetFilters();else router.replace({query:{}})
    await vue.nextTick();assert.equal(reads.length,2);assert.equal(reads[1].page,1);assert.equal(reads[1].observed_at,undefined);assert.equal(reads[1].status,undefined);assert.equal(reads[1].rollback_triggered,undefined)
    assert.deepEqual(route.query,{})
  } finally {scope.stop()}
}
async function main(){
  await check('cloud-resource-center/Operations','@/api/cloudResourceCenter','listOperations')
  await check('automation/Executions','@/api/automation','listExecutions')
  await check('cicd/Releases','@/api/cicd','listReleases')
  console.log('Three compiled execution views: first read, snapshot, rollback, filter removal and page reset passed')
}
main().catch(e=>{console.error(e);process.exitCode=1})
