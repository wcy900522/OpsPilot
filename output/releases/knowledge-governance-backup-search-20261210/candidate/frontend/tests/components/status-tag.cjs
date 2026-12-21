// Render the actual SFC with deterministic samples; no application session or API.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const {createSSRApp, h} = require('vue')
const {renderToString} = require('vue/server-renderer')
const {parse,compileScript,compileStyle} = require('@vue/compiler-sfc')
const {transformSync} = require('esbuild')
const {chromium} = require('playwright')

async function main() {
  const filename='src/components/common/StatusTag.vue', id='data-v-status'
  const {descriptor, errors}=parse(fs.readFileSync(filename,'utf8'),{filename}); assert.deepEqual(errors,[])
  const script=compileScript(descriptor,{id,inlineTemplate:true}).content
  const mod={exports:{}}
  new Function('module','exports','require',transformSync(script,{format:'cjs'}).code)(mod,mod.exports,require)
  const component=mod.exports.default; component.__scopeId=id
  const css=compileStyle({source:descriptor.styles[0].content,scoped:true,id,filename}); assert.deepEqual(css.errors,[])
  const samples=[['running','运行中','success'],['failed','失败','danger'],['partial','部分成功','warning'],['unknown','未知','info'],['x-vendor','x-vendor','info']]
  const html=await renderToString(createSSRApp({render:()=>h('div',samples.map(([status])=>h(component,{status})))}))
  const browser=await chromium.launch()
  try {
    const page=await browser.newPage()
    const tokens=fs.readFileSync('src/styles/index.css','utf8')
    const palette=fs.existsSync('src/styles/tokens.css')?fs.readFileSync('src/styles/tokens.css','utf8'):tokens
    await page.setContent(`<style>${palette}\n${css.code}</style>${html}`)
    for(const [i,[,label,tone]] of samples.entries()) {
      const badge=page.locator('.status-badge').nth(i)
      assert.equal((await badge.textContent()).trim(),label); assert((await badge.getAttribute('class')).includes(`is-${tone}`))
      assert.equal(await badge.locator('.status-dot').getAttribute('aria-hidden'),'true')
      assert(await badge.evaluate(e=>getComputedStyle(e).backgroundColor!=='rgba(0, 0, 0, 0)'))
    }
    const dot=page.locator('.status-dot').first(), motion=()=>dot.evaluate(el=>getComputedStyle(el).animationName)
    assert.equal(await motion(),'none')
    await page.evaluate(()=>document.documentElement.dataset.decorativeMotion='true')
    assert.notEqual(await motion(),'none'); assert.equal(await page.locator('html').evaluate(el=>getComputedStyle(el).animationName),'none')
    await page.emulateMedia({reducedMotion:'reduce'}); assert.equal(await motion(),'none')
    console.log('5 rendered statuses; work/demo/reduced motion passed')
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
