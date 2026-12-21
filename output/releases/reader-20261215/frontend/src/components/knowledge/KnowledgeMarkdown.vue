<template><article ref="host" class="knowledge-markdown" v-html="html" @click="click" /><p v-if="fileError" role="alert" class="kc-file-error">部分附件无法读取，请检查权限或刷新重试。</p></template>
<script setup>
import { computed,nextTick,onBeforeUnmount,ref,watch } from 'vue'
import { ElMessage } from 'element-plus'
import request from '@/api/request'
import { renderKnowledgeMarkdown } from '@/utils/knowledge-markdown'
import { attachmentId } from './shared'
const props=defineProps({markdown:{type:String,default:''},draft:Boolean,version:Number})
const host=ref(),fileError=ref(false),html=computed(()=>renderKnowledgeMarkdown(props.markdown))
let urls=[],generation=0
function cleanup(){urls.forEach(URL.revokeObjectURL);urls=[]}
watch(()=>[props.markdown,props.draft,props.version],async()=>{const current=++generation;cleanup();fileError.value=false;await nextTick();if(!host.value)return
  host.value.querySelectorAll('pre').forEach(pre=>{pre.querySelectorAll('.kc-code-copy').forEach(node=>node.remove());const button=document.createElement('button');button.type='button';button.className='kc-code-copy';button.textContent='复制代码';pre.append(button)})
  host.value.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach((h,i)=>{h.id=`kc-heading-${i}`})
  // Detach src in the renderer before injecting HTML; never make unauthenticated image requests.
  for(const img of host.value.querySelectorAll('img[data-kc-file]')){const id=img.dataset.kcFile;try{const blob=await request.get(`/knowledge/attachments/${id}`,{responseType:'blob',params:{draft:props.draft||undefined,version:props.version,inline:true}});if(current!==generation)return;const url=URL.createObjectURL(blob);urls.push(url);img.src=url}catch{if(current===generation)fileError.value=true}}
},{immediate:true,flush:'post'})
async function click(event){const button=event.target.closest('.kc-code-copy');if(button){try{await navigator.clipboard.writeText(button.parentElement.querySelector('code').textContent);button.textContent='已复制'}catch{ElMessage.error('无法访问剪贴板，请手动复制')}return}
const link=event.target.closest('a');if(!link)return;const id=attachmentId(link.getAttribute('href'));if(!id)return;event.preventDefault();try{const blob=await request.get(`/knowledge/attachments/${id}`,{responseType:'blob',params:{draft:props.draft||undefined,version:props.version}});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=link.textContent||'附件';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch{fileError.value=true}}
onBeforeUnmount(()=>{generation++;cleanup()})
</script>
<style>
.knowledge-markdown{color:var(--text-primary);line-height:1.85;overflow-wrap:anywhere;font-size:14px}.knowledge-markdown h1,.knowledge-markdown h2,.knowledge-markdown h3,.knowledge-markdown h4{line-height:1.4;margin:1.6em 0 .6em;scroll-margin-top:80px}.knowledge-markdown h1{font-size:1.8em}.knowledge-markdown h2{font-size:1.45em;border-bottom:1px solid var(--divider);padding-bottom:.4em}.knowledge-markdown h3{font-size:1.2em}.knowledge-markdown a{color:var(--color-primary-light)}.knowledge-markdown blockquote{border-left:3px solid var(--color-primary);margin:1em 0;padding:.3em 1em;color:var(--text-secondary);background:var(--surface-muted)}.knowledge-markdown pre{position:relative;overflow:auto;padding:42px 16px 16px;background:var(--bg-page-muted);border:1px solid var(--border-color);border-radius:6px;line-height:1.6}.knowledge-markdown code{font-family:var(--font-mono);font-size:.9em}.knowledge-markdown :not(pre)>code{background:var(--surface-highlight);padding:.14em .34em;border-radius:3px}.kc-code-copy{position:absolute;right:8px;top:8px;border:1px solid var(--border-color);background:var(--bg-container);color:var(--text-secondary);border-radius:4px;padding:3px 8px;cursor:pointer;font-size:11px}.knowledge-markdown table{border-collapse:collapse;width:100%;margin:1em 0;display:block;overflow:auto}.knowledge-markdown th,.knowledge-markdown td{border:1px solid var(--border-color);padding:7px 10px;text-align:left}.knowledge-markdown th{background:var(--bg-container-strong)}.knowledge-markdown img{max-width:100%;max-height:680px;border-radius:4px}.kc-file-error{color:var(--color-danger);font-size:12px}.knowledge-markdown .hljs-keyword,.knowledge-markdown .hljs-built_in{color:var(--color-primary)}.knowledge-markdown .hljs-string{color:var(--color-success)}.knowledge-markdown .hljs-comment{color:var(--text-tertiary)}.knowledge-markdown .hljs-number{color:var(--color-warning)}
</style>
