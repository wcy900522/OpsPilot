const assert=require('node:assert/strict'),fs=require('node:fs'),{chromium}=require('playwright')
const {parse,compileStyle}=require('@vue/compiler-sfc')
async function main(){
  const styles=['StatCard','login/LoginBackdrop','BaseChart'].map(name=>{
    const filename=`src/components/${name}.vue`,s=parse(fs.readFileSync(filename,'utf8')).descriptor.styles[0]
    const compiled=compileStyle({filename,source:s.content,scoped:true,id:'data-v-probe'});assert.deepEqual(compiled.errors,[]);return compiled.code
  })
  const browser=await chromium.launch()
  try{
    const page=await browser.newPage();await page.setContent('<main class="finops-cockpit"><span class="orb-ring" data-v-probe></span><svg><g class="signal-packets" data-v-probe></g><g class="node-aura" data-v-probe></g></svg><div class="base-chart-loading"><span data-v-probe></span></div></main>')
    await page.addStyleTag({path:'src/styles/index.css'});for(const content of styles)await page.addStyleTag({content})
    const modes=()=>page.evaluate(()=>[getComputedStyle(document.querySelector('main'),'::after').animationName,...['.orb-ring','.signal-packets','.node-aura'].map(s=>getComputedStyle(document.querySelector(s)).animationName)])
    const set=enabled=>page.evaluate(v=>document.documentElement.dataset.decorativeMotion=String(v),enabled)
    const off=['none','none','none','none'];await set(false);assert.deepEqual(await modes(),off)
    assert.equal(await page.locator('.base-chart-loading span').evaluate(e=>getComputedStyle(e).animationIterationCount),'infinite')
    await set(true);assert((await modes()).every(v=>v!=='none'));assert.equal(await page.locator('html').evaluate(e=>getComputedStyle(e).animationName),'none')
    await page.emulateMedia({reducedMotion:'reduce'});assert.deepEqual(await modes(),off)
    console.log('Work/demo/system-reduced CSS: four decorative layers, unaffected work-mode spinner and document root passed')
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
