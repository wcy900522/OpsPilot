<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>Provider管理</h2>
        <p>展示已接入云厂商、账号数量、资源数量和真实连接健康检查结果。</p>
      </div>
      <div class="actions">
        <el-button :icon="Map" :loading="refreshingRegions" @click="refreshRegionCatalogues">刷新资源区</el-button>
        <el-button :icon="Connection" @click="checkAll">健康检查</el-button>
        <el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button>
      </div>
    </div>
    <section class="panel">
      <el-table v-loading="loading" :data="rows" height="600" empty-text="暂无 Provider">
        <el-table-column prop="name" label="名称" min-width="180" />
        <el-table-column prop="provider_type" label="Provider" width="110" />
        <el-table-column prop="account_count" label="账号数" width="100" />
        <el-table-column prop="region_count" label="资源区" width="100" />
        <el-table-column prop="resource_count" label="资源数" width="100" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }"><el-tag :type="['active', 'available'].includes(row.status) ? 'success' : row.status === 'invalid' ? 'danger' : 'info'">{{ row.status }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="health_message" label="健康信息" min-width="160" show-overflow-tooltip />
        <el-table-column prop="last_checked_at" label="检查时间" width="170" />
      </el-table>
    </section>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Connection, MapLocation as Map, Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'

const loading = ref(false)
const refreshingRegions = ref(false)
const rows = ref([])

async function loadData() {
  loading.value = true
  try {
    rows.value = await api.listProviders()
  } finally {
    loading.value = false
  }
}

async function checkAll() {
  const result = await api.checkProviders({})
  ElMessage.success(`检查完成：${result.items?.length || 0} 个账号`)
  loadData()
}

async function refreshRegionCatalogues() {
  refreshingRegions.value = true
  try {
    const result = await api.refreshRegions()
    const count = Object.values(result).reduce((sum, item) => sum + (item.regions?.length || 0), 0)
    ElMessage.success(`资源区刷新完成：${count} 个`)
    await loadData()
  } finally {
    refreshingRegions.value = false
  }
}

onMounted(loadData)
</script>

<style scoped>
.cloud-page { display: flex; flex-direction: column; gap: 16px; }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.page-head h2 { margin: 0 0 4px; color: var(--text-primary); font-size: 20px; }
.page-head p { margin: 0; color: var(--text-tertiary); }
.actions { display: flex; gap: 10px; }
.panel { border: 1px solid var(--border-color); border-radius: var(--radius-card); background: var(--bg-container); padding: 16px; }
</style>
