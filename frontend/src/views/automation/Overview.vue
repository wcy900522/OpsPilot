<template>
  <div class="page">
    <div class="head"><div><h2>执行统计</h2><p>统计自动化脚本、作业和执行历史</p></div><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></div>
    <el-row :gutter="16">
      <el-col v-for="item in cards" :key="item.key" :xs="12" :sm="8" :lg="5"><section class="tile"><span>{{ item.label }}</span><strong>{{ item.value }}</strong></section></el-col>
    </el-row>
  </div>
</template>
<script setup>
import { computed, onMounted, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/automation'
const overview=ref({})
const cards=computed(()=>[
  {key:'scripts',label:'脚本',value:overview.value.script_count??0},{key:'jobs',label:'作业',value:overview.value.job_count??0},{key:'exec',label:'执行',value:overview.value.execution_count??0},{key:'success',label:'成功',value:overview.value.success_count??0},{key:'failed',label:'失败',value:overview.value.failed_count??0},
])
async function loadData(){ overview.value=await api.getOverview() || {} }
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.tile{min-height:92px;padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container);display:flex;flex-direction:column;justify-content:space-between}.tile span{color:var(--text-tertiary)}.tile strong{font-size:30px;color:var(--text-primary)}
</style>
