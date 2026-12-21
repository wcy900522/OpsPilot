<template><section><el-skeleton v-if="loading" :rows="4" animated /><el-alert v-else-if="error" title="关联知识读取失败或无访问权限" type="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert><template v-else><p class="kc-related-hint">{{total}} 篇可访问的已发布知识 · 关联不会扩大对象或文档权限</p><DocumentRows :items="items" /><el-pagination v-if="total>10" v-model:current-page="page" :page-size="10" :total="total" layout="prev,pager,next" @current-change="load" /></template></section></template>
<script setup>
import {ref,watch} from 'vue'
import DocumentRows from './KnowledgeDocumentRows.vue'
import {listDocuments} from '@/api/knowledge'
const props=defineProps({kind:{type:String,required:true},targetId:{type:Number,required:true}})
const items=ref([]),total=ref(0),page=ref(1),loading=ref(false),error=ref(false)
let generation=0
async function load(){const current=++generation;loading.value=true;error.value=false;items.value=[];try{const data=await listDocuments({[`${props.kind}_id`]:props.targetId,page:page.value,page_size:10});if(current===generation){items.value=data.items;total.value=data.total}}catch{if(current===generation)error.value=true}finally{if(current===generation)loading.value=false}}
watch(()=>[props.kind,props.targetId],()=>{page.value=1;load()},{immediate:true})
</script>
<style scoped>.kc-related-hint{color:var(--text-tertiary);font-size:12px;margin:14px 0}</style>
