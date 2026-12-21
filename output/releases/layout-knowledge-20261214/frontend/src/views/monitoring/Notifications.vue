<template>
  <div class="monitoring-page">
    <div class="page-head">
      <div>
        <h2>通知渠道</h2>
        <p>支持 SMTP、企业微信、钉钉、飞书、Webhook 等真实通知通道</p>
      </div>
      <el-button :icon="Plus" type="primary" @click="openDialog()">新增渠道</el-button>
    </div>

    <DataTableCard>
      <el-table class="list-data-table" v-loading="loading" :data="rows" empty-text="暂无通知渠道">
        <el-table-column v-bind="listColumns.name" prop="name" label="名称" />
        <el-table-column prop="channel_type" label="类型" width="110" />
        <el-table-column label="配置" min-width="160">
          <template #default="{ row }">
            <code>{{ JSON.stringify(row.config || {}) }}</code>
          </template>
        </el-table-column>
        <el-table-column prop="enabled" label="启用" width="120">
          <template #default="{ row }"><el-switch v-model="row.enabled" disabled /></template>
        </el-table-column>
        <el-table-column prop="last_test_at" label="最近测试" width="170" />
        <el-table-column prop="last_error" label="错误" width="160" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="[
              { label: '编辑', icon: Edit, type: 'primary', pinned: true, onClick: () => openDialog(row) },
              { label: '测试', icon: MagicStick, onClick: () => test(row) },
              { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => remove(row) },
            ]" />
          </template>
        </el-table-column>
      </el-table>
    </DataTableCard>

    <el-dialog v-model="visible" :title="form.id ? '编辑渠道' : '新增渠道'" width="720px">
      <el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="类型">
          <el-select v-model="form.channel_type">
            <el-option label="SMTP" value="smtp" />
            <el-option label="企业微信" value="wechat_work" />
            <el-option label="钉钉" value="dingtalk" />
            <el-option label="飞书" value="feishu" />
            <el-option label="Webhook" value="webhook" />
            <el-option label="Slack" value="slack" />
            <el-option label="Telegram" value="telegram" />
          </el-select>
        </el-form-item>
        <el-form-item label="配置JSON">
          <el-input v-model="configText" type="textarea" :rows="8" spellcheck="false" />
        </el-form-item>
        <el-form-item label="FinOps预警"><el-switch v-model="finopsBudgetEnabled" active-text="接收预算预警" /></el-form-item>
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
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'
import { Plus, Edit, Delete, MagicStick } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const visible = ref(false)
const rows = ref([])
const configText = ref('{}')
const form = reactive(defaultForm())
const finopsBudgetEnabled = computed({
  get: () => Boolean(form.policy?.finops_budget),
  set: (value) => { form.policy = { ...(form.policy || {}), finops_budget: value } },
})

function defaultForm() {
  return { id: null, name: '', channel_type: 'webhook', enabled: true, policy: null }
}

function openDialog(row) {
  Object.assign(form, defaultForm(), row || {})
  configText.value = JSON.stringify(row?.config || {}, null, 2)
  visible.value = true
}

async function loadData() {
  loading.value = true
  try {
    const data = await api.listNotifications({ page_size: 100 })
    rows.value = data?.items || []
  } finally {
    loading.value = false
  }
}

async function save() {
  let config
  try {
    config = JSON.parse(configText.value || '{}')
  } catch {
    ElMessage.error('配置JSON格式不正确')
    return
  }
  const payload = { name: form.name, channel_type: form.channel_type, config, policy: form.policy, enabled: form.enabled }
  if (form.id) await api.updateNotification(form.id, payload)
  else await api.createNotification(payload)
  ElMessage.success('保存成功')
  visible.value = false
  loadData()
}

async function test(row) {
  await api.testNotification(row.id, { message: 'InfraControlHub monitoring notification channel test.' })
  ElMessage.success('通知测试已发送')
  loadData()
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除渠道 ${row.name}？`, '删除渠道', { type: 'warning' })
  await api.deleteNotification(row.id)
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
code { color: var(--color-primary-light); white-space: nowrap; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
