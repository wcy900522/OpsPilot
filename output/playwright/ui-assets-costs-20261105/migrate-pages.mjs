import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
const require=createRequire(path.resolve('frontend/package.json'))
const {parse:parseSfc,compileScript,compileTemplate}=require('@vue/compiler-sfc')
const {baseParse}=require('@vue/compiler-dom')
const {parse:parseJs}=require('@babel/parser')
const MagicString=require('magic-string')
const stage=process.argv[2]
const root='frontend/src/views/'
const evidence='output/playwright/ui-assets-costs-20261105'
const coverage=JSON.parse(fs.readFileSync(`${evidence}/coverage.json`,'utf8'))
const icons={automation:'Operation',cicd:'Connection','log-center':'Document',system:'Setting',monitoring:'Monitor',operations:'Monitor',kubernetes:'Platform',cmdb:'DataAnalysis',finops:'Coin',applications:'Box'}
const reports=[]
const attr=(node,name)=>node.props?.find(p=>p.type===6&&p.name===name)
const directive=(node,name,arg)=>node.props?.find(p=>p.type===7&&p.name===name&&(!arg||p.arg?.content===arg))
const expr=(node,name)=>directive(node,'bind',name)?.exp?.content
const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('"','&quot;')
function walk(node,visit){if(!node||typeof node!=='object')return;visit(node);for(const [key,value]of Object.entries(node)){if(['loc','extra','comments','tokens'].includes(key))continue;if(Array.isArray(value))value.forEach(child=>walk(child,visit));else if(value&&typeof value==='object')walk(value,visit)}}
function elements(node){const result=[];function visit(n){if(n.type===1)result.push(n);n.children?.forEach(visit)}visit(node);return result}
function textExpression(node){return (node.children||[]).filter(n=>[2,5].includes(n.type)).map(n=>n.type===2?JSON.stringify(n.content):`(${n.content.content})`).join(' + ')||"''"}
for(const [name,record]of Object.entries(coverage.pages)){
 if(record.stage!==stage||record.status!=='pending')continue
 const filename=root+name,source=fs.readFileSync(filename,'utf8'),sfc=parseSfc(source,{filename}).descriptor
 if(!sfc.scriptSetup||!sfc.template){reports.push({name,skipped:'requires manual review'});continue}
 const script=sfc.scriptSetup.content,ast=parseJs(script,{sourceType:'module',plugins:['typescript','jsx']})
 const changes=new MagicString(script)
 const readers=[]
 const candidates=[]
 for(const n of ast.program.body){
   if(n.type==='FunctionDeclaration'&&n.async&&/^(load|fetch|query|search|refreshData|refreshStats|getData|reload|runSearch)/.test(n.id?.name||''))candidates.push([n.id.name,n])
   if(n.type==='VariableDeclaration')for(const d of n.declarations){if(d.id.type==='Identifier'&&/^(load|fetch|query|search|refreshData|refreshStats|getData|reload|runSearch)/.test(d.id.name)&&d.init?.async&&['ArrowFunctionExpression','FunctionExpression'].includes(d.init.type))candidates.push([d.id.name,d.init])}
 }
 for(const [key,n]of candidates){
   if(n.body.type!=='BlockStatement')continue
   readers.push(key)
   changes.appendLeft(n.body.start+1,`\n  return pageQueryState.run(${JSON.stringify(key)}, async (_isCurrentQuery) => {\n`)
   changes.appendLeft(n.body.end-1,'\n  })\n')
   function visit(n,parent){
     if(!n||typeof n!=='object')return
     if(n!==candidates.find(c=>c[0]===key)?.[1]&&['ArrowFunctionExpression','FunctionExpression','FunctionDeclaration'].includes(n.type))return
     if(n.type==='CatchClause'){
       let param=n.param?.type==='Identifier'?n.param.name:null
       if(!n.param){changes.appendLeft(n.body.start,'(queryCause) ');param='queryCause'}
       if(param)changes.appendLeft(n.body.start+1,`\n if (!_isCurrentQuery()) return; pageQueryState.fail(${JSON.stringify(key)}, ${param});\n`)
     }
     if(['VariableDeclaration','ExpressionStatement'].includes(n.type)&&parent?.type==='BlockStatement'){
       let awaiting=false
       function hasAwait(v){if(!v||typeof v!=='object')return;if(v.type==='AwaitExpression')awaiting=true;if(['FunctionExpression','ArrowFunctionExpression','FunctionDeclaration'].includes(v.type))return;for(const [k,x]of Object.entries(v)){if(['loc','extra','comments'].includes(k))continue;if(Array.isArray(x))x.forEach(hasAwait);else if(x&&typeof x==='object')hasAwait(x)}}
       hasAwait(n)
       if(awaiting)changes.appendLeft(n.end,'\n if (!_isCurrentQuery()) return;\n')
     }
     for(const [k,v]of Object.entries(n)){if(['loc','extra','comments'].includes(k))continue;if(Array.isArray(v))v.forEach(c=>visit(c,n));else if(v&&typeof v==='object')visit(v,n)}
   }
   visit(n.body,n)
 }
 // Guard displayed aggregate values, without changing row data or option lists.
 walk(ast.program,n=>{
   if(n.type==='ObjectProperty'&&n.key?.name==='value'&&n.value?.start!=null){const value=script.slice(n.value.start,n.value.end);if(/(?:overview|summary|statistics|stats)\b/.test(value)&&!/pageQueryState/.test(value))changes.overwrite(n.value.start,n.value.end,`pageQueryState.display(${value})`)}
 })
 let template=sfc.template.content
 const tpl=baseParse(template),edits=new MagicString(template),nodes=elements(tpl)
 const pageRoot=tpl.children.find(n=>n.type===1)
 if(!pageRoot)throw new Error(`No root: ${name}`)
 const rootClass=attr(pageRoot,'class')
 if(rootClass)edits.overwrite(rootClass.loc.start.offset,rootClass.loc.end.offset,`class="${esc(rootClass.value.content)} ui-workbench"`)
 else edits.appendLeft(pageRoot.loc.start.offset+1+pageRoot.tag.length,' class="ui-workbench"')
 const imports=new Set(['QueryFeedback','ListEmptyState'])
 const importsEnd=Math.max(0,...ast.program.body.filter(n=>n.type==='ImportDeclaration').map(n=>n.end))
 let header=pageRoot.children?.find(n=>n.type===1&&(n.tag==='PageHeader'||n.tag==='FinOpsPageHeader'||n.tag==='el-page-header'||['head','page-head'].some(c=>attr(n,'class')?.value?.content.split(' ').includes(c))))
 let headerSlot=false
 if(!header){header=nodes.find(n=>n.tag==='template'&&directive(n,'slot','header')&&elements(n).some(c=>c.tag==='h2'));headerSlot=!!header}
 const icon=icons[name.split('/')[0]]||'Document'
 if(['PageHeader','FinOpsPageHeader'].includes(header?.tag)){
   const accent=attr(header,'accent');if(accent)edits.overwrite(accent.loc.start.offset,accent.loc.end.offset,'accent="var(--color-primary)"')
   edits.appendLeft(header.loc.end.offset,'\n    <QueryFeedback :state="pageQueryState" />')
 }else if(header?.tag==='el-page-header'){
   const title=expr(header,'title')||JSON.stringify(attr(header,'title')?.value?.content||'运维管理')
   edits.overwrite(header.loc.start.offset,header.loc.end.offset,`<PageHeader :title="${esc(title)}" icon="${icon}" accent="var(--color-primary)" />\n    <QueryFeedback :state="pageQueryState" />`)
   imports.add('PageHeader')
 }else if(header){
   const descendants=elements(header),h=descendants.find(n=>['h1','h2'].includes(n.tag)),p=descendants.find(n=>n.tag==='p')
   if(h){
     const actions=[]
     function collect(n){if(n===h||n===p)return;if(n.type!==1)return;if(elements(n).includes(h))n.children?.forEach(collect);else if(n.tag==='template'&&directive(n,'slot','header'))n.children?.forEach(collect);else actions.push(template.slice(n.loc.start.offset,n.loc.end.offset))}
     header.children?.forEach(collect)
     const replacement=`<PageHeader :title="${esc(textExpression(h))}"${p?` :description="${esc(textExpression(p))}"`:''} icon="${icon}" accent="var(--color-primary)">${actions.length?`<template #actions>${actions.join('\n')}</template>`:''}</PageHeader>\n    <QueryFeedback :state="pageQueryState" />`
     imports.add('PageHeader')
     if(headerSlot){edits.remove(header.loc.start.offset,header.loc.end.offset);edits.appendLeft(pageRoot.loc.start.offset+template.slice(pageRoot.loc.start.offset).indexOf('>')+1,'\n    '+replacement)}
     else edits.overwrite(header.loc.start.offset,header.loc.end.offset,replacement)
   }
 }else{
   edits.appendLeft(pageRoot.loc.start.offset+template.slice(pageRoot.loc.start.offset).indexOf('>')+1,'\n    <QueryFeedback :state="pageQueryState" />')
 }
 let tableCount=0,pagerCount=0,statusCount=0
 for(const n of nodes){
   if(header&&n.loc.start.offset>=header.loc.start.offset&&n.loc.end.offset<=header.loc.end.offset)continue
   if(n.tag==='el-table'){
     const slot=n.children?.find(c=>c.type===1&&c.tag==='template'&&directive(c,'slot','empty'))
     if(slot){
       const raw=template.slice(slot.loc.start.offset,slot.loc.end.offset),inside=raw.slice(raw.indexOf('>')+1,raw.lastIndexOf('</'))
       edits.overwrite(slot.loc.start.offset,slot.loc.end.offset,`<template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>${inside}</template></template>`)
     }else{
       const title=expr(n,'empty-text')||JSON.stringify(attr(n,'empty-text')?.value?.content||'暂无记录')
       const offset=n.loc.end.offset-template.slice(n.loc.start.offset,n.loc.end.offset).match(/<\/el-table\s*>$/)[0].length
       edits.appendLeft(offset,`<template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="${esc(title)}" @retry="pageQueryState.retry" /></template>`)
     }
     const load=directive(n,'loading');if(load?.exp)edits.overwrite(load.exp.loc.start.offset,load.exp.loc.end.offset,`(${load.exp.content}) || pageQueryState.loading`)
     tableCount++
   }
   if(n.tag==='el-pagination'){
     const page=directive(n,'model','current-page')?.exp?.content||expr(n,'current-page')
     const size=directive(n,'model','page-size')?.exp?.content||expr(n,'page-size')
     const total=expr(n,'total')
     const current=directive(n,'on','current-change')?.exp?.content||directive(n,'on','change')?.exp?.content
     const changeSize=directive(n,'on','size-change')?.exp?.content||directive(n,'on','change')?.exp?.content||current
     if(page&&size&&total&&current){
       function call(handler){return /^[A-Za-z_$][\w.$]*$/.test(handler)?`${handler}(value)`:/=>/.test(handler)?`(${handler})(value)`:`(${handler})`}
       const originalSizes=expr(n,'page-sizes')
       const replacement=`<ListPagination :page="${esc(page)}" :page-size="${esc(size)}" :total="pageQueryState.error ? null : (${esc(total)})"${originalSizes?` :page-sizes="${esc(originalSizes)}"`:''} :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { ${esc(page)} = value; ${esc(call(current))} }" @size-change="value => { ${esc(size)} = value; ${esc(page)} = 1; ${esc(call(changeSize))} }" />`
       edits.overwrite(n.loc.start.offset,n.loc.end.offset,replacement);imports.add('ListPagination');pagerCount++
     }
   }
   if(n.tag==='el-table-column'&&['status','approval_status','sync_status'].includes(attr(n,'prop')?.value?.content)&&!n.children?.some(c=>c.type===1)){
     const raw=template.slice(n.loc.start.offset,n.loc.end.offset),prop=attr(n,'prop').value.content
     if(raw.trim().endsWith('/>')){edits.overwrite(n.loc.start.offset,n.loc.end.offset,raw.replace(/\s*\/>$/,`><template #default="{row}"><StatusTag :status="row.${prop}" /></template></el-table-column>`));imports.add('StatusTag');statusCount++}
   }
   if(n.tag==='el-empty'&&!nodes.some(t=>t.tag==='el-table'&&n.loc.start.offset>t.loc.start.offset&&n.loc.end.offset<t.loc.end.offset)){
     const description=directive(n,'bind','description')||attr(n,'description')
     if(description){const original=description.type===7?description.exp?.content:JSON.stringify(description.value?.content||'暂无数据');edits.overwrite(description.loc.start.offset,description.loc.end.offset,`:description="pageQueryState.error ? '数据读取失败，请重新读取' : (${esc(original)})"`)}
   }
 }
 // Interpolated summary statistics must not display false zeros after failures.
 for(const n of tpl.children){/* aggregate interpolation updates are applied below on the edited template */}
 let updatedTemplate=edits.toString().replace(/\{\{\s*([^{}]*\b(?:summary|overview|statistics|stats)\.[^{}]*?)\s*\}\}/g,(raw,value)=>value.includes('pageQueryState')?raw:`{{ pageQueryState.display(${value.trim()}) }}`)
 let imported='\nimport { usePageQuery } from \'@/composables/usePageQuery\'\n'
 for(const component of imports){if(!ast.program.body.some(n=>n.type==='ImportDeclaration'&&n.specifiers.some(s=>s.local.name===component)))imported+=`import ${component} from '@/components/common/${component}.vue'\n`}
 imported+='const pageQueryState = usePageQuery()\n'
 changes.appendLeft(importsEnd,imported)
 const updatedScript=changes.toString()
 const output=source.slice(0,sfc.template.loc.start.offset)+updatedTemplate+source.slice(sfc.template.loc.end.offset,sfc.scriptSetup.loc.start.offset)+updatedScript+source.slice(sfc.scriptSetup.loc.end.offset)
 const parsed=parseSfc(output,{filename});if(parsed.errors.length)throw parsed.errors[0]
 const compiled=compileScript(parsed.descriptor,{id:filename})
 const checked=compileTemplate({source:parsed.descriptor.template.content,filename,id:filename,compilerOptions:{bindingMetadata:compiled.bindings}})
 if(checked.errors.length)throw new Error(`${name}: ${checked.errors.join('; ')}`)
 fs.writeFileSync(filename,output)
 record.status='implemented_pending_verification'
 reports.push({name,readers,tables:tableCount,pagination:pagerCount,statusColumns:statusCount,header:header?.tag||'none'})
}
fs.writeFileSync(`${evidence}/${stage}-migration.json`,JSON.stringify(reports,null,2)+'\n')
fs.writeFileSync(`${evidence}/coverage.json`,JSON.stringify(coverage,null,2)+'\n')
console.log(JSON.stringify(reports))
