<template><el-dialog :model-value="modelValue" title="新建文档" width="500px" @update:model-value="$emit('update:modelValue',$event)"><el-form label-position="top"><el-form-item label="文档标题"><el-input v-model="form.title" maxlength="240" aria-label="文档标题" /></el-form-item><el-form-item label="知识空间"><el-select v-model="form.space_id" aria-label="知识空间" style="width:100%" placeholder="选择有编辑权限的空间"><el-option v-for="s in spaces" :key="s.id" :label="s.name" :value="s.id" :disabled="!s.capabilities.write" /></el-select></el-form-item><el-form-item label="文档模板"><el-select v-model="form.template_id" clearable placeholder="空白文档" style="width:100%"><el-option v-for="t in templates" :key="t.id" :value="t.id" :label="t.name" /></el-select></el-form-item></el-form><p class="kc-muted">新文档以草稿保存，仅有编辑权限的成员可以查看。</p><template #footer><el-button @click="$emit('update:modelValue',false)">取消</el-button><el-button type="primary" :loading="saving" :disabled="!form.space_id||!form.title.trim()" @click="create">创建并编辑</el-button></template></el-dialog></template>
<script setup>
import { reactive,ref,watch } from 'vue'
import { useRouter } from 'vue-router'
import * as api from '@/api/knowledge'
const props=defineProps({modelValue:Boolean,spaceId:Number,folderId:Number,templateId:Number})
const emit=defineEmits(['update:modelValue','created'])
const router=useRouter(),spaces=ref([]),templates=ref([]),saving=ref(false)
const form=reactive({title:'未命名文档',space_id:null,template_id:null})
watch(()=>props.modelValue,async open=>{if(!open)return;form.space_id=props.spaceId||null;form.template_id=props.templateId||null;try{spaces.value=(await api.listSpaces({page_size:100})).items;templates.value=(await api.listTemplates()).items}catch{/* request reports */}},{immediate:true})
async function create(){saving.value=true;try{const doc=await api.createDocument({...form,folder_id:form.space_id===props.spaceId?props.folderId||null:null});emit('created',doc);emit('update:modelValue',false);await router.push(`/knowledge/documents/${doc.id}/edit`)}catch{/* request reports */}finally{saving.value=false}}
</script>
<style scoped>.kc-muted{color:var(--text-tertiary);font-size:12px}</style>
