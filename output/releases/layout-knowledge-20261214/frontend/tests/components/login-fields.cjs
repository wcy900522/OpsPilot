// Component interaction test, not an authorized application screenshot or a live login.
const assert=require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {parse,compileScript,compileStyle}=require('@vue/compiler-sfc')
const {transformSync}=require('esbuild')
const {chromium}=require('playwright')
async function main(){
  const filename='src/views/Login.vue',id='data-v-login'
  const {descriptor,errors}=parse(readFileSync(filename,'utf8'),{filename});assert.deepEqual(errors,[])
  const js=transformSync(compileScript(descriptor,{id,inlineTemplate:true}).content,{format:'cjs'}).code
  const css=compileStyle({source:descriptor.styles[0].content,scoped:true,id,filename});assert.deepEqual(css.errors,[])
  const browser=await chromium.launch()
  try {
    const page=await browser.newPage({viewport:{width:375,height:812}})
    const requests=[];await page.route('**/*',r=>{requests.push(r.request().method());return r.abort()})
    await page.setContent('<main id="app"></main>')
    for(const file of ['vue/dist/vue.global.prod.js','element-plus/dist/index.full.min.js','@element-plus/icons-vue/dist/index.iife.min.js']) await page.addScriptTag({path:`node_modules/${file}`})
    await page.addStyleTag({path:'node_modules/element-plus/dist/index.css'});await page.addStyleTag({content:css.code})
    await page.evaluate(({js,id})=>{
      window.attempts=0
      const modules={vue:Vue,'element-plus':ElementPlus,'@element-plus/icons-vue':ElementPlusIconsVue,'vue-router':{useRoute:()=>({query:{}}),useRouter:()=>({})},'@/components/login/LoginBackdrop.vue':{render:()=>null},'@/stores/auth':{useAuthStore:()=>({login:async()=>{window.attempts++;throw {response:{data:{data:{reason:'admin_mfa_required'}}}}}})}}
      const mod={exports:{}};new Function('module','exports','require',js)(mod,mod.exports,k=>modules[k]);mod.exports.default.__scopeId=id
      Vue.createApp(mod.exports.default).use(ElementPlus).mount('#app')
    },{js,id})
    const user=page.getByLabel('用户名',{exact:true}),pass=page.getByLabel('密码',{exact:true}),submit=page.getByRole('button',{name:'登录',exact:true})
    assert.equal(await user.inputValue(),'');assert((await submit.boundingBox()).height>=44)
    await submit.click();await page.waitForFunction(()=>document.activeElement?.id==='login-username')
    for(const el of [user,pass]) {
      await page.waitForFunction(id=>document.getElementById(id)?.textContent?.length>0,await el.getAttribute('aria-describedby'))
      assert.equal(await el.getAttribute('aria-invalid'),'true')
    }
    await user.fill('sample');await submit.click();await page.waitForFunction(()=>document.activeElement?.id==='login-password')
    assert.equal(await page.evaluate(()=>attempts),0)
    await pass.fill('fixture');await submit.click();await page.waitForFunction(()=>document.activeElement?.id==='login-otp')
    await submit.click();await page.locator('#login-otp-error').waitFor();assert.equal(await page.evaluate(()=>attempts),1)
    assert.deepEqual(requests,[]);console.log('Labels, empty account, two error associations, first-invalid focus, MFA challenge, 44px submit; zero network requests')
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
