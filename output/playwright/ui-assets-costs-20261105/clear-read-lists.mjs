// Clear only array refs that a reader itself replaces; exports and streams stay intact.
import fs from 'node:fs'
import path from 'node:path'
import {createRequire} from 'node:module'
const require=createRequire(path.resolve('frontend/package.json'))
const {parse}=require('@vue/compiler-sfc'),{parse:parseJs}=require('@babel/parser'),MagicString=require('magic-string')
const coverage=JSON.parse(fs.readFileSync('output/playwright/ui-assets-costs-20261105/coverage.json'))
let changed=0
function walk(node,visit){if(!node||typeof node!=='object')return;visit(node);for(const[k,v]of Object.entries(node)){if(['loc','extra','comments'].includes(k))continue;if(Array.isArray(v))v.forEach(x=>walk(x,visit));else if(v&&typeof v==='object')walk(v,visit)}}
for(const[name,record]of Object.entries(coverage.pages)){
 if(record.stage!=='phase5')continue
 const filename='frontend/src/views/'+name,source=fs.readFileSync(filename,'utf8'),sfc=parse(source).descriptor,script=sfc.scriptSetup.content,ast=parseJs(script,{sourceType:'module',plugins:['typescript']}),edit=new MagicString(script),arrays=new Set()
 for(const node of ast.program.body)if(node.type==='VariableDeclaration')for(const d of node.declarations)if(d.id.type==='Identifier'&&d.init?.callee?.name==='ref'&&d.init.arguments?.[0]?.type==='ArrayExpression')arrays.add(d.id.name)
 walk(ast,node=>{
  if(node.type!=='CallExpression'||node.callee?.object?.name!=='pageQueryState'||node.callee?.property?.name!=='run')return
  const callback=node.arguments[1];if(callback?.body?.type!=='BlockStatement')return
  const clears=new Set()
  walk(callback.body,n=>{const lhs=n.type==='AssignmentExpression'&&n.operator==='='?n.left:null;if(lhs?.type==='MemberExpression'&&lhs.property?.name==='value'&&arrays.has(lhs.object?.name))clears.add(lhs.object.name)})
  if(clears.size){edit.appendLeft(callback.body.start+1,'\n'+[...clears].map(name=>name+'.value=[]').join(';')+'\n');changed++}
 })
 fs.writeFileSync(filename,source.slice(0,sfc.scriptSetup.loc.start.offset)+edit.toString()+source.slice(sfc.scriptSetup.loc.end.offset))
}
console.log('Readers clearing replaced list data:',changed)
