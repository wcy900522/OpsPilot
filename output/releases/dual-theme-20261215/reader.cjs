const fs=require('fs'),{chromium}=require('./frontend/node_modules/playwright')
const dir=__dirname+'/dist/assets/'
const styles=['index','DefaultLayout','KnowledgeDocument'].map(name=>fs.readFileSync(dir+fs.readdirSync(dir).find(f=>f.startsWith(name+'-')&&f.endsWith('.css')),'utf8'))
const [_,a,b]=styles.map(css=>css.match(/data-v-[a-f0-9]+/)?.[0])
async function run(){
 const browser=await chromium.launch({args:['--disable-dev-shm-usage','--renderer-process-limit=1']})
 try {
 const page=await browser.newPage({offline:true,reducedMotion:'reduce'})
 await page.setContent(`<style>${styles.join('\n')}</style><div class="default-layout" ${a}><aside class="sidebar" ${a}></aside><main class="main-container" ${a}><header class="topbar" ${a}></header><section class="content" ${a}><div class="kc-page kc-reader" ${b}><div class="kc-reading-layout" ${b}><aside class="kc-reading-tree" ${b}></aside><header class="kc-document-header" ${b}></header><article class="kc-reading-body" ${b}></article><aside class="kc-reading-aside" ${b}></aside></div></div></section></main></div>`)
 const rows=[]
 for(const width of [1280,1366,1440,1920,1024,390,320]){
  await page.setViewportSize({width,height:800})
  for(const collapsed of width<980?[true]:[false,true])for(const theme of ['dark','light']){
   const data=await page.evaluate(({collapsed,theme})=>{
    document.documentElement.dataset.theme=theme
    const el=name=>document.querySelector('.'+name),box=name=>el(name).getBoundingClientRect()
    el('sidebar').classList.toggle('collapsed',collapsed)
    return {nav:box('sidebar').width,inset:box('kc-reading-tree').left-box('sidebar').right,tracks:getComputedStyle(el('kc-reading-layout')).gridTemplateColumns,prose:box('kc-reading-body').width,titleDelta:box('kc-document-header').left-box('kc-reading-body').left,overflow:el('content').scrollWidth-el('content').clientWidth}
   },{collapsed,theme});rows.push({width,theme,...data})
  }
 }
 console.table(rows.filter(r=>r.theme==='light'))
 fs.writeFileSync(__dirname+'/evidence/reader.json',JSON.stringify({method:'compiled CSS geometry on empty structural HTML only',rows},null,2))
 if(rows.some(r=>r.overflow>1||r.titleDelta||r.inset>24||r.prose>920||r.width>=1280&&r.prose<760))throw Error('reader geometry')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
