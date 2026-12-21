// Guard specialised resource and detail readers while preserving their layout.
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
const require=createRequire(path.resolve('frontend/package.json'))
const {parse}=require('@vue/compiler-sfc')
const {parse:parseJs}=require('@babel/parser')
const MagicString=require('magic-string')
const targets={
  'monitoring/Dashboards.vue':{selectDashboard:'widgets.value=[]'},
  'kubernetes/KubernetesResourceExplorer.vue':{refresh:'rows.value=[];nextCursor.value="";remainingItemCount.value=null',openDetail:'detail.value=null'},
  'kubernetes/KubernetesExecAudit.vue':{openDetail:'detail.value=null'},
  'kubernetes/KubernetesArgoCD.vue':{openDetail:'detail.value=null',openRollback:'detail.value=null'},
}
for(const [name,functions] of Object.entries(targets)){
  const file='frontend/src/views/'+name,source=fs.readFileSync(file,'utf8'),sfc=parse(source).descriptor,script=sfc.scriptSetup.content
  const ast=parseJs(script,{sourceType:'module',plugins:['typescript']}),edit=new MagicString(script)
  for(const node of ast.program.body){
    if(node.type!=='FunctionDeclaration'||!functions[node.id?.name])continue
    const key=node.id.name
    if(script.slice(node.body.start,node.body.end).includes("pageQueryState.run('"+key+"'"))continue
    edit.appendLeft(node.body.start+1,`\n return pageQueryState.run('${key}',async _isCurrentQuery=>{\n${functions[key]}\n`)
    edit.appendLeft(node.body.end-1,'\n })\n')
    function walk(n,parent){
      if(!n||typeof n!=='object')return
      if(['ArrowFunctionExpression','FunctionExpression','FunctionDeclaration'].includes(n.type))return
      if(n.type==='CatchClause'){
        const cause=n.param?.name||'queryCause'
        if(!n.param)edit.appendLeft(n.body.start,'(queryCause) ')
        edit.appendLeft(n.body.start+1,`\nif(!_isCurrentQuery())return;pageQueryState.fail('${key}',${cause});\n`)
      }
      if(['VariableDeclaration','ExpressionStatement'].includes(n.type)&&parent?.type==='BlockStatement'){
        const text=script.slice(n.start,n.end)
        if(/\bawait\b/.test(text))edit.appendLeft(n.end,'\nif(!_isCurrentQuery())return;\n')
      }
      for(const [k,v]of Object.entries(n)){if(['loc','extra','comments'].includes(k))continue;if(Array.isArray(v))v.forEach(x=>walk(x,n));else if(v&&typeof v==='object')walk(v,n)}
    }
    walk(node.body,node)
  }
  fs.writeFileSync(file,source.slice(0,sfc.scriptSetup.loc.start.offset)+edit.toString()+source.slice(sfc.scriptSetup.loc.end.offset))
}
console.log('Guarded specialised resource/detail readers:',Object.keys(targets).length)
