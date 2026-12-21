<template>
 <div class="kc-editor">
  <div class="kc-editor-tools"><el-radio-group v-model="mode" size="small" @change="switchMode"><el-radio-button value="markdown">Markdown</el-radio-button><el-radio-button value="visual">可视化</el-radio-button></el-radio-group><span class="kc-muted">Markdown 为统一内容源</span><el-button size="small" @click="undo" :disabled="historyIndex<1">撤销</el-button><el-button size="small" @click="redo" :disabled="historyIndex>=history.length-1">重做</el-button><el-button size="small" @click="fileInput.click()">导入 Markdown</el-button><el-button size="small" @click="exportMarkdown('知识草稿',modelValue)">导出 Markdown</el-button><el-button size="small" @click="$emit('upload')">图片 / 附件</el-button></div>
  <input ref="fileInput" type="file" accept=".md,.markdown,text/markdown" class="kc-visually-hidden" @change="importFile">
  <div v-if="mode==='markdown'" class="kc-editor-split"><el-input ref="source" :model-value="modelValue" type="textarea" :rows="28" resize="vertical" aria-label="Markdown 正文" spellcheck="false" @update:model-value="input" /><div class="kc-editor-preview"><span class="kc-muted">实时预览</span><KnowledgeMarkdown :markdown="modelValue" draft /></div></div>
  <div v-show="mode==='visual'" ref="visualHost" class="kc-visual-host" />
  <el-alert v-if="error" :title="error" type="error" :closable="false" />
 </div>
</template>
<script setup>
import { nextTick,onBeforeUnmount,ref,watch } from 'vue'
import { ElMessage } from 'element-plus'
import Vditor from 'vditor'
import 'vditor/dist/index.css'
import KnowledgeMarkdown from './KnowledgeMarkdown.vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
const { theme } = useUiPreferences()
const editorTheme = () => theme.value === 'light' ? 'classic' : 'dark'
import { exportMarkdown,renderKnowledgeMarkdown } from '@/utils/knowledge-markdown'
const props=defineProps({modelValue:{type:String,default:''}})
const emit=defineEmits(['update:modelValue','upload'])
const mode=ref('markdown'),source=ref(),visualHost=ref(),fileInput=ref(),error=ref(''),history=ref([props.modelValue]),historyIndex=ref(0)
let editor,setting=false,lastRecorded=props.modelValue,destroyed=false
let iconsReady
function loadIcons(){
 if(document.getElementById('vditorIconScript'))return Promise.resolve()
 return iconsReady ||= new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/vditor/dist/js/icons/ant.js';script.onload=()=>{script.id='vditorIconScript';resolve()};script.onerror=()=>{script.remove();iconsReady=null;reject(new Error('编辑器图标加载失败'))};document.head.appendChild(script)})
}
function input(value){if(value!==lastRecorded){history.value=history.value.slice(0,historyIndex.value+1);history.value.push(value);if(history.value.length>50)history.value.shift();historyIndex.value=history.value.length-1;lastRecorded=value}emit('update:modelValue',value)}
function undo(){if(historyIndex.value>0){historyIndex.value--;replace(history.value[historyIndex.value])}}
function redo(){if(historyIndex.value<history.value.length-1){historyIndex.value++;replace(history.value[historyIndex.value])}}
function replace(value){lastRecorded=value;emit('update:modelValue',value);if(editor){setting=true;editor.setValue(value,true);setting=false}}
async function switchMode(){error.value='';if(mode.value==='markdown'){if(editor)input(editor.getValue());return}await nextTick();if(editor){setting=true;editor.setValue(props.modelValue,true);setting=false;return}
 try{await loadIcons();if(destroyed||mode.value!=='visual')return;editor=new Vditor(visualHost.value,{height:620,mode:'wysiwyg',cache:{enable:false},cdn:'/vditor',lang:'zh_CN',theme:editorTheme(),
 toolbar:['headings','bold','italic','strike','link','|','list','ordered-list','check','quote','line','code','inline-code','|','table','undo','redo'],
 preview:{markdown:{sanitize:true,lazyLoadImage:'/knowledge-image-placeholder.svg',autoSpace:false,fixTermTypo:false,codeBlockPreview:false,mathBlockPreview:false},hljs:{enable:false},transform:()=>renderKnowledgeMarkdown(props.modelValue),render:{media:{enable:false}}},
 image:{isPreview:false},link:{isOpen:false},upload:{handler:()=>{emit('upload');return '请通过知识附件上传入口插入文件'}},
 after:()=>{if(destroyed)return;setting=true;editor.setTheme(editorTheme());editor.setValue(props.modelValue,true);setting=false},input:value=>{if(!setting)input(value)}})}catch{error.value='可视化编辑器加载失败，Markdown 内容已保留';mode.value='markdown'}
}
watch(theme, () => editor?.setTheme(editorTheme()))
watch(()=>props.modelValue,value=>{if(editor&&mode.value==='visual'&&editor.getValue()!==value){setting=true;editor.setValue(value);setting=false}})
async function importFile(event){const file=event.target.files?.[0];if(!file)return;try{if(file.size>524288)throw new Error('Markdown 文件最大 512 KiB');const bytes=await file.arrayBuffer();const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);input(text);replace(text)}catch(e){ElMessage.error(e.message||'文件读取失败')}finally{event.target.value=''}}
onBeforeUnmount(()=>{destroyed=true;editor?.destroy()})
defineExpose({insert(value){input(props.modelValue+'\n'+value+'\n')},flush(){if(editor&&mode.value==='visual')input(editor.getValue())}})
</script>
<style scoped>
.kc-editor-tools{display:flex;flex-wrap:wrap;gap:7px;align-items:center;padding:10px 0;border-block:1px solid var(--divider);margin-bottom:12px}.kc-muted{font-size:11px;color:var(--text-tertiary);margin-right:auto}.kc-editor-split{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}.kc-editor-split :deep(textarea){font-family:var(--font-mono);line-height:1.7;font-size:13px;padding:15px}.kc-editor-preview{min-width:0;padding:14px;border:1px solid var(--border-color);border-radius:6px;background:var(--bg-container);max-height:780px;overflow:auto}.kc-visual-host{min-width:0}.kc-visual-host :deep(.vditor){--panel-background-color:var(--bg-container);--textarea-background-color:var(--bg-container);--toolbar-background-color:var(--bg-container-strong);--border-color:var(--border-color)}.kc-visually-hidden{position:absolute;width:1px;height:1px;clip:rect(0,0,0,0)}@media(max-width:1000px){.kc-editor-split{grid-template-columns:1fr}.kc-editor-preview{max-height:400px}}
</style>
