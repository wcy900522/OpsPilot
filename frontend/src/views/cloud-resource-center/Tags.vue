<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>标签管理</h2>
        <p>读取 CMDB 云资源标签统计；批量绑定/解绑需接入云厂商标签 OpenAPI 后开放。</p>
      </div>
      <el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button>
    </div>
    <section class="panel">
      <el-table v-loading="loading" :data="rows" height="620" empty-text="暂无标签数据">
        <el-table-column prop="key" label="标签键" min-width="180" />
        <el-table-column prop="value" label="标签值" min-width="180">
          <template #default="{ row }">{{ row.value || '全部值' }}</template>
        </el-table-column>
        <el-table-column prop="count" label="资源数" width="100" />
      </el-table>
    </section>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'

const loading = ref(false)
const rows = ref([])

async function loadData() {
  loading.value = true
  try {
    rows.value = await api.listTags()
  } finally {
    loading.value = false
  }
}

onMounted(loadData)
</script>

<style scoped>
.cloud-page { display: flex; flex-direction: column; gap: 16px; }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.page-head h2 { margin: 0 0 4px; color: var(--text-primary); font-size: 20px; }
.page-head p { margin: 0; color: var(--text-tertiary); }
.panel { border: 1px solid var(--border-color); border-radius: var(--radius-card); background: var(--bg-container); padding: 16px; }
</style>
