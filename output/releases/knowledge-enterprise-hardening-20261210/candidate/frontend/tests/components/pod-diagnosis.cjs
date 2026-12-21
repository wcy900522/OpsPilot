const assert=require('node:assert/strict'),fs=require('node:fs'),vue=require('vue')
const {parse,compileScript}=require('@vue/compiler-sfc'),{transformSync}=require('esbuild'),{renderToString}=require('vue/server-renderer')
const {compile}=require('./dashboard-partitions.cjs')
async function main(){
  compile('src/views/kubernetes/KubernetesResourceExplorer.vue',{vue})
  const filename='src/components/kubernetes/PodDiagnosis.vue',id='pod-diag'
  const code=compileScript(parse(fs.readFileSync(filename,'utf8'),{filename}).descriptor,{id,inlineTemplate:true}).content
  const mod={exports:{}};new Function('module','exports','require',transformSync(code,{format:'cjs'}).code)(mod,mod.exports,()=>vue)
  const render=(manifest,canLogs)=>{const app=vue.createSSRApp(mod.exports.default,{manifest,canLogs});app.component('ElButton',{template:'<button><slot /></button>'});return renderToString(app)}
  const h=await render({status:{phase:'Pending',conditions:[{type:'Ready',status:'False',reason:'ContainersNotReady'}],initContainerStatuses:[{name:'init',state:{terminated:{reason:'Completed'}},restartCount:0}],containerStatuses:[{name:'api',state:{waiting:{reason:'CrashLoopBackOff'}},restartCount:4}]}},false)
  for(const value of ['Pending','False','ContainersNotReady','Completed','CrashLoopBackOff','重启 0','重启 4','无日志读取权限']) assert(h.includes(value))
  assert(!h.includes('>容器日志<'))
  const empty=await render({},true);assert(empty.includes('尚无容器状态样本'));assert(empty.includes('容器日志'));assert(!empty.includes('重启 0'))
  console.log('pod diagnosis: known failures, init and regular containers, missing samples, zero and log visibility passed')
}
main().catch(e=>{console.error(e);process.exitCode=1})
