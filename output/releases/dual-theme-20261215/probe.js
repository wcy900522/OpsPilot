import {createApp,h,ref,computed} from 'vue'
import {createPinia} from 'pinia'
import {createRouter,createMemoryHistory} from 'vue-router'
import ElementPlus,{ElTable,ElTableColumn,ElTag,ElButton} from 'element-plus'
import 'element-plus/dist/index.css'
import '/src/styles/index.css'
import Layout from '/src/layouts/DefaultLayout.vue'
import BaseChart from '/src/components/BaseChart.vue'
import Editor from '/src/components/knowledge/KnowledgeEditor.vue'
import * as echarts from 'echarts'
import {initializeUiPreferences,useUiPreferences} from '/src/composables/useUiPreferences.ts'
import {chartPalette,token} from '/src/utils/chart-policy.ts'
initializeUiPreferences()
const {theme,setTheme}=useUiPreferences()
const draft=ref('')
const rows=computed(()=>['--color-primary','--bg-container','--text-primary'].map(name=>({name,value:token(name)})))
const option=computed(()=>({legend:{},dataZoom:[{type:'inside'}],xAxis:{type:'category',data:rows.value.map(r=>r.name)},yAxis:{type:'value'},series:['R','G','B'].map((name,i)=>({name,type:'bar',itemStyle:{color:chartPalette()[i]},data:rows.value.map(r=>parseInt(r.value.slice(1).replace(/^fff$/,'ffffff').slice(i*2,i*2+2),16))}))}))
const chart=()=>echarts.getInstanceByDom(document.querySelector('.base-chart'))
window.prepare=()=>{chart().dispatchAction({type:'legendUnSelect',name:'G'});chart().dispatchAction({type:'dataZoom',start:10,end:95})}
window.toggle=()=>setTheme(theme.value==='dark'?'light':'dark')
window.state=()=>{
 const opt=chart().getOption(),canvas=document.querySelector('canvas')
 return {color:opt.series[0].itemStyle.color,selected:opt.legend[0].selected.G,zoom:opt.dataZoom[0].start,count:document.querySelectorAll('[_echarts_instance_]').length,canvas:canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data.some(x=>x>0)}
}
const sample={render:()=>h('div',{},[
 h('h1','主题组件验证'),h(ElTag,{type:'success'},()=>theme.value),h(ElButton,{type:'danger'},()=>token('--color-danger')),
 h(ElTable,{data:rows.value},()=>[h(ElTableColumn,{prop:'name',label:'变量'}),h(ElTableColumn,{prop:'value',label:'计算值'})]),
 h(BaseChart,{option:option.value,height:'240px'}),h(Editor,{modelValue:draft.value,'onUpdate:modelValue':v=>draft.value=v})
])}
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:sample}]})
createApp(Layout).use(createPinia()).use(router).use(ElementPlus).mount('#app')
