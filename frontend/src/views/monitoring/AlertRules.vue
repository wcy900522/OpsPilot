<template>
  <div class="monitoring-page">
    <div class="page-head">
      <div>
        <h2>告警规则</h2>
        <p>维护自定义 PromQL 告警规则，并通过绑定的数据源进行实时校验</p>
      </div>
      <div class="actions">
        <el-input v-model="keyword" clearable placeholder="搜索规则或PromQL" :prefix-icon="Search" @keyup.enter="loadData" />
        <el-button :icon="Plus" type="primary" @click="openDialog()">新增规则</el-button>
      </div>
    </div>

    <section class="panel">
      <el-table v-loading="loading" :data="rows" empty-text="暂无告警规则">
        <el-table-column prop="name" label="规则名称" min-width="180" />
        <el-table-column prop="severity" label="等级" width="110" />
        <el-table-column prop="duration" label="持续时间" width="110" />
        <el-table-column prop="enabled" label="启用" width="120">
          <template #default="{ row }">
            <el-switch v-model="row.enabled" disabled />
          </template>
        </el-table-column>
        <el-table-column prop="promql" label="PromQL" min-width="160" show-overflow-tooltip />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="[
              { label: '编辑', icon: Edit, type: 'primary', pinned: true, onClick: () => openDialog(row) },
              { label: '测试', icon: MagicStick, onClick: () => testRule(row) },
              { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => remove(row) },
            ]" />
          </template>
        </el-table-column>
      </el-table>
      <div class="pagination">
        <el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total" layout="total, prev, pager, next" @current-change="loadData" />
      </div>
    </section>

    <el-dialog v-model="visible" :title="form.id ? '编辑规则' : '新增规则'" width="720px">
      <el-form label-width="110px">
        <el-form-item label="规则名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="数据源">
          <el-select v-model="form.datasource_id" clearable filterable placeholder="选择Prometheus">
            <el-option v-for="item in datasources" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="规则类型"><el-input v-model="form.rule_type" /></el-form-item>
        <el-form-item label="等级">
          <el-select v-model="form.severity">
            <el-option label="critical" value="critical" />
            <el-option label="warning" value="warning" />
            <el-option label="info" value="info" />
          </el-select>
        </el-form-item>
        <el-form-item label="持续时间"><el-input v-model="form.duration" placeholder="例如 5m" /></el-form-item>
        <el-form-item label="PromQL"><el-input v-model="form.promql" type="textarea" :rows="5" /></el-form-item>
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
import { Plus, Search, Edit, Delete, MagicStick } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const visible = ref(false)
const rows = ref([])
const datasources = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')
const form = reactive(defaultForm())

function defaultForm() {
  return { id: null, datasource_id: null, name: '', rule_type: 'custom', promql: '', duration: '5m', severity: 'warning', enabled: true }
}

function resetForm(row) {
  Object.assign(form, defaultForm(), row || {})
}

async function loadData() {
  loading.value = true
  try {
    const [rules, ds] = await Promise.all([
      api.listAlertRules({ page: page.value, page_size: pageSize.value, keyword: keyword.value || undefined }),
      api.listDatasources({ datasource_type: 'prometheus', page_size: 100 }),
    ])
    rows.value = rules?.items || []
    total.value = rules?.total || 0
    datasources.value = ds?.items || []
  } finally {
    loading.value = false
  }
}

function openDialog(row) {
  resetForm(row)
  visible.value = true
}

async function save() {
  const payload = { ...form }
  delete payload.id
  if (form.id) await api.updateAlertRule(form.id, payload)
  else await api.createAlertRule(payload)
  ElMessage.success('保存成功')
  visible.value = false
  loadData()
}

async function testRule(row) {
  const result = await api.testAlertRule(row.id)
  ElMessage.success(`校验完成: ${result.valid ? '通过' : '未通过'}`)
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除规则 ${row.name}？`, '删除规则', { type: 'warning' })
  await api.deleteAlertRule(row.id)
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
.actions { display: flex; gap: 10px; min-width: min(520px, 100%); justify-content: flex-end; }
.actions .el-input { max-width: 300px; }
.panel { padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.pagination { display: flex; justify-content: flex-end; padding-top: 16px; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
