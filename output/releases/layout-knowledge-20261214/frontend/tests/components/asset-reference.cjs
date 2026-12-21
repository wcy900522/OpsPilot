// Read-only fixtures and memory navigation; no production session or resource reads.
const assert=require('node:assert/strict'),fs=require('node:fs'),vue=require('vue')
const {compile}=require('./dashboard-partitions.cjs'),{transformSync}=require('esbuild')
const {createRouter,createMemoryHistory}=require('vue-router')
const {parse,compileTemplate}=require('@vue/compiler-sfc')
const {renderToString}=require('vue/server-renderer')
const flush=()=>new Promise(setImmediate)
function moduleOf(js,requireFn){const m={exports:{}};new Function('module','exports','require',transformSync(js,{format:'cjs'}).code)(m,m.exports,requireFn);return m.exports}
async function main(){
  const router=createRouter({history:createMemoryHistory(),routes:[{path:'/cmdb/assets',name:'Assets',component:{}}]})
  await router.push({name:'Assets',query:{resource_id:'12',resource_type:'ECS'}})
  const route=new Proxy({},{get:(_,k)=>router.currentRoute.value[k]})
  const runtime={...vue,onMounted(){},onBeforeUnmount(){}},reads=[],queue=[]
  const modules={vue:runtime,'vue-router':{useRouter:()=>router,useRoute:()=>route},'@/composables/usePageQuery':moduleOf(fs.readFileSync('src/composables/usePageQuery.js','utf8'),()=>runtime),
    '@/api/resources':{getResource:id=>{reads.push(id);return new Promise((resolve,reject)=>queue.push({resolve,reject}))}}}
  const scope=vue.effectScope(),expose={expose(){}}
  try {
    const s=scope.run(()=>compile('src/views/cmdb/Assets.vue',modules).setup({},expose))
    assert.deepEqual(reads,[12]);assert.equal(s.detailVisible.value,true)
    await s.openDetail({id:13});await vue.nextTick();assert.deepEqual(reads,[12,13]);assert.equal(route.query.resource_type,'ECS')
    queue[1].resolve({id:13,instance_name:'same',cloud_type:'tencent'});await flush();queue[0].resolve({id:12,instance_name:'same',cloud_type:'aliyun'});await flush();assert.equal(s.detail.value.id,13)
    await s.openDetail({id:14});queue[2].reject({response:{status:403}});await flush();assert.match(s.pageQueryState.panel('openDetail').error,/无权/);assert.equal(s.detail.value,null)
    const retry=s.pageQueryState.panel('openDetail').retry();await s.closeDetail();queue[3].resolve({id:14});await retry;assert.equal(s.detail.value,null);assert.equal(s.detailVisible.value,false)
    for(const bad of ['12x','-1','0','9007199254740993',['12','13']]){await router.replace({name:'Assets',query:{resource_id:bad}});await vue.nextTick();assert.equal(s.invalidId.value,true)}
    assert.deepEqual(reads,[12,13,14,14])
    const filename='src/components/common/AssetReference.vue',markup=parse(fs.readFileSync(filename,'utf8')).descriptor.template.content
    const render=moduleOf(compileTemplate({id:'asset',filename,source:markup}).code,()=>vue).render
    for(const [id,allowed,link] of [[12,true,true],[12,false,false],[null,true,false],[0,true,false]]){
      const props={resourceId:id,label:'sample'}
      const component=compile(filename,{vue,'@/composables/usePermission':{usePermission:()=>({can:p=>p==='cloud_resource:view' && allowed})}})
      const app=vue.createSSRApp({setup:()=>({...props,...component.setup(props,expose)}),render});app.use(router)
      const html=await renderToString(app);assert.equal(html.includes('href="/cmdb/assets?resource_id=12"'),link)
    }
    console.log('asset: exact authorized link, missing FK, cross-provider late result, forbidden retry, close and invalid URL passed')
  }finally{scope.stop()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
