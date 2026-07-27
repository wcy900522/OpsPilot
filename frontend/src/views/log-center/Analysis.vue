<template>
  <div class="page">
    <div class="head"><div><h2>日志分析</h2><p>基于真实 Provider 检索结果做趋势和排行分析</p></div><el-button type="primary" :icon="Search" @click="loadData">加载</el-button></div>
    <section class="panel">
      <el-empty v-if="!providers.length" description="暂无日志Provider，配置后可进行日志分析" />
      <el-table v-else :data="providers">
        <el-table-column prop="name" label="Provider" min-width="180" />
        <el-table-column prop="provider_type" label="类型" width="110" />
        <el-table-column prop="status" label="状态" width="120" />
      </el-table>
    </section>
  </div>
</template>
<script setup>
import { onMounted, ref } from 'vue'
import { Search } from '@element-plus/icons-vue'
import * as api from '@/api/logCenter'
const providers = ref([])
async function loadData(){ const data = await api.listProviders({ page_size: 100 }); providers.value = data?.items || [] }
onMounted(loadData)
</script>
<style scoped>
.page{color:var(--text-secondary)}.head{display:flex;justify-content:space-between;gap:16px;margin-bottom:16px}h2{margin:0;font-size:22px}p{margin:6px 0 0;color:var(--text-tertiary)}.panel{padding:16px;border:1px solid var(--border-color);border-radius:8px;background:var(--bg-container)}:deep(.el-table){--el-table-bg-color:var(--bg-container);--el-table-tr-bg-color:var(--bg-container);--el-table-header-bg-color:var(--bg-container-strong);--el-table-border-color:var(--border-color);color:var(--text-secondary)}
</style>
