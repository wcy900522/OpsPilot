const assert=require('node:assert/strict'), vue=require('vue')
const {compile}=require('./dashboard-partitions.cjs')
async function main(){
  const pending=[];let dispose
  const modules={vue:{...vue,onBeforeUnmount:f=>{dispose=f}},'@/api/kubernetes':{listResources:(cluster,key,params)=>new Promise((resolve,reject)=>pending.push({cluster,key,params,resolve,reject}))}}
  const props=vue.reactive({clusterId:2,kind:'Pod',namespaced:true,resource:{uid:'a',name:'api',namespace:'east'}})
  const scope=vue.effectScope(), s=scope.run(()=>compile('src/components/kubernetes/ResourceEvents.vue',modules).setup(props,{expose(){}}))
  const flush=()=>new Promise(setImmediate), item=uid=>({regarding_uid:uid,regarding_name:'api',regarding_kind:'Pod',namespace:'east'})
  try{
    assert.deepEqual([pending[0].cluster,pending[0].key,pending[0].params],[2,'events',{namespace:'east',field_selector:'involvedObject.uid=a',limit:200,continue_token:undefined}])
    props.resource={...props.resource,uid:'b'};pending[0].resolve({items:[item('a')]});await flush();assert.deepEqual(s.rows.value,[]);assert.equal(s.loading.value,true)
    pending[1].resolve({items:[item('a'),item('b'),{...item('b'),namespace:'west'},{...item('b'),regarding_kind:'Service'}],continue_token:'page2'});await flush()
    assert.deepEqual(s.rows.value,[item('b')]);s.load();assert.equal(pending[2].params.continue_token,'page2');pending[2].reject({response:{status:403}});await flush()
    assert.match(s.error.value,/无权/);assert.deepEqual(s.rows.value,[]);assert.equal(s.cursor.value,'')
    s.load();pending[3].resolve({items:[]});await flush();assert.equal(s.error.value,'');assert.equal(s.loading.value,false)
    props.resource={name:'api',namespace:'east'};assert.equal(pending.length,4);assert.equal(s.identified.value,false)
    props.resource={name:'api',uid:'c'};assert.equal(pending.length,4);props.resource.namespace='west';assert.equal(pending[4].params.namespace,'west')
    dispose();pending[4].resolve({items:[{...item('c'),namespace:'west'}]});await flush();assert.deepEqual(s.rows.value,[])
  }finally{scope.stop()}
  console.log('Kubernetes events: scoped UID, replacement, continuation, revoked access, missing identity, late results passed')
}
main().catch(e=>{console.error(e);process.exitCode=1})
