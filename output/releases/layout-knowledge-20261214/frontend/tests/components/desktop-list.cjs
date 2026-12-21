const assert=require('node:assert/strict'), {chromium}=require('playwright')
async function main(){
  const browser=await chromium.launch()
  try{
    const p=await browser.newPage()
    await p.setContent('<style>body{margin:0}main{margin-left:min(15%,224px);padding:14px}</style><main id="app"></main>')
    for(const path of ['node_modules/vue/dist/vue.global.prod.js','node_modules/element-plus/dist/index.full.min.js']) await p.addScriptTag({path})
    for(const path of ['node_modules/element-plus/dist/index.css','src/styles/list-pages.css']) await p.addStyleTag({path})
    await p.evaluate(()=>Vue.createApp({data:()=>({rows:[{name:'inventory-A'}]}),template:`<div class="list-table-body"><el-table class="list-data-table" :data="rows"><el-table-column type="selection" width="48"/><el-table-column prop="name" label="名称" width="240" class-name="list-pinned-identity" label-class-name="list-pinned-identity"/><el-table-column v-for="i in 10" :key="i" :label="String(i)" width="200"/><el-table-column label="操作" width="180" fixed="right"/></el-table></div>`}).use(ElementPlus).mount('#app'))
    for(const [width,height] of [[1280,800],[1366,768],[1440,900],[1920,1080],[375,812]]){
      await p.setViewportSize({width,height});const narrow=width===375
      await p.waitForFunction(n=> (getComputedStyle(document.querySelector('td.list-pinned-identity')).position==='sticky')===!n,narrow)
      await p.locator('.el-scrollbar__wrap').first().evaluate(el=>el.scrollLeft=450)
      await p.waitForFunction(()=>{
        const body=document.querySelector('.el-scrollbar__wrap'), header=document.querySelector('.el-table__header-wrapper')
        return body.scrollLeft>=400 && Math.abs(body.scrollLeft-header.scrollLeft)<2
      },null,{timeout:4000})
      const geometry=await p.evaluate(()=>{const x=sel=>document.querySelector(sel).getBoundingClientRect().left;return [x('td.list-pinned-identity'),x('th.list-pinned-identity'),x('.el-table'),document.documentElement.scrollWidth<=innerWidth]})
      assert(geometry[3]);if(narrow)assert(geometry[0]<geometry[2]);else {assert(Math.abs(geometry[0]-geometry[2])<2);assert(Math.abs(geometry[1]-geometry[2])<2)}
      await p.locator('.el-scrollbar__wrap').first().evaluate(el=>el.scrollLeft=0)
    }
    console.log('desktop identity: header/body stay aligned while scrolling; 4 PC widths and mobile fallback passed')
  }finally{await browser.close()}
}main().catch(e=>{console.error(e);process.exitCode=1})
