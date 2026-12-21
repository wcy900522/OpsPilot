// Exercise the compiled view's setup/watcher and inspect its read requests.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const sfc = require('@vue/compiler-sfc')
const {transformSync} = require('esbuild')
const {createRouter,createMemoryHistory} = require('vue-router')

async function main() {
  const filename='src/views/monitoring/Alerts.vue'
  const {descriptor,errors}=sfc.parse(fs.readFileSync(filename,'utf8'),{filename}); assert.deepEqual(errors,[])
  const template=sfc.compileTemplate({source:descriptor.template.content,id:'alerts',filename}); assert.deepEqual(template.errors,[])
  assert(template.code.includes('firing,active'))
  const router=createRouter({history:createMemoryHistory(),routes:['alerts','environments','events'].map((p,i)=>({path:'/'+p,name:['Alerts','Environments','K8sEvents'][i],component:{}}))})
  await router.push({name:'Alerts',query:{status:'firing,active',severity:'critical,fatal',origin:'dashboard'},hash:'#list'})
  const route=new Proxy({},{get:(_,k)=>router.currentRoute.value[k]}), reads=[], pending=[], perms=vue.ref([])
  const runtime={...vue,onBeforeUnmount(){}}, pq={exports:{}}
  new Function('module','exports','require',transformSync(fs.readFileSync('src/composables/usePageQuery.js','utf8'),{format:'cjs'}).code)(pq,pq.exports,()=>runtime)
  const modules={vue:runtime,'vue-router':{useRoute:()=>route,useRouter:()=>router},'@/api/monitoring':{listAlerts:params=>{reads.push(params);return new Promise(resolve=>pending.push(resolve))}},
    '@/composables/usePermission':{usePermission:()=>({can:key=>perms.value.includes(key)})}, '@/composables/usePageQuery':pq.exports,'@/composables/useBusyAction':{useBusyAction:()=>({})}}
  const settle=()=>new Promise(setImmediate)
  const mod={exports:{}}
  new Function('module','exports','require',transformSync(sfc.compileScript(descriptor,{id:'alerts'}).content,{format:'cjs'}).code)(mod,mod.exports,key=>modules[key]??{})
  const scope=vue.effectScope()
  try {
    const state=scope.run(()=>mod.exports.default.setup({}, {expose(){}}))
    assert.equal(state.status.value,'firing,active');assert.equal(reads.length,1);assert.equal(reads[0].status,'firing,active')
    assert.equal(reads[0].severity,'critical,fatal')
    const row={id:1,application_id:9,cluster_id:7};state.inspectAlert(row);state.selected.value=[row];state.page.value=3
    assert.deepEqual(state.relatedLinks.value,[]);perms.value=['app:read'];assert.deepEqual(state.relatedLinks.value.map(l=>router.resolve(l.to).fullPath),['/environments?app_id=9'])
    perms.value=['k8s:read'];assert.deepEqual(state.relatedLinks.value.map(l=>router.resolve(l.to).fullPath),['/events?cluster_id=7'])
    perms.value=['app:read','k8s:read'];state.inspectAlert({id:2,application_id:-1,cluster_id:null,labels:{application_id:9,cluster_id:7}});assert.deepEqual(state.relatedLinks.value,[])
    await state.setFilter('status','closed');await vue.nextTick()
    assert.equal(route.hash,'#list');assert.equal(route.query.origin,'dashboard');assert.equal(state.detail.value,null);assert.deepEqual(state.selected.value,[])
    assert.equal(reads[1].severity,'critical,fatal')
    assert.equal(reads[1].page,1);assert.equal(reads[1].status,'closed')
    await state.setFilter('severity','');await vue.nextTick();assert.equal(reads[2].severity,undefined);assert.equal(reads.length,3)
    pending[2]({items:[{id:4}],total:1});pending[0]({items:[row],total:8});pending[1]({});await settle()
    assert.deepEqual(state.rows.value,[{id:4}]);assert.equal(state.total.value,1);assert.equal(state.pageQueryState.error,'')
    const invalid=state.loadData();pending[3]({items:[],total:null});await invalid;assert.ok(state.pageQueryState.error);assert.equal(state.total.value,null)
    const retry=state.pageQueryState.retry();pending[4]({items:[],total:0});await retry;assert.equal(state.total.value,0);assert.equal(state.pageQueryState.error,'')
    await state.setFilter('status',undefined);assert.equal(reads[5].status,undefined);pending[5]({items:[],total:0});await settle()
  } finally {scope.stop()}
  console.log('Alert filters, stale reads, exact permitted links, invalid response and zero-result retry passed')
}
main().catch(e=>{console.error(e);process.exitCode=1})
