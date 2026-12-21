import fs from 'node:fs'
import path from 'node:path'
import{createRequire}from'node:module'
const require=createRequire(path.resolve('frontend/package.json'))
const{parse}=require('@vue/compiler-sfc'),{parse:parseJs}=require('@babel/parser'),MagicString=require('magic-string')
const files={
 'cloud-resource-center/Overview.vue':{drawTypeChart:'typeOption',drawCloudChart:'cloudOption'},
 'cloud-resource-center/Topology.vue':{render:'graphOption'},
 'monitoring/Overview.vue':{drawChart:'chartOption'},
}
function walk(node,visit){if(!node||typeof node!=='object')return;if(visit(node)===false)return;for(const[k,v]of Object.entries(node)){if(['loc','extra','comments'].includes(k))continue;if(Array.isArray(v))v.forEach(x=>walk(x,visit));else if(v&&typeof v==='object')walk(v,visit)}}
for(const[name,functions]of Object.entries(files)){
 const filename='frontend/src/views/'+name,source=fs.readFileSync(filename,'utf8'),sfc=parse(source).descriptor,script=sfc.scriptSetup.content,ast=parseJs(script,{sourceType:'module'}),edit=new MagicString(script)
 walk(ast,node=>{
  if(node.type==='FunctionDeclaration'&&functions[node.id.name]){
   let option;walk(node.body,n=>{if(n.type==='CallExpression'&&n.callee.property?.name==='setOption')option=script.slice(n.arguments[0].start,n.arguments[0].end)})
   if(!option)throw new Error('Missing chart option: '+name)
   const prefix=node.id.name==='render'?"const graphData=ref({nodes:[],edges:[]})\nconst graphOption=computed(()=>{const{nodes,edges}=graphData.value;const categories=[{name:'application'},{name:'environment'},{name:'resource'}];return (":"const "+functions[node.id.name]+"=computed(()=>("
   edit.overwrite(node.start,node.end,prefix+option+(node.id.name==='render'?')})':'))'));return false
  }
  if(node.type==='FunctionDeclaration'&&['resizeChart','resizeCharts'].includes(node.id.name)){edit.remove(node.start,node.end);return false}
  if(node.type==='ExpressionStatement'&&node.expression.type==='CallExpression'){
   const call=node.expression
   if(call.callee.name==='onBeforeUnmount'){edit.remove(node.start,node.end);return false}
   if(['addEventListener','removeEventListener'].includes(call.callee.property?.name)&&['resizeChart','resizeCharts'].includes(call.arguments[1]?.name)){edit.remove(node.start,node.end);return false}
   if(functions[call.callee.name]){edit.overwrite(node.start,node.end,call.callee.name==='render'?'graphData.value={nodes,edges}':'');return false}
  }
  if(node.type==='VariableDeclaration'&&node.declarations.every(d=>['chart','typeChart','cloudChart','chartRef','typeChartRef','cloudChartRef'].includes(d.id.name))){edit.remove(node.start,node.end);return false}
 })
 let updated=edit.toString().replace(/^import \* as echarts from 'echarts'\n/m,'').replace(', onBeforeUnmount','')
 updated="import BaseChart from '@/components/BaseChart.vue'\n"+updated
 let template=sfc.template.content
 if(name==='cloud-resource-center/Overview.vue'){
  template=template.replace('<div ref="typeChartRef" class="chart chart--type"></div>',`<BaseChart :option="typeOption" height="320px" :loading="pageQueryState.loading" :empty="!!pageQueryState.error || !typeChartData.length" :empty-text="pageQueryState.error ? '资源类型读取失败' : '暂无资源类型'" aria-label="云资源类型分布" />`)
  template=template.replace('<div ref="cloudChartRef" class="chart chart--cloud"></div>',`<BaseChart :option="cloudOption" height="320px" :loading="pageQueryState.loading" :empty="!!pageQueryState.error || !cloudChartData.length" :empty-text="pageQueryState.error ? '厂商覆盖读取失败' : '暂无厂商资源'" aria-label="云厂商资源覆盖" />`)
 }else if(name==='monitoring/Overview.vue')template=template.replace('<div ref="chartRef" class="chart"></div>',`<BaseChart :option="chartOption" height="310px" :loading="pageQueryState.loading" :empty="!!pageQueryState.error || !pageQueryState.hasData" :empty-text="pageQueryState.error ? '监控分布读取失败' : '等待监控数据'" aria-label="监控资源与告警分布" />`)
 else template=template.replace('<div ref="chartRef" class="chart"></div>',`<BaseChart :option="graphOption" height="620px" :loading="pageQueryState.loading" :empty="!!pageQueryState.error || !graphData.nodes.length" :empty-text="pageQueryState.error ? '资源拓扑读取失败' : '暂无资源关系'" aria-label="应用环境与云资源绑定关系" />`)
 if(name==='cloud-resource-center/Topology.vue')updated=updated.replace("import { nextTick, onMounted, reactive, ref }", "import { computed, nextTick, onMounted, reactive, ref }")
 fs.writeFileSync(filename,source.slice(0,sfc.template.loc.start.offset)+template+source.slice(sfc.template.loc.end.offset,sfc.scriptSetup.loc.start.offset)+updated+source.slice(sfc.scriptSetup.loc.end.offset))
}
console.log('Legacy charts now use BaseChart:',Object.keys(files).length)
