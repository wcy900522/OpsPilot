<template>
  <div class="monitoring-page">
    <div class="page-head">
      <div>
        <h2>监控设置</h2>
        <p>管理 Prometheus 与 AlertManager 数据源，执行真实连接测试和同步任务</p>
      </div>
      <el-button :icon="Plus" type="primary" @click="openDialog()">新增数据源</el-button>
    </div>

    <section class="panel">
      <el-table v-loading="loading" :data="rows" empty-text="暂无数据源">
        <el-table-column prop="name" label="名称" min-width="180" />
        <el-table-column prop="datasource_type" label="类型" width="110" />
        <el-table-column prop="base_url" label="地址" min-width="160" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : row.status === 'error' ? 'danger' : 'info'">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="enabled" label="启用" width="120">
          <template #default="{ row }"><el-switch v-model="row.enabled" disabled /></template>
        </el-table-column>
        <el-table-column prop="last_sync_at" label="最近同步" width="170" />
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="[
              { label: '编辑', icon: Edit, type: 'primary', pinned: true, onClick: () => openDialog(row) },
              { label: '测试', icon: MagicStick, onClick: () => test(row) },
              { label: '同步 Targets', icon: Refresh, show: row.datasource_type === 'prometheus', onClick: () => sync(row, 'targets') },
              { label: '同步 Metrics', icon: Refresh, show: row.datasource_type === 'prometheus', onClick: () => sync(row, 'metrics') },
              { label: '同步 Alerts', icon: Refresh, onClick: () => sync(row, 'alerts') },
              { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => remove(row) },
            ]" />
          </template>
        </el-table-column>
      </el-table>
    </section>

    <el-dialog v-model="visible" :title="form.id ? '编辑数据源' : '新增数据源'" width="680px">
      <el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型">
          <el-select v-model="form.datasource_type" :disabled="!!form.id">
            <el-option label="Prometheus" value="prometheus" />
            <el-option label="AlertManager" value="alertmanager" />
          </el-select>
        </el-form-item>
        <el-form-item label="地址"><el-input v-model="form.base_url" placeholder="https://prometheus.example.com" /></el-form-item>
        <el-form-item label="认证方式">
          <el-select v-model="form.auth_type">
            <el-option label="无" value="none" />
            <el-option label="Basic" value="basic" />
            <el-option label="Bearer Token" value="bearer" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.auth_type === 'basic'" label="用户名"><el-input v-model="form.username" /></el-form-item>
        <el-form-item v-if="form.auth_type === 'basic'" label="密码"><el-input v-model="form.password" type="password" show-password placeholder="留空则不更新" /></el-form-item>
        <el-form-item v-if="form.auth_type === 'bearer'" label="Token"><el-input v-model="form.token" type="password" show-password placeholder="留空则不更新" /></el-form-item>
        <el-form-item label="校验TLS"><el-switch v-model="form.verify_tls" /></el-form-item>
        <el-form-item label="启用"><el-switch v-model="form.enabled" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { Plus, Edit, Delete, MagicStick, Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const visible = ref(false)
const rows = ref([])
const form = reactive(defaultForm())

function defaultForm() {
  return { id: null, name: '', datasource_type: 'prometheus', base_url: '', auth_type: 'none', username: '', password: '', token: '', verify_tls: true, enabled: true }
}

function openDialog(row) {
  Object.assign(form, defaultForm(), row || {}, { password: '', token: '' })
  visible.value = true
}

async function loadData() {
  loading.value = true
  try {
    const data = await api.listDatasources({ page_size: 100 })
    rows.value = data?.items || []
  } finally {
    loading.value = false
  }
}

async function save() {
  const payload = { ...form }
  delete payload.id
  if (!payload.password) delete payload.password
  if (!payload.token) delete payload.token
  if (form.id) await api.updateDatasource(form.id, payload)
  else await api.createDatasource(payload)
  ElMessage.success('保存成功')
  visible.value = false
  loadData()
}

async function test(row) {
  await api.testDatasource(row.id)
  ElMessage.success('连接测试成功')
  loadData()
}

async function sync(row, type) {
  const result = type === 'targets' ? await api.syncTargets(row.id) : type === 'metrics' ? await api.syncMetrics(row.id) : await api.syncAlerts(row.id)
  ElMessage.success(`同步完成: ${result.synced ?? 0}`)
  loadData()
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除数据源 ${row.name}？`, '删除数据源', { type: 'warning' })
  await api.deleteDatasource(row.id)
  ElMessage.success('已删除')
  loadData()
}

onMounted(loadData)
</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.panel { padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
