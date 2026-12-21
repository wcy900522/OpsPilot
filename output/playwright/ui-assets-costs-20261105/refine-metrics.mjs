import fs from 'node:fs'
import path from 'node:path'
import {createRequire} from 'node:module'
const require=createRequire(path.resolve('frontend/package.json'))
const {parse}=require('@vue/compiler-sfc'),{baseParse}=require('@vue/compiler-dom'),MagicString=require('magic-string')
const coverage=JSON.parse(fs.readFileSync('output/playwright/ui-assets-costs-20261105/coverage.json'))
for(const[name,record]of Object.entries(coverage.pages)){
 if(record.stage!=='phase5')continue
 const filename='frontend/src/views/'+name,source=fs.readFileSync(filename,'utf8'),sfc=parse(source).descriptor,template=sfc.template.content,ast=baseParse(template),edit=new MagicString(template)
 function walk(node,metrics=false){
  const classes=node.props?.find(p=>p.type===6&&p.name==='class')?.value?.content||''
  metrics ||= /workflow-strip|efficiency-rail|quality-grid|metrics|summary|stat-grid/.test(classes)
  if(metrics)for(const child of node.children||[]){if(child.type===5&&/item\.count|item\.value|card\.value|quality\[/.test(child.content.content)&&!child.content.content.includes('pageQueryState'))edit.overwrite(child.loc.start.offset,child.loc.end.offset,'{{ pageQueryState.display('+child.content.content+') }}')}
  node.children?.forEach(child=>walk(child,metrics))
 }
 walk(ast)
 fs.writeFileSync(filename,source.slice(0,sfc.template.loc.start.offset)+edit.toString()+source.slice(sfc.template.loc.end.offset))
}
console.log('Guarded asset/cost summary values')
