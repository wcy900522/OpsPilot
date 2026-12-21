<template>
  <section class="schedule-page ui-workbench">
    <PageHeader
      title="调度计划"
      description="以数据库计划为事实源，按 Cron 与时区触发真实作业；每次触发都会生成自动化执行记录"
      icon="Clock"
      accent="var(--color-primary)"
    >
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="loadData">刷新</el-button>
        <el-button v-if="canEdit" type="primary" :icon="Plus" @click="openDialog()">新增计划</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <section class="schedule-rail" aria-label="调度状态摘要">
      <article><span>计划总数</span><strong>{{ total }}</strong><small>数据库有效记录</small></article>
      <article><span>当前页启用</span><strong>{{ enabledOnPage }}</strong><small>进入到期扫描队列</small></article>
      <article><span>当前页停用</span><strong>{{ disabledOnPage }}</strong><small>不会产生执行记录</small></article>
      <article class="next-run"><span>最近一次待执行</span><strong>{{ formatTime(nearestRun) }}</strong><small>按各计划时区计算后保存为 UTC</small></article>
    </section>

    <section class="control-strip" aria-label="调度计划筛选">
      <el-input
        v-model="query.keyword"
        :prefix-icon="Search"
        clearable
        placeholder="计划名称"
        @keyup.enter="applyFilters"
        @clear="applyFilters"
      />
      <el-select v-model="query.enabled" clearable placeholder="全部状态" @change="applyFilters">
        <el-option label="已启用" :value="true" />
        <el-option label="已停用" :value="false" />
      </el-select>
      <span class="scan-note"><i />调度器每 30 秒扫描一次到期计划</span>
      <el-button @click="resetFilters">重置</el-button>
      <el-button type="primary" @click="applyFilters">查询</el-button>
    </section>

    <div v-if="loadError" class="inline-error" role="alert">
      <el-icon><WarningFilled /></el-icon>
      <span>{{ loadError }}</span>
      <el-button text @click="loadData">重试</el-button>
    </div>

    <section class="schedule-table">
      <header>
        <div><span class="eyebrow">SCHEDULE REGISTRY</span><h3>执行时间表</h3></div>
        <p>停用、删除和立即执行均调用真实后端，不在浏览器模拟状态。</p>
      </header>
      <el-table v-loading="(loading) || pageQueryState.loading" :data="rows" stripe>
        <el-table-column label="计划" min-width="190">
          <template #default="{ row }">
            <strong class="schedule-name">{{ row.name }}</strong>
            <span class="schedule-id">SCHEDULE / {{ String(row.id).padStart(4, '0') }}</span>
          </template>
        </el-table-column>
        <el-table-column label="关联作业" min-width="180">
          <template #default="{ row }"><span>{{ row.job_name || `作业 #${row.job_id}` }}</span><small class="job-id">ID {{ row.job_id }}</small></template>
        </el-table-column>
        <el-table-column label="Cron" min-width="155">
          <template #default="{ row }"><code>{{ row.cron_expr }}</code></template>
        </el-table-column>
        <el-table-column prop="timezone" label="时区" width="145" />
        <el-table-column label="下一次执行" width="175">
          <template #default="{ row }"><span :class="{ muted: !row.next_run_at }">{{ row.next_run_at ? formatTime(row.next_run_at) : '已暂停' }}</span></template>
        </el-table-column>
        <el-table-column label="上次执行" width="175">
          <template #default="{ row }">{{ formatTime(row.last_run_at) }}</template>
        </el-table-column>
        <el-table-column label="启用" width="90" align="center">
          <template #default="{ row }"><el-switch v-model="row.enabled" :disabled="!canEdit" :loading="row.toggling" @change="toggleEnabled(row)" /></template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }"><TableActions :max="1" :actions="rowActions(row)" /></template>
        </el-table-column>
        <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
          <el-empty description="没有符合条件的调度计划">
            <el-button v-if="canEdit" type="primary" @click="openDialog()">创建第一个计划</el-button>
          </el-empty>
        </template></template>
      </el-table>
      <footer class="pager">
        <ListPagination :page="query.page" :page-size="query.page_size" :total="pageQueryState.error ? null : (total)" :page-sizes="[20, 50, 100, 200]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { query.page = value; loadData() }" @size-change="value => { query.page_size = value; query.page = 1; handleSizeChange() }" />
      </footer>
    </section>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑调度计划' : '新增调度计划'" width="640px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="96px">
        <el-form-item label="计划名称" prop="name"><el-input v-model="form.name" maxlength="128" /></el-form-item>
        <el-form-item label="关联作业" prop="job_id">
          <el-select v-model="form.job_id" filterable placeholder="选择状态为 active 的作业" style="width:100%">
            <el-option v-for="job in activeJobs" :key="job.id" :label="job.name" :value="job.id"><span>{{ job.name }}</span><small class="option-meta">{{ job.strategy }} · #{{ job.id }}</small></el-option>
          </el-select>
          <span v-if="!activeJobs.length" class="form-hint warning">当前没有 active 作业，请先在“作业模板”中创建并启用作业。</span>
        </el-form-item>
        <el-form-item label="Cron" prop="cron_expr">
          <el-input v-model="form.cron_expr" class="cron-input" placeholder="*/5 * * * *" />
          <span class="form-hint">五段式：分钟 小时 日 月 星期。服务端会再次校验并计算下一执行时间。</span>
        </el-form-item>
        <div class="cron-presets" aria-label="Cron 快捷选择">
          <button v-for="preset in cronPresets" :key="preset.value" type="button" @click="form.cron_expr = preset.value"><strong>{{ preset.label }}</strong><code>{{ preset.value }}</code></button>
        </div>
        <el-form-item label="执行时区" prop="timezone">
          <el-select v-model="form.timezone" filterable allow-create style="width:100%">
            <el-option v-for="timezone in timezones" :key="timezone" :label="timezone" :value="timezone" />
          </el-select>
        </el-form-item>
        <el-form-item label="启用计划"><el-switch v-model="form.enabled" /><span class="switch-copy">启用后进入 30 秒到期扫描</span></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!activeJobs.length" @click="save">保存计划</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Edit, Plus, Refresh, Search, VideoPlay, WarningFilled } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import TableActions from '@/components/common/TableActions.vue'
import * as api from '@/api/automation'
import { formatTime } from '@/utils/format'
import { useAuthStore } from '@/stores/auth'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const auth = useAuthStore()
const rows = ref([])
const jobs = ref([])
const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const total = ref(0)
const dialogVisible = ref(false)
const formRef = ref()
const query = reactive({ page: 1, page_size: 20, keyword: '', enabled: null })
const form = reactive({ id: null, name: '', job_id: null, cron_expr: '0 2 * * *', timezone: 'Asia/Shanghai', enabled: true })
const timezones = ['Asia/Shanghai', 'UTC', 'Asia/Hong_Kong', 'Asia/Tokyo', 'Europe/London', 'America/New_York']
const cronPresets = [
  { label: '每 5 分钟', value: '*/5 * * * *' },
  { label: '每小时', value: '0 * * * *' },
  { label: '每天 02:00', value: '0 2 * * *' },
  { label: '工作日 09:00', value: '0 9 * * 1-5' },
]
const rules = {
  name: [{ required: true, message: '请输入计划名称', trigger: 'blur' }],
  job_id: [{ required: true, message: '请选择关联作业', trigger: 'change' }],
  cron_expr: [
    { required: true, message: '请输入 Cron 表达式', trigger: 'blur' },
    { validator: (_, value, callback) => String(value || '').trim().split(/\s+/).length === 5 ? callback() : callback(new Error('Cron 必须是五段式表达式')), trigger: 'blur' },
  ],
  timezone: [{ required: true, message: '请选择时区', trigger: 'change' }],
}

const activeJobs = computed(() => jobs.value.filter(job => job.status === 'active' && job.script_id))
const permissionSet = computed(() => new Set(auth.user?.permissions || []))
const isAdmin = computed(() => auth.user?.role === 'admin')
const canEdit = computed(() => isAdmin.value || permissionSet.value.has('automation_schedule:edit'))
const canDelete = computed(() => isAdmin.value || permissionSet.value.has('automation_schedule:delete'))
const canExecute = computed(() => isAdmin.value || permissionSet.value.has('automation_execution:execute'))
const enabledOnPage = computed(() => rows.value.filter(row => row.enabled).length)
const disabledOnPage = computed(() => rows.value.filter(row => !row.enabled).length)
const nearestRun = computed(() => rows.value.filter(row => row.enabled && row.next_run_at).map(row => row.next_run_at).sort()[0] || null)

function resetForm(row) {
  Object.assign(form, row ? {
    id: row.id,
    name: row.name,
    job_id: row.job_id,
    cron_expr: row.cron_expr,
    timezone: row.timezone,
    enabled: row.enabled,
  } : { id: null, name: '', job_id: activeJobs.value[0]?.id || null, cron_expr: '0 2 * * *', timezone: 'Asia/Shanghai', enabled: true })
}

function openDialog(row) {
  resetForm(row)
  dialogVisible.value = true
}

async function loadData() {
  return pageQueryState.run("loadData", async (_isCurrentQuery) => {

  loading.value = true
  loadError.value = ''
  try {
    const filters = { page: query.page, page_size: query.page_size }
    if (query.keyword.trim()) filters.keyword = query.keyword.trim()
    if (query.enabled !== null && query.enabled !== '') filters.enabled = query.enabled
    const [schedulePage, jobPage] = await Promise.all([
      api.listSchedules(filters),
      api.listJobs({ page: 1, page_size: 200 }),
    ])
 if (!_isCurrentQuery()) return;

    rows.value = (schedulePage?.items || []).map(row => ({ ...row, toggling: false }))
    total.value = schedulePage?.total || 0
    jobs.value = jobPage?.items || []
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadData", error);

    loadError.value = error.response?.data?.message || error.message || '调度计划读取失败'
  } finally {
    loading.value = false
  }

  })
}

async function save() {
  await formRef.value?.validate()
  saving.value = true
  try {
    const payload = { name: form.name.trim(), job_id: form.job_id, cron_expr: form.cron_expr.trim(), timezone: form.timezone, enabled: form.enabled }
    if (form.id) await api.updateSchedule(form.id, payload)
    else await api.createSchedule(payload)
    ElMessage.success(form.id ? '调度计划已更新' : '调度计划已创建')
    dialogVisible.value = false
    await loadData()
  } finally {
    saving.value = false
  }
}

async function toggleEnabled(row) {
  const desired = row.enabled
  row.toggling = true
  try {
    const updated = await api.updateSchedule(row.id, { enabled: desired })
    Object.assign(row, updated)
    ElMessage.success(desired ? '调度计划已启用' : '调度计划已停用')
  } catch (error) {
    row.enabled = !desired
  } finally {
    row.toggling = false
  }
}

async function runNow(row) {
  await ElMessageBox.confirm(`立即执行“${row.name}”关联的作业？本次操作会创建真实执行记录。`, '立即执行', { type: 'warning' })
  const execution = await api.runScheduleNow(row.id)
  ElMessage.success(`执行记录 ${execution.execution_id} 已创建`)
  await loadData()
}

async function remove(row) {
  await ElMessageBox.confirm(`删除调度计划“${row.name}”？历史执行记录会保留。`, '删除调度计划', { type: 'warning' })
  await api.deleteSchedule(row.id)
  ElMessage.success('调度计划已删除')
  if (rows.value.length === 1 && query.page > 1) query.page -= 1
  await loadData()
}

function rowActions(row) {
  return [
    { label: '立即执行', icon: VideoPlay, type: 'primary', pinned: true, show: canExecute.value, onClick: () => runNow(row) },
    { label: '编辑', icon: Edit, type: 'info', show: canEdit.value, onClick: () => openDialog(row) },
    { label: '删除', icon: Delete, type: 'danger', divided: true, show: canDelete.value, onClick: () => remove(row) },
  ]
}

function applyFilters() { query.page = 1; loadData() }
function resetFilters() { Object.assign(query, { page: 1, keyword: '', enabled: null }); loadData() }
function handleSizeChange() { query.page = 1; loadData() }

onMounted(loadData)
</script>

<style scoped>
.schedule-page{display:flex;flex-direction:column;gap:16px;min-width:0}.eyebrow{color:var(--color-primary);font:650 10px var(--font-mono);letter-spacing:.14em}.schedule-rail{display:grid;grid-template-columns:.7fr .7fr .7fr 1.45fr;gap:1px;border:1px solid var(--border-color);background:var(--divider)}.schedule-rail article{display:flex;min-height:116px;flex-direction:column;justify-content:center;padding:18px 20px;background:var(--bg-container)}.schedule-rail span,.schedule-rail small{color:var(--text-tertiary);font-size:10px}.schedule-rail strong{margin:7px 0 4px;color:var(--text-primary);font:650 28px var(--font-mono);font-variant-numeric:tabular-nums}.schedule-rail .next-run{background:radial-gradient(circle at 92% 12%,rgba(77,203,255,.11),transparent 42%),var(--bg-container)}.schedule-rail .next-run strong{font-size:17px}.control-strip{display:grid;grid-template-columns:minmax(220px,1fr) 150px minmax(250px,1fr) auto auto;align-items:center;gap:10px;padding:12px 14px;border:1px solid var(--border-color);background:var(--bg-container)}.scan-note{display:flex;align-items:center;gap:8px;color:var(--text-tertiary);font-size:11px}.scan-note i{width:6px;height:6px;border-radius:50%;background:var(--color-success);box-shadow:0 0 8px var(--color-success)}.inline-error{display:flex;align-items:center;gap:10px;padding:12px 14px;border:1px solid color-mix(in srgb,var(--color-danger) 35%,transparent);background:color-mix(in srgb,var(--color-danger) 7%,var(--bg-container));color:var(--color-danger)}.inline-error span{flex:1}.schedule-table{border:1px solid var(--border-color);background:var(--bg-container)}.schedule-table>header{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;padding:17px 18px 13px;border-bottom:1px solid var(--divider)}.schedule-table h3{margin:4px 0 0;font-size:17px}.schedule-table header p{max-width:55ch;margin:0;color:var(--text-tertiary);font-size:11px}.schedule-name,.schedule-id,.job-id{display:block}.schedule-name{color:var(--text-primary);font-weight:600}.schedule-id,.job-id{margin-top:4px;color:var(--text-tertiary);font:9px var(--font-mono);letter-spacing:.06em}.schedule-table code,.cron-presets code,.cron-input :deep(input){font-family:var(--font-mono)}.schedule-table code{padding:4px 7px;border:1px solid var(--divider);background:var(--surface-hover);color:var(--color-primary);font-size:11px}.muted{color:var(--text-disabled)}.pager{display:flex;justify-content:flex-end;padding:13px 16px;border-top:1px solid var(--divider)}.form-hint{display:block;margin-top:5px;color:var(--text-tertiary);font-size:10px;line-height:1.5}.form-hint.warning{color:var(--color-warning)}.switch-copy{margin-left:10px;color:var(--text-tertiary);font-size:11px}.cron-presets{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;margin:-4px 0 18px 96px;background:var(--divider)}.cron-presets button{display:grid;gap:5px;padding:10px;border:0;background:var(--surface-hover);color:inherit;text-align:left;cursor:pointer;transition:background var(--motion),transform var(--motion)}.cron-presets button:hover{background:var(--bg-container-strong)}.cron-presets button:active{transform:translateY(1px)}.cron-presets strong{font-size:10px}.cron-presets code{color:var(--color-primary);font-size:9px}.option-meta{float:right;margin-left:24px;color:var(--text-tertiary)}
@media(max-width:1100px){.schedule-rail{grid-template-columns:repeat(2,1fr)}.control-strip{grid-template-columns:1fr 150px}.scan-note{grid-column:1/-1}.cron-presets{grid-template-columns:repeat(2,1fr)}}@media(max-width:720px){.schedule-rail{grid-template-columns:1fr}.control-strip{grid-template-columns:1fr}.cron-presets{margin-left:0}}
</style>
