<template>
  <div class="certificate-page ui-workbench">
    <PageHeader title="域名 SSL 证书" description="自动读取线上证书有效期，持续跟踪到期风险与证书续期。" icon="Lock">
      <template #actions>
        <el-button :icon="Refresh" :loading="query.loading" @click="loadData">刷新</el-button>
        <el-button v-if="can('monitor:edit')" type="primary" :icon="Plus" @click="openEditor()">添加域名</el-button>
      </template>
    </PageHeader>
    <SetupGuide title="证书监测流程" description="添加需要跟踪的域名，执行证书探测；需要到期提醒时再配置通知渠道。"/>
    <QueryFeedback :state="query" />

    <div class="monitoring-note">
      <el-icon><Timer /></el-icon>
      <div><strong>有效期自动获取</strong><span>默认每 6 小时检测，提前 30 天提醒，7 天内升级为紧急。续期后自动更新并恢复告警。</span></div>
      <router-link v-if="can('notification:manage')" to="/monitoring/notifications">配置通知渠道 →</router-link>
    </div>

    <DataTableCard>
      <ListFilterBar as="form" @submit.prevent="search">
        <el-input class="list-filter-search" v-model="keyword" clearable placeholder="搜索域名、名称或负责人" :prefix-icon="Search" aria-label="搜索证书" @clear="search" />
        <el-select v-model="status" clearable placeholder="全部状态" aria-label="证书状态" @change="search">
          <el-option v-for="(item, key) in statuses" :key="key" :label="item.label" :value="key" />
        </el-select>
        <span class="filter-caption">按到期时间排序 · 每 60 秒刷新</span>
        <template #actions><el-button type="primary" native-type="submit">查询</el-button></template>
      </ListFilterBar>

      <el-table class="list-data-table" v-loading="query.loading" :data="rows" row-key="id">
        <el-table-column v-bind="listColumns.name" label="域名 / 名称">
          <template #default="{ row }">
            <el-button link type="primary" class="domain-link" @click="showDetails(row)">{{ row.domain }}<span v-if="row.port !== 443">:{{ row.port }}</span></el-button>
            <div class="subtle">{{ row.name || 'HTTPS 证书' }}</div>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.status" label="监控状态">
          <template #default="{ row }"><el-tag :type="statuses[row.status]?.type || 'info'">{{ statuses[row.status]?.label || row.status }}</el-tag></template>
        </el-table-column>
        <el-table-column label="到期日期" min-width="180">
          <template #default="{ row }">
            <span class="numeric">{{ dateTime(row.not_after) }}</span>
            <div v-if="row.last_error && row.not_after" class="subtle">上次成功检测结果</div>
          </template>
        </el-table-column>
        <el-table-column label="剩余有效期" width="140">
          <template #default="{ row }"><span :class="['remaining', { urgent: ['critical', 'expired'].includes(row.status) }]">{{ remaining(row) }}</span></template>
        </el-table-column>
        <el-table-column v-bind="listColumns.person" prop="owner" label="负责人"><template #default="{ row }">{{ row.owner || '—' }}</template></el-table-column>
        <el-table-column label="最近检测" min-width="180">
          <template #default="{ row }">
            <span class="numeric">{{ dateTime(row.last_checked_at) }}</span>
            <el-tooltip v-if="row.last_error || row.notification_error" :content="row.last_error || row.notification_error" placement="top">
              <div class="error-text">{{ row.last_error ? '检测失败，查看详情' : '通知发送失败' }}</div>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.action" v-if="can('monitor:edit')" label="操作" :fixed="compact ? undefined : 'right'">
          <template #default="{ row }">
            <TableActions :actions="[
            { label: '立即检测', type: 'primary', disabled: !row.enabled || saving, loading: !!checking[row.id], onClick: () => check(row) },
            { label: '编辑', disabled: !!checking[row.id], onClick: () => openEditor(row) },
            { label: '删除', type: 'danger', disabled: !!checking[row.id] || !!deleting[row.id], onClick: () => remove(row) },
          ]" />
          </template>
        </el-table-column>
        <template #empty><ListEmptyState :error="query.error" :loading="query.loading" :filtered="!!(keyword || status)" title="暂无域名证书" description="添加域名后，系统会自动读取证书有效期。" @retry="query.retry" @reset="resetFilters" /></template>
      </el-table>
      <template #footer>
        <ListPagination :page="page" :page-size="pageSize" :total="query.error ? null : total" :disabled="query.loading || !!query.error" show-total @page-change="changePage" @size-change="changeSize" />
      </template>
    </DataTableCard>

    <el-dialog v-model="editorOpen" :title="editingId ? '编辑证书监控' : '添加域名证书'" width="min(600px, 94vw)" :close-on-click-modal="!saving" :close-on-press-escape="!saving" :show-close="!saving" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent="save">
        <div class="form-grid">
          <el-form-item label="域名" prop="domain"><el-input v-model="form.domain" placeholder="example.com，不含 https:// 或路径" maxlength="253" /></el-form-item>
          <el-form-item label="TLS 端口" prop="port"><el-input-number v-model="form.port" :min="1" :max="65535" controls-position="right" /></el-form-item>
          <el-form-item label="名称"><el-input v-model="form.name" placeholder="例如：官网、业务 API" maxlength="128" /></el-form-item>
          <el-form-item label="负责人"><el-input v-model="form.owner" placeholder="负责续期的团队或人员" maxlength="128" /></el-form-item>
          <el-form-item label="提前提醒（天）" prop="warning_days"><el-input-number v-model="form.warning_days" :min="1" :max="365" /></el-form-item>
          <el-form-item label="紧急阈值（天）" prop="critical_days"><el-input-number v-model="form.critical_days" :min="1" :max="form.warning_days || 365" /></el-form-item>
          <el-form-item label="检测间隔（小时）" prop="check_interval_hours"><el-input-number v-model="form.check_interval_hours" :min="1" :max="168" /></el-form-item>
          <el-form-item label="启用监控"><el-switch v-model="form.enabled" active-text="自动巡检" /></el-form-item>
        </div>
        <el-form-item label="备注"><el-input v-model="form.notes" type="textarea" :rows="2" maxlength="1024" show-word-limit /></el-form-item>
        <p class="form-hint">支持公网域名，读取该端点当前部署的证书，无需上传私钥。到期与检测异常进入告警中心，并按已启用通知渠道的策略发送；同一风险每 24 小时最多提醒一次。</p>
      </el-form>
      <template #footer><el-button :disabled="saving" @click="editorOpen = false">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存</el-button></template>
    </el-dialog>

    <el-drawer v-model="detailsOpen" title="证书详情" size="min(720px, 100vw)" destroy-on-close>
      <QueryFeedback :state="detailQuery" />
      <template v-if="selected">
        <div class="detail-heading"><strong>{{ selected.domain }}:{{ selected.port }}</strong><el-tag :type="statuses[selected.status]?.type">{{ statuses[selected.status]?.label }}</el-tag></div>
        <el-alert v-if="selected.last_error" :title="selected.last_error" type="error" :closable="false" description="本次检测未成功，以下证书信息为上次成功检测结果。" show-icon />
        <el-alert v-if="selected.verification_error" :title="selected.verification_error" type="warning" :closable="false" description="已读取有效期，但该证书未通过系统信任链、域名或有效期校验。" show-icon />
        <el-alert v-if="selected.notification_error" :title="selected.notification_error" type="error" :closable="false" show-icon />
        <dl class="detail-fields">
          <div><dt>生效日期</dt><dd>{{ dateTime(selected.not_before) }}</dd></div>
          <div><dt>到期日期</dt><dd>{{ dateTime(selected.not_after) }}</dd></div>
          <div><dt>剩余有效期</dt><dd>{{ remaining(selected) }}</dd></div>
          <div><dt>证书校验</dt><dd>{{ selected.verified == null ? '尚未检测' : selected.verified ? '通过' : '未通过' }}</dd></div>
          <div><dt>负责人</dt><dd>{{ selected.owner || '—' }}</dd></div>
          <div><dt>提醒 / 紧急阈值</dt><dd>{{ selected.warning_days }} / {{ selected.critical_days }} 天</dd></div>
          <div><dt>最近成功检测</dt><dd>{{ dateTime(selected.last_success_at) }}</dd></div>
          <div><dt>下次检测</dt><dd>{{ selected.enabled ? dateTime(selected.next_check_at) : '监控已停用' }}</dd></div>
          <div><dt>最近通知</dt><dd>{{ dateTime(selected.last_notified_at) }}</dd></div>
          <div><dt>检测间隔</dt><dd>{{ selected.check_interval_hours }} 小时</dd></div>
          <div class="full"><dt>签发机构</dt><dd>{{ selected.issuer || '—' }}</dd></div>
          <div class="full"><dt>证书主体</dt><dd>{{ selected.subject || '—' }}</dd></div>
          <div class="full"><dt>包含域名（SAN）</dt><dd>{{ selected.san_domains?.join('、') || '—' }}</dd></div>
          <div class="full"><dt>SHA-256 指纹</dt><dd class="numeric">{{ selected.fingerprint || '—' }}</dd></div>
          <div class="full"><dt>证书序列号</dt><dd class="numeric">{{ selected.serial_number || '—' }}</dd></div>
          <div class="full"><dt>备注</dt><dd>{{ selected.notes || '—' }}</dd></div>
        </dl>
        <p class="form-hint">时间按浏览器所在时区显示。自动检测读取线上端点的证书；使用 CDN 或负载均衡时，结果为该端点返回的证书。</p>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import SetupGuide from '@/components/common/SetupGuide.vue'
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search, Timer } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import { usePermission } from '@/composables/usePermission'
import { usePageQuery } from '@/composables/usePageQuery'
import { useAutoRefresh } from '@/composables/useAutoRefresh'
import * as api from '@/api/ssl-certificates'

const { can } = usePermission()
const query = usePageQuery()
const detailQuery = usePageQuery()
const rows = ref([]), total = ref(0), page = ref(1), pageSize = ref(20)
const keyword = ref(''), status = ref(''), editorOpen = ref(false), detailsOpen = ref(false)
const editingId = ref(null), selected = ref(null), formRef = ref(), saving = ref(false)
const checking = reactive({}), deleting = reactive({})
const narrowViewport = window.matchMedia('(max-width: 720px)')
const compact = ref(narrowViewport.matches)
function updateViewport(event) { compact.value = event.matches }
const defaults = () => ({ domain: '', port: 443, name: '', owner: '', notes: '', enabled: true, warning_days: 30, critical_days: 7, check_interval_hours: 6 })
const form = reactive(defaults())
const statuses = {
  healthy: { label: '正常', type: 'success' }, warning: { label: '即将到期', type: 'warning' },
  critical: { label: '紧急到期', type: 'danger' }, expired: { label: '已过期', type: 'danger' },
  error: { label: '检测失败', type: 'danger' }, invalid: { label: '校验异常', type: 'warning' },
  not_yet_valid: { label: '尚未生效', type: 'warning' }, pending: { label: '待检测', type: 'info' },
  disabled: { label: '已停用', type: 'info' },
}
const rules = {
  domain: [{ required: true, message: '请输入域名', trigger: 'blur' }],
  ...Object.fromEntries(['port', 'warning_days', 'critical_days', 'check_interval_hours'].map(key => [key, [{ required: true, type: 'number', message: '请输入有效数值', trigger: 'change' }]])),
}
function dateTime(value) { return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—' }
function remaining(row) {
  if (row.days_remaining == null) return '尚未获取'
  if (new Date(row.not_after).getTime() <= Date.now()) return row.days_remaining < 0 ? `已过期 ${Math.abs(row.days_remaining)} 天` : '已过期不足 1 天'
  return `${row.days_remaining} 天`
}
async function loadData() {
  return query.run('certificates', async current => {
    const data = await api.listCertificates({ page: page.value, page_size: pageSize.value, keyword: keyword.value || undefined, status: status.value || undefined })
    if (!current()) return
    rows.value = data.items
    total.value = data.total
    if (detailsOpen.value && selected.value) await loadDetails(selected.value.id)
  })
}
async function loadDetails(id) {
  return detailQuery.run('certificate-detail', async current => {
    const row = await api.getCertificate(id)
    if (current() && detailsOpen.value && selected.value?.id === id) selected.value = row
  })
}
function search() { page.value = 1; loadData() }
function resetFilters() { keyword.value = ''; status.value = ''; search() }
function changePage(value) { page.value = value; loadData() }
function changeSize(value) { pageSize.value = value; search() }
function showDetails(row) { selected.value = row; detailsOpen.value = true; loadDetails(row.id) }
function openEditor(row) {
  editingId.value = row?.id || null
  Object.assign(form, defaults(), row ? Object.fromEntries(Object.keys(defaults()).map(key => [key, row[key]])) : {})
  editorOpen.value = true
}
async function save() {
  if (saving.value || !(await formRef.value.validate().catch(() => false))) return
  if (form.critical_days > form.warning_days) { ElMessage.warning('紧急阈值不能大于提醒阈值'); return }
  saving.value = true
  try {
    const row = editingId.value ? await api.updateCertificate(editingId.value, { ...form }) : await api.createCertificate({ ...form })
    editorOpen.value = false
    ElMessage.success('已保存证书监控')
    await loadData()
    if (row.enabled) await check(row)
  } catch { /* API errors are displayed by the shared request client. */ }
  finally { saving.value = false }
}
async function check(row) {
  if (checking[row.id]) return
  checking[row.id] = true
  try {
    const result = await api.checkCertificate(row.id)
    if (selected.value?.id === row.id) selected.value = result
    if (result.last_error) ElMessage.warning(`检测失败：${result.last_error}`)
    else ElMessage.success('已更新证书有效期')
    await loadData()
  } catch { /* API errors are displayed by the shared request client. */ }
  finally { checking[row.id] = false }
}
async function remove(row) {
  try { await ElMessageBox.confirm(`删除 ${row.domain}:${row.port} 的证书监控？关联的活动告警会自动恢复。`, '删除证书监控', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }) }
  catch { return }
  deleting[row.id] = true
  try {
    await api.deleteCertificate(row.id)
    if (selected.value?.id === row.id) detailsOpen.value = false
    if (rows.value.length === 1 && page.value > 1) page.value -= 1
    ElMessage.success('已删除证书监控')
    await loadData()
  } catch { /* API errors are displayed by the shared request client. */ }
  finally { deleting[row.id] = false }
}
useAutoRefresh(() => { if (!editorOpen.value && !saving.value && !Object.values(checking).some(Boolean)) return loadData() }, 60_000)
onMounted(() => { narrowViewport.addEventListener('change', updateViewport); loadData() })
onBeforeUnmount(() => narrowViewport.removeEventListener('change', updateViewport))
</script>

<style scoped>
.certificate-page { color: var(--text-secondary); }
.monitoring-note { display: flex; align-items: center; gap: 14px; border: 1px solid var(--border-color); padding: 16px 20px; margin-bottom: 20px; background: var(--bg-container); border-radius: 8px; }
.monitoring-note > .el-icon { font-size: 24px; color: var(--color-primary); flex-shrink: 0; }
.monitoring-note > div { display: grid; gap: 6px; font-size: 13px; line-height: 1.6; }
.monitoring-note strong { color: var(--text-primary); font-weight: 600; }
.monitoring-note > a { margin-left: auto; white-space: nowrap; color: var(--color-primary); font-size: 13px; }
.filter-caption { margin-left: auto; font-size: 12px; color: var(--text-tertiary); }
.domain-link { font-family: var(--font-mono); font-weight: 600; max-width: 100%; white-space: normal; overflow-wrap: anywhere; height: auto; text-align: left; }
.subtle { font-size: 12px; color: var(--text-tertiary); margin-top: 5px; }
.numeric, .remaining { font-variant-numeric: tabular-nums; }
.remaining { color: var(--text-primary); }
.urgent, .error-text { color: var(--color-danger); }
.error-text { font-size: 12px; margin-top: 5px; }
.form-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 20px; }
.form-grid .el-input-number { width: 100%; }
.form-hint { font-size: 12px; line-height: 1.8; color: var(--text-tertiary); }
.detail-heading { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 24px; }
.detail-heading strong { font: 600 18px var(--font-mono); color: var(--text-primary); overflow-wrap: anywhere; }
.detail-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); margin: 20px 0; }
.detail-fields > div { padding: 16px 12px 16px 0; border-bottom: 1px solid var(--border-color); }
.detail-fields dt { color: var(--text-tertiary); font-size: 12px; margin-bottom: 8px; }
.detail-fields dd { margin: 0; line-height: 1.7; overflow-wrap: anywhere; color: var(--text-primary); }
.detail-fields .full { grid-column: 1 / -1; }
:deep(.el-alert) { margin-bottom: 12px; }
@media (max-width: 720px) {
  .monitoring-note { align-items: flex-start; flex-wrap: wrap; }
  .monitoring-note > a { margin-left: 38px; }
  .filter-caption { width: 100%; margin-left: 0; }
  .form-grid, .detail-fields { grid-template-columns: minmax(0, 1fr); }
}
</style>
