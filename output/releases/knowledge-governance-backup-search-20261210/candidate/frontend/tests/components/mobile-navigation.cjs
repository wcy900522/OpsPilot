// Run the real shell and menu in Chromium with a synthetic read-only role.
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const {parse, compileScript, compileStyleAsync} = require('@vue/compiler-sfc')
const {transformSync} = require('esbuild')
const {chromium} = require('playwright')

async function main() {
  const id = 'data-v-shell'
  const compile = filename => {
    const {descriptor} = parse(readFileSync(filename, 'utf8'), {filename})
    return {descriptor, js: transformSync(compileScript(descriptor, {id, inlineTemplate:true}).content, {loader:'ts', format:'cjs'}).code}
  }
  const filename = 'src/layouts/DefaultLayout.vue', shell = compile(filename), menu = compile('src/components/MenuItemRenderer.vue')
  const css = await compileStyleAsync({source:shell.descriptor.styles[0].content, filename, id, scoped:true, preprocessLang:'less'})
  assert.deepEqual(css.errors, [])
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage({viewport:{width:375,height:812}}), errors=[]
    page.on('pageerror', e=>errors.push(e.message)); page.setDefaultTimeout(4500)
    await page.setContent('<div id="app"></div>')
    for(const file of ['vue/dist/vue.global.prod.js','element-plus/dist/index.full.min.js','@element-plus/icons-vue/dist/index.iife.min.js']) await page.addScriptTag({path:`node_modules/${file}`})
    for(const path of ['node_modules/element-plus/dist/index.css','src/styles/tokens.css']) await page.addStyleTag({path})
    await page.addStyleTag({content:`body{margin:0}${css.code}`})
    await page.evaluate(({shell,menu,id})=>{
      const route = Vue.reactive({name:'Dashboard', path:'/dashboard', fullPath:'/dashboard',meta:{title:'平台运营总览'}}), menus = Vue.ref([{id:'/test', path:'/test',title:'允许的应用'}])
      const router = {push:async path=>{route.fullPath=path;route.path=path},resolve:()=>({matched:[]})}
      const modules = {vue:Vue, 'element-plus': ElementPlus,'@element-plus/icons-vue': ElementPlusIconsVue,'vue-router':{useRoute:()=>route,useRouter:()=>router},'@/stores/auth':{useAuthStore:()=>({user:{username:'sample',role:'viewer'}})},'@/composables/useMenus':{useMenus:()=>({visibleMenus:menus,activeTrail:Vue.ref([])})},'@/constants':{DASHBOARD_TITLE:'总览'}}
      const load = code=>{const m={exports:{}};new Function('module','exports','require',code)(m,m.exports,k=>modules[k]);return m.exports.default}
      modules['@/components/MenuItemRenderer.vue']=load(menu)
      const root=load(shell);root.__scopeId=id
      const app=Vue.createApp(root);app.component('RouterView',{render:()=>null});app.config.globalProperties.$router=router;app.use(ElementPlus);app.mount('#app')
    },{shell:shell.js,menu:menu.js,id})
    for(const [width,height] of [[375,812],[390,844],[430,932],[812,375],[1280,800],[1366,768],[1440,900],[1920,1080]]) {
      await page.setViewportSize({width,height})
      if(width<=980) {
        const search=await page.getByRole('button',{name:'搜索菜单'}).boundingBox();assert(search.width>=44 && search.height>=44)
        assert.equal(await page.locator('.workspace-location').innerText(),'平台运营总览')
        const open=page.getByRole('button',{name:'打开导航'}), dialog=page.getByRole('dialog',{name:'工作台导航'})
        await open.click(); await dialog.waitFor(); assert(await dialog.locator('text=允许的应用').isVisible())
        assert(await dialog.evaluate(el=>el.matches(':modal')))
        for(let i=0;i<3;i++) {await page.keyboard.press('Tab');assert(await page.evaluate(()=>document.activeElement===document.body || !!document.activeElement.closest('dialog')))}
        await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'})
        await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='打开导航')
        await open.click();await page.mouse.click(width-5,50);await dialog.waitFor({state:'hidden'})
        await open.click();await dialog.getByRole('menuitem',{name:'允许的应用'}).click();await dialog.waitFor({state:'hidden'})
      } else {
        await page.getByRole('button',{name:'折叠导航'}).click();await page.getByRole('button',{name:'展开导航'}).click()
      }
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    }
    assert.deepEqual(errors,[]);console.log('8 shell viewports: navigation, close, focus return, backdrop, selection, desktop collapse and bounds passed')
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
