const assert=require('node:assert/strict'),vue=require('vue')
const {compile}=require('./dashboard-partitions.cjs')
async function main(){
  const reads=[],route=vue.reactive({meta:{k8sResource:'pods'},query:{cluster_id:'99'}})
  const modules={vue:{...vue,onMounted(){},onBeforeUnmount(){}},'vue-router':{useRoute:()=>route},'@/stores/auth':{useAuthStore:()=>({user:{id:1}})},
    '@/composables/usePageQuery':{usePageQuery:()=>({run:(key,fn)=>fn(()=>true),clear(){}})},
    '@/api/kubernetes':{listClusters:async()=>({items:[{id:5}]}),listResources:async(id,key,params)=>{reads.push([id,params.continue_token]);return {items:[],continue_token:params.continue_token ? '' : 'p2'}}}}
  const scope=vue.effectScope()
  try {
    const s=scope.run(()=>compile('src/views/kubernetes/KubernetesResourceExplorer.vue',modules).setup({},{expose(){}}))
    s.refreshSeconds.value=0;await s.loadClusters();await s.refresh(true);assert.equal(s.clusterId.value,null);assert.deepEqual(reads,[]);assert.match(s.loadError.value,/无权/)
    route.query.cluster_id='5';await s.loadClusters();await s.refresh(true);await s.nextPage();assert.equal(s.pageNumber.value,2)
    await s.previousPage();assert.equal(s.pageNumber.value,1);assert.deepEqual(reads,[[5,undefined],[5,'p2'],[5,undefined]])
  }finally{scope.stop()}
  console.log('Kubernetes explorer: unavailable cluster does not fall back; next and previous use exact cursors')
}
main().catch(e=>{console.error(e);process.exitCode=1})
