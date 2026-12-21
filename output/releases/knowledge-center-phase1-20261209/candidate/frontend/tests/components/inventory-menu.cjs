// Navigation contract only: no browser session, credentials or API requests.
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const {transformSync}=require('esbuild')
const {createRouter,createMemoryHistory}=require('vue-router')
const {computed}=require('vue')

function evaluate(src, modules) {
  const module={exports:{}}
  vm.runInNewContext(transformSync(src,{loader:'ts',format:'cjs'}).code,{
    module,exports:module.exports,require:key=>{assert(Object.hasOwn(modules,key),key);return modules[key]},
  })
  return module.exports
}
const src=fs.readFileSync('src/router/index.ts','utf8')
// Evaluate only the declarations. Lazy views are never loaded and guards never run.
const config=src.slice(src.indexOf('// Views'),src.indexOf('const router = createRouter')).replace(/^import Login .*$/m,'const Login = {}')
const {routes}=evaluate(`const DASHBOARD_TITLE='Dashboard';\n${config}\nexport {routes}`,{})
const router=createRouter({history:createMemoryHistory(),routes})
const target=router.resolve('/cloud-resource-center/resources')
assert.equal(target.name,'CloudResources');assert.equal(Array.from(target.meta.permissions).join(','),'cloud_resource:view')
for(const [slug,type] of [['ecs','ECS'],['rds','RDS'],['redis','REDIS'],['vpc','VPC'],['lb','LB']]) {
  assert.equal(router.resolve('/cloud-resource-center/'+slug).meta.resourceType,type)
}
for(const allowed of [true,false]) {
  const {useMenus}=evaluate(fs.readFileSync('src/composables/useMenus.ts','utf8'),{
    vue:{computed},'vue-router':{useRoute:()=>target,useRouter:()=>router},
    '@/stores/auth':{useAuthStore:()=>({user:{role:'viewer'}})},
    '@/composables/usePermission':{usePermission:()=>({canAny:keys=>allowed&&keys.includes('cloud_resource:view'),isAdmin:computed(()=>false)})},
  })
  const {activeTrail}=useMenus();assert.equal(activeTrail.value.at(-1)?.title,allowed?'全部云资源':undefined)
}
console.log('Inventory route, permission metadata, 5 shortcuts and 2 menu roles passed')
