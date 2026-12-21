<template>
 <main class="kc-page">
  <PageHeader title="待我复核" description="只显示与申请人不同、且仍对应当前草稿版本的发布申请。" icon="CircleCheck">
   <template #actions><el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button></template>
  </PageHeader>
  <el-alert v-if="error" type="error" title="复核队列读取失败" :closable="false"><el-button link @click="load">重试</el-button></el-alert>
  <el-table v-loading="loading" :data="result.items" row-key="review_id">
   <el-table-column prop="title" label="待复核文档" min-width="240">
    <template #default="{row}"><router-link :to="`/knowledge/documents/${row.document_id}/edit`">{{row.title}}</router-link><small>v{{row.draft_revision}} 草稿</small></template>
   </el-table-column>
   <el-table-column prop="space_name" label="空间" min-width="150" />
   <el-table-column prop="requester" label="申请人" min-width="150" />
   <el-table-column label="申请时间" min-width="170"><template #default="{row}">{{formatTime(row.requested_at)}}</template></el-table-column>
   <el-table-column label="操作" width="220" fixed="right">
    <template #default="{row}">
     <el-button link type="primary" @click="open(row)">检查草稿</el-button>
     <el-button link type="success" :loading="busy===row.review_id" @click="decide(row,'approved')">批准</el-button>
     <el-button link type="danger" :loading="busy===row.review_id" @click="decide(row,'rejected')">驳回</el-button>
    </template>
   </el-table-column>
   <template #empty><el-empty :description="loading?'':'当前没有待复核申请'" /></template>
  </el-table>
  <el-pagination v-if="result.total>pageSize" v-model:current-page="page" :page-size="pageSize" :total="result.total" layout="prev,pager,next,total" @current-change="load" />
 </main>
</template>
<script setup>
import { onMounted,ref } from 'vue'
import { ElMessage,ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import * as api from '@/api/knowledge'
const page=ref(1),pageSize=20,loading=ref(false),error=ref(false),busy=ref(null),result=ref({items:[],total:0})
const formatTime=value=>value?new Date(value).toLocaleString('zh-CN',{dateStyle:'medium',timeStyle:'short'}):'—'
async function load(){loading.value=true;error.value=false;try{result.value=await api.listPendingPublicationReviews({page:page.value,page_size:pageSize})}catch{error.value=true}finally{loading.value=false}}
function open(row){window.location.assign(`/knowledge/documents/${row.document_id}/edit`)}
async function decide(row,decision){
 let comment=''
 try{
  if(decision==='approved')await ElMessageBox.confirm(`确认批准“${row.title}”的 v${row.draft_revision} 草稿？`,'发布复核',{confirmButtonText:'批准',cancelButtonText:'取消'})
  else{const result=await ElMessageBox.prompt('请说明驳回原因，作者修改后可提交新版本复核。','驳回复核',{inputPattern:/\S+/,inputErrorMessage:'请输入驳回原因',confirmButtonText:'驳回',cancelButtonText:'取消'});comment=result.value}
  busy.value=row.review_id
  await api.decidePublicationReview(row.document_id,row.review_id,{decision,comment})
  ElMessage.success(decision==='approved'?'已批准该草稿版本':'已驳回并记录原因');await load()
 }catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.response?.data?.message||'复核操作失败')}
 finally{busy.value=null}
}
onMounted(load)
</script>
<style scoped>.kc-page{max-width:1440px;margin:auto;padding-bottom:30px}.el-table a{color:var(--color-primary-light);text-decoration:none}.el-table small{display:block;margin-top:4px;color:var(--text-tertiary)}.el-pagination{justify-content:flex-end;margin-top:18px}</style>
