// Synthetic component fixtures. No application server, credentials or external requests.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const {parse,compileStyle,compileScript} = require('@vue/compiler-sfc')
const {transformSync} = require('esbuild')
const {chromium} = require('playwright')
const {compile} = require('./dashboard-partitions.cjs')

async function main() {
  const reads = []
  const modules = {vue, 'vue-router': {useRoute:()=>({query:{}}), useRouter:()=>({})}, '@/composables/usePermission':{usePermission:()=>({can:()=>false})}, '@/api/monitoring':{listAlerts: async params => {reads.push(params);return {items:[],total:0}}},
    '@/composables/usePageQuery':{usePageQuery:()=>({run:(_k,f)=>f(()=>true)})}, '@/composables/useBusyAction':{useBusyAction:()=>({})}}
  compile('src/views/cloud-resource-center/Resources.vue',modules)
  const scope=vue.effectScope()
  try {
    const state=scope.run(()=>compile('src/views/monitoring/Alerts.vue',modules).setup({}, {expose(){}}))
    state.inspectAlert({id:10,name:'sample',resource_id:23,application_id:null,labels:{application:'guess'}})
    assert.equal(state.detail.value.resource_id,23);assert.equal(state.detail.value.application_id,null)
    assert.equal('labels' in state.detail.value,false)
    state.inspectAlert({id:11,name:'sample'});assert.equal(state.detail.value.id,11);assert.equal(state.detail.value.resource_id,undefined)
    assert.equal(state.selected.value.length,0);assert.equal(reads.length,1)
    await state.loadData();assert.equal(state.detailOpen.value,false);assert.equal(state.detail.value,null)
  } finally {scope.stop()}

  const filename='src/components/common/RecordIdentifier.vue', id='data-v-identity'
  const {descriptor}=parse(fs.readFileSync(filename,'utf8'),{filename})
  const js=transformSync(compileScript(descriptor,{id,inlineTemplate:true}).content,{format:'cjs'}).code
  const css=compileStyle({source:descriptor.styles[0].content,scoped:true,id,filename});assert.deepEqual(css.errors,[])
  const browser=await chromium.launch()
  try {
    const page=await browser.newPage({viewport:{width:375,height:812}}), requests=[]
    await page.route('**/*',r=>{requests.push(r.request().method());return r.abort()})
    await page.setContent('<main id="pilot" style="max-width:225px"></main>')
    for (const file of ['vue/dist/vue.global.prod.js','element-plus/dist/index.full.min.js','@element-plus/icons-vue/dist/index.iife.min.js']) await page.addScriptTag({path:`node_modules/${file}`})
    await page.addStyleTag({path:'node_modules/element-plus/dist/index.css'});await page.addStyleTag({content:css.code})
    const sample='sample-'.repeat(36)
    await page.evaluate(({id,js,sample})=>{
      const mod={exports:{}}; new Function('module','exports','require',js)(mod,mod.exports,k=>({vue:Vue,'element-plus':ElementPlus,'@element-plus/icons-vue':ElementPlusIconsVue})[k]);mod.exports.default.__scopeId=id
      const value=Vue.ref(sample); window.setId=v=>{value.value=v}
      Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async v=>{if(window.deny)throw Error('fixture');window.copied=v}}})
      Vue.createApp({render:()=>Vue.h(mod.exports.default,{label:'事件指纹',value:value.value})}).use(ElementPlus).mount('#pilot')
    },{id,js,sample})
    const button=page.getByRole('button',{name:'复制事件指纹'});await button.focus();await button.press('Enter')
    assert.equal(await page.evaluate(()=>window.copied),sample)
    const box=await button.boundingBox();assert.ok(box.width>=44 && box.height>=44)
    assert.equal(await page.locator('#pilot').evaluate(el=>el.scrollWidth<=el.clientWidth),true)
    await page.evaluate(()=>{window.deny=true});await button.click();assert.equal(await page.evaluate(()=>getSelection().toString()),sample)
    await page.evaluate(()=>window.setId(null));assert.equal(await button.count(),0);assert.equal(await page.locator('code').innerText(),'未获取')
    assert.deepEqual(requests,[])
  } finally {await browser.close()}
  console.log('read-only alert identity, distinct records, 375px keyboard copy/denial/missing ID and zero requests passed')
}
main().catch(e=>{console.error(e);process.exitCode=1})
