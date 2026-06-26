<template>
  <div class="page-container">

    <!-- ── 顶部操作栏 ── -->
    <div class="page-toolbar">
      <el-button type="primary" :icon="Plus" @click="openCreate">新增云账号</el-button>
      <div class="grow"></div>
      <el-button :icon="Refresh" circle @click="load" />
    </div>

    <!-- ── 空状态 ── -->
    <el-empty
      v-if="!loading && !accounts.length"
      description="暂无云账号，点击「新增云账号」开始接入"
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
            <span class="ac-metric-value text-neon">{{ row.resource_count ?? 0 }}</span>
            <span class="ac-metric-label text-muted">资源数</span>
          </div>
          <div class="ac-metric-divider"></div>
          <div class="ac-metric">
            <span class="ac-metric-value" style="color: var(--txt); font-size: 12px; font-weight: 400">
              {{ row.access_key_masked || '-' }}
            </span>
            <span class="ac-metric-label text-muted">AccessKey</span>
          </div>
        </div>

        <!-- 最近同步时间 -->
        <div class="ac-sync-time text-muted">
          <el-icon><Clock /></el-icon>
          创建于 {{ formatTime(row.created_at) }}
        </div>

        <!-- 卡片操作 -->
        <div class="ac-actions">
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
      v-model="dialogVisible"
      :title="isEdit ? '编辑云账号' : '新增云账号'"
      width="480px"
      @closed="resetForm"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="96px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：生产环境-阿里云" maxlength="128" />
        </el-form-item>
        <el-form-item label="云厂商" prop="cloud_type">
          <el-select v-model="form.cloud_type" :disabled="isEdit" placeholder="请选择" style="width: 100%">
            <el-option v-for="c in CLOUD_OPTIONS" :key="c.value" :label="c.label" :value="c.value" />
          </el-select>
        </el-form-item>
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
        <el-form-item label="备注">
          <el-input v-model="form.remark" type="textarea" :rows="2" maxlength="512" show-word-limit />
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
} from '@/constants'
import { formatTime } from '@/utils/format'
import StatusTag from '@/components/common/StatusTag.vue'

const CLOUD_OPTIONS = Object.entries(CLOUD_LABELS).map(([value, label]) => ({ value, label }))

const CRED_LABELS = {
  aliyun: { ak: 'AccessKey ID', sk: 'AccessKey Secret' },
  tencent: { ak: 'SecretId', sk: 'SecretKey' },
}

// 云厂商首字母标识
const CLOUD_INITIALS = { aliyun: '阿', tencent: '腾' }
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
  loading.value = true
  try {
    accounts.value = await accountsApi.listAccounts()
  } finally {
    loading.value = false
  }
}

function resetForm() {
  formRef.value?.resetFields()
  Object.assign(form, { name: '', cloud_type: 'aliyun', access_key: '', secret_key: '', remark: '' })
  editingId.value = null
}

function openCreate() {
  isEdit.value = false
  dialogVisible.value = true
}

function openEdit(row) {
  isEdit.value = true
  editingId.value = row.id
  Object.assign(form, { name: row.name, cloud_type: row.cloud_type, access_key: '', secret_key: '', remark: row.remark || '' })
  dialogVisible.value = true
}

async function onSubmit() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  submitting.value = true
  try {
    if (isEdit.value) {
      const payload = { name: form.name, remark: form.remark }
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
.accounts-empty {
  margin-top: 60px;
}
.accounts-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 16px;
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
  transform: translateY(-4px);
  border-color: rgba(0, 212, 255, 0.4);
  box-shadow: var(--shadow-card), 0 0 28px rgba(0, 212, 255, 0.14);
}

/* 卡片头 */
.ac-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 18px 18px 14px;
}
.ac-logo {
  width: 46px;
  height: 46px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 18px;
  font-weight: 700;
}
.logo-aliyun  {
  background: linear-gradient(135deg, rgba(255, 102, 0, 0.25), rgba(255, 102, 0, 0.1));
  border: 1px solid rgba(255, 102, 0, 0.35);
  color: #ff8533;
}
.logo-tencent {
  background: linear-gradient(135deg, rgba(47, 123, 255, 0.25), rgba(47, 123, 255, 0.1));
  border: 1px solid rgba(47, 123, 255, 0.35);
  color: #5b97ff;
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
  background: rgba(120, 160, 255, 0.03);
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
  gap: 6px;
  padding: 12px 18px;
  border-top: 1px solid var(--panel-border);
}
.ac-actions .el-button { flex: 1; }
.ac-actions .el-button:last-child { flex: 0 0 auto; }

@media (max-width: 640px) {
  .accounts-grid { grid-template-columns: 1fr; }
}
</style>
