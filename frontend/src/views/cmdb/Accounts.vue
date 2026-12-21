<template>
  <div class="page-container ui-workbench">

    <PageHeader title="云账号" :description="canManage ? '管理云厂商凭证、连接状态与资源同步' : '查看云账号接入与资源同步状态'" icon="Key" accent="var(--color-primary)">
      <template #actions>
        <el-button :icon="Refresh" circle title="刷新" @click="load" />
        <el-button v-if="canManage" type="primary" :icon="Plus" @click="openCreate">新增云账号</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <!-- ── 空状态 ── -->
    <ListEmptyState
      v-if="!loading && !pageQueryState.error && !accounts.length"
      title="暂无云账号"
      :description="canManage ? '接入云账号后，可查看连接状态与同步进度。' : ''"
      class="accounts-empty"
    />

    <!-- ── 卡片网格 ── -->
    <div v-loading="loading" class="accounts-grid">
      <div
        v-for="row in accounts"
        :key="row.id"
        class="account-card tech-card"
      >
        <!-- 卡片头: 云厂商 logo + 名称 + 状态 -->
        <div class="ac-header">
          <div class="ac-logo" :class="`logo-${row.cloud_type}`">
            <span class="ac-logo-text">{{ cloudInitial(row.cloud_type) }}</span>
          </div>
          <div class="ac-title-group">
            <div class="ac-name" :title="row.name">{{ row.name }}</div>
            <el-tag :type="CLOUD_TAG_TYPE[row.cloud_type] || 'info'" effect="light" size="small">
              {{ cloudLabel(row.cloud_type) }}
            </el-tag>
          </div>
          <StatusTag :status="row.status" :label="accountStatusLabel(row.status)" class="ac-status" />
        </div>

        <!-- 卡片体: 指标 -->
        <div class="ac-metrics">
          <div class="ac-metric">
            <span class="ac-metric-value text-neon">{{ row.last_sync_resource_count ?? '—' }}</span>
            <span class="ac-metric-label text-muted">{{ row.last_sync_status === 'partial' ? '已获取资源（部分）' : '云端已获取' }}</span>
          </div>
          <div v-if="canManage" class="ac-metric-divider"></div>
          <div v-if="canManage" class="ac-metric">
            <span class="ac-metric-value" style="color: var(--txt); font-size: 12px; font-weight: 400">
              {{ row.access_key_masked || '-' }}
            </span>
            <span class="ac-metric-label text-muted">AccessKey</span>
          </div>
        </div>

        <!-- 最近同步时间 -->
        <div class="ac-sync-time text-muted">
          <el-icon><Clock /></el-icon>
          {{ row.last_sync_time ? `最近同步 ${formatTime(row.last_sync_time)}` : '尚未同步' }}
        </div>
        <div class="ac-inventory-note">
          <span>保留库存 {{ row.resource_count ?? 0 }} 项</span>
          <router-link :to="{ path: '/cmdb/sync-tasks', query: { account_id: row.id } }">
            {{ row.last_sync_status ? syncStatusLabel(row.last_sync_status) : '查看同步说明' }}
          </router-link>
        </div>

        <!-- 卡片操作 -->
        <div v-if="canManage" class="ac-actions">
          <el-button
            size="small"
            :loading="testingId === row.id"
            @click="onTest(row)"
          >
            <el-icon><Connection /></el-icon>
            测试
          </el-button>
          <el-button
            size="small"
            type="primary"
            plain
            :loading="syncingId === row.id"
            @click="onSync(row)"
          >
            <el-icon><Refresh /></el-icon>
            同步
          </el-button>
          <el-button size="small" @click="openEdit(row)">
            <el-icon><Edit /></el-icon>
            编辑
          </el-button>
          <el-button size="small" type="danger" plain @click="onDelete(row)">
            <el-icon><Delete /></el-icon>
          </el-button>
        </div>
      </div>
    </div>

    <!-- ── 新增 / 编辑 Dialog ── -->
    <el-dialog
      v-if="canManage"
      v-model="dialogVisible"
      :title="isEdit ? '编辑云账号' : '新增云账号'"
      width="480px"
      @closed="resetForm"
    >
      <el-form class="grouped-form" ref="formRef" :model="form" :rules="rules" label-position="top">
        <h3 class="form-section-title">账号信息</h3>
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：生产环境-阿里云" maxlength="128" />
        </el-form-item>
        <el-form-item label="云厂商" prop="cloud_type">
          <el-select v-model="form.cloud_type" :disabled="isEdit" placeholder="请选择" style="width: 100%">
            <el-option v-for="c in CLOUD_OPTIONS" :key="c.value" :label="c.label" :value="c.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" type="textarea" :rows="2" maxlength="512" show-word-limit />
        </el-form-item>
        <h3 class="form-section-title">访问凭据</h3>
        <el-form-item :label="akLabel" prop="access_key">
          <el-input v-model="form.access_key" :placeholder="isEdit ? '留空则不修改' : akLabel" />
        </el-form-item>
        <el-form-item :label="skLabel" prop="secret_key">
          <el-input
            v-model="form.secret_key"
            type="password"
            show-password
            :placeholder="isEdit ? '留空则不修改' : skLabel"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="onSubmit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, shallowRef } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Clock, Connection, Delete, Edit, Plus, Refresh } from '@element-plus/icons-vue'
import * as accountsApi from '@/api/accounts'
import {
  ACCOUNT_STATUS_TAG_TYPE,
  CLOUD_LABELS,
  CLOUD_TAG_TYPE,
  accountStatusLabel,
  cloudLabel,
  syncStatusLabel,
} from '@/constants'
import { formatTime } from '@/utils/format'
import StatusTag from '@/components/common/StatusTag.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import { usePermission } from '@/composables/usePermission'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
const pageQueryState = usePageQuery()
const { isAdmin: canManage } = usePermission()


const CLOUD_OPTIONS = Object.entries(CLOUD_LABELS).map(([value, label]) => ({ value, label }))

const CRED_LABELS = {
  aliyun: { ak: 'AccessKey ID', sk: 'AccessKey Secret' },
  tencent: { ak: 'SecretId', sk: 'SecretKey' },
  volcengine: { ak: 'Access Key ID', sk: 'Secret Access Key' },
  huawei: { ak: 'Access Key', sk: 'Secret Key' },
  ctyun: { ak: 'Access Key', sk: 'Secret Key' },
  baidu: { ak: 'Access Key ID', sk: 'Secret Access Key' },
  jdcloud: { ak: 'Access Key', sk: 'Secret Key' },
  ucloud: { ak: 'Public Key', sk: 'Private Key' },
}

// 云厂商首字母标识
const CLOUD_INITIALS = { aliyun: '阿', tencent: '腾', volcengine: '火', huawei: '华', ctyun: '天', baidu: '百', jdcloud: '京', ucloud: 'U' }
const cloudInitial = (type) => CLOUD_INITIALS[type] || type?.charAt(0)?.toUpperCase() || 'C'

const loading = ref(false)
const accounts = shallowRef([])
const testingId = ref(null)
const syncingId = ref(null)

const dialogVisible = ref(false)
const isEdit = ref(false)
const submitting = ref(false)
const formRef = ref()
const editingId = ref(null)
const editingProviderConfig = ref({})
const form = reactive({ name: '', cloud_type: 'aliyun', access_key: '', secret_key: '', remark: '' })

const akLabel = computed(() => CRED_LABELS[form.cloud_type]?.ak || 'AccessKey')
const skLabel = computed(() => CRED_LABELS[form.cloud_type]?.sk || 'SecretKey')

const rules = computed(() => ({
  name: [{ required: true, message: '请输入名称', trigger: 'blur' }],
  cloud_type: [{ required: true, message: '请选择云厂商', trigger: 'change' }],
  access_key: isEdit.value ? [] : [{ required: true, message: `请输入${akLabel.value}`, trigger: 'blur' }],
  secret_key: isEdit.value ? [] : [{ required: true, message: `请输入${skLabel.value}`, trigger: 'blur' }],
}))

async function load() {
  return pageQueryState.run("load", async (_isCurrentQuery) => {

  loading.value = true
  try {
    {const _queriedValue0 = await accountsApi.listAccounts();
 if (!_isCurrentQuery()) return;
 accounts.value = _queriedValue0;}
 if (!_isCurrentQuery()) return;

  } finally {
    loading.value = false
  }

  })
}

function resetForm() {
  formRef.value?.resetFields()
  Object.assign(form, { name: '', cloud_type: 'aliyun', access_key: '', secret_key: '', remark: '' })
  editingId.value = null
  editingProviderConfig.value = {}
}

function openCreate() {
  isEdit.value = false
  dialogVisible.value = true
}

function openEdit(row) {
  isEdit.value = true
  editingId.value = row.id
  editingProviderConfig.value = { ...(row.provider_config || {}) }
  Object.assign(form, { name: row.name, cloud_type: row.cloud_type, access_key: '', secret_key: '', remark: row.remark || '' })
  dialogVisible.value = true
}

async function onSubmit() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  submitting.value = true
  try {
    const provider_config = isEdit.value ? { ...editingProviderConfig.value } : {}
    delete provider_config.regions
    delete provider_config.region_id
    if (isEdit.value) {
      const payload = { name: form.name, remark: form.remark, provider_config }
      if (form.access_key) payload.access_key = form.access_key
      if (form.secret_key) payload.secret_key = form.secret_key
      await accountsApi.updateAccount(editingId.value, payload)
      ElMessage.success('更新成功')
    } else {
      await accountsApi.createAccount({
        name: form.name,
        cloud_type: form.cloud_type,
        access_key: form.access_key,
        secret_key: form.secret_key,
        remark: form.remark || null,
        provider_config,
      })
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    await load()
  } finally {
    submitting.value = false
  }
}

async function onTest(row) {
  testingId.value = row.id
  try {
    const result = await accountsApi.testConnection(row.id)
    if (result.success) {
      ElMessage.success(`连接成功${result.latency_ms != null ? `（${result.latency_ms}ms）` : ''}`)
    } else {
      ElMessage.error(result.message || '连接失败')
    }
    await load()
  } finally {
    testingId.value = null
  }
}

async function onSync(row) {
  syncingId.value = row.id
  try {
    await accountsApi.syncAccount(row.id)
    ElMessage.success('同步任务已触发，正在后台执行')
  } finally {
    syncingId.value = null
  }
}

async function onDelete(row) {
  const ok = await ElMessageBox.confirm(
    `确定删除云账号「${row.name}」？该账号下已同步的资源也将一并删除。`,
    '删除确认',
    { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
  ).then(() => true).catch(() => false)
  if (!ok) return
  await accountsApi.deleteAccount(row.id)
  ElMessage.success('删除成功')
  await load()
}

onMounted(load)
</script>

<style scoped>
.ac-inventory-note { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; margin: 8px 0 12px; color: var(--text-tertiary); font-size: 12px; }
.ac-inventory-note a { color: var(--color-primary); text-decoration: none; }
.accounts-empty {
  margin-block: 16px;
  background: var(--bg-container);
  border: 1px dashed var(--border-light);
  border-radius: var(--radius-card);
}
.accounts-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 12px;
}

/* ── 账号卡片 ── */
.account-card {
  display: flex;
  flex-direction: column;
  gap: 0;
  padding: 0;
  overflow: hidden;
  transition: transform 0.22s ease, box-shadow 0.22s ease, border-color 0.22s ease;
}
.account-card:hover {
  transform: none;
  border-color: var(--border-light);
  box-shadow: none;
}

/* 卡片头 */
.ac-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 18px 18px 14px;
}
.ac-logo {
  width: 42px;
  height: 42px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 18px;
  font-weight: 700;
  box-shadow: 0 0 16px color-mix(in srgb, currentColor 12%, transparent);
}
.logo-aliyun  {
  background: rgba(255, 102, 0, 0.10);
  border: 1px solid rgba(255, 102, 0, 0.35);
  color: var(--chart-amber);
}
.logo-tencent {
  background: rgba(47, 123, 255, 0.10);
  border: 1px solid rgba(47, 123, 255, 0.35);
  color: var(--chart-blue);
}
.logo-volcengine, .logo-huawei {
  background: rgba(239, 68, 68, 0.12);
  border: 1px solid rgba(239, 68, 68, 0.32);
  color: var(--color-danger);
}
.logo-ctyun {
  background: rgba(59, 130, 246, 0.12);
  border: 1px solid rgba(59, 130, 246, 0.32);
  color: var(--chart-blue);
}
.logo-baidu {
  background: rgba(41, 98, 255, 0.10);
  border: 1px solid rgba(82, 125, 255, 0.30);
  color: var(--chart-blue);
}
.logo-jdcloud {
  background: rgba(239, 68, 68, 0.10);
  border: 1px solid rgba(239, 68, 68, 0.28);
  color: var(--color-danger);
}
.logo-ucloud {
  background: rgba(57, 201, 145, 0.10);
  border: 1px solid rgba(57, 201, 145, 0.28);
  color: var(--color-success);
}
.ac-logo-text { font-family: inherit; }

.ac-title-group { flex: 1; min-width: 0; }
.ac-name {
  font-size: 15px;
  font-weight: 600;
  color: var(--txt-strong);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 5px;
}
.ac-status { flex-shrink: 0; }

/* 指标行 */
.ac-metrics {
  display: flex;
  align-items: center;
  padding: 12px 18px;
  border-top: 1px solid var(--panel-border);
  border-bottom: 1px solid var(--panel-border);
  background: var(--surface-muted);
}
.ac-metric {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  flex: 1;
}
.ac-metric-value { font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; }
.ac-metric-label { font-size: 11px; }
.ac-metric-divider { width: 1px; height: 32px; background: var(--panel-border); }

/* 同步时间 */
.ac-sync-time {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 10px 18px;
  font-size: 12px;
}

/* 操作区 */
.ac-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 18px;
  border-top: 1px solid var(--panel-border);
}
.ac-actions .el-button { flex: 1; }
.ac-actions .el-button:last-child { flex: 0 0 auto; }

@media (max-width: 640px) {
  .accounts-grid { grid-template-columns: 1fr; }
}
</style>
