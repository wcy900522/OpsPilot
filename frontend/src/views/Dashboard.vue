<template>
  <section class="ops-cockpit">
    <PageHeader
      title="运维驾驶舱"
      description="聚合告警、失败任务、变更风险与平台服务状态，按优先级进入真实处置页面"
      icon="Monitor"
      accent="#4dcbff"
    >
      <template #actions>
        <span class="observed-at">数据观测 {{ formatTime(observedAt) }}</span>
        <el-button :loading="loading" @click="loadAll">
          <el-icon><Refresh /></el-icon>刷新态势
        </el-button>
      </template>
    </PageHeader>

    <div v-if="loadError" class="degraded-banner" role="status">
      <el-icon><WarningFilled /></el-icon>
      <div>
        <strong>部分运营数据暂不可用</strong>
        <span>{{ loadError }}</span>
      </div>
      <el-button text @click="loadAll">重新读取</el-button>
    </div>

    <section v-loading="loading && !summary" class="situation-stage" aria-label="今日运维态势">
      <article class="situation-lead" :class="situationTone">
        <div class="lead-copy">
          <span class="eyebrow">24H OPERATIONS</span>
          <h2>{{ situationTitle }}</h2>
          <p>{{ situationDescription }}</p>
        </div>
        <div class="attention-count">
          <span>待关注信号</span>
          <strong>{{ attentionCount }}</strong>
          <small>来自告警、任务、发布与集群状态</small>
        </div>
        <div class="lead-orbit" aria-hidden="true">
          <i v-for="index in 3" :key="index" :style="{ '--orbit-index': index }"></i>
          <span></span>
        </div>
      </article>

      <div class="signal-board">
        <button
          v-for="signal in primarySignals"
          :key="signal.key"
          type="button"
          class="signal-row"
          :class="`is-${signal.tone}`"
          @click="go(signal.route)"
        >
          <span class="signal-icon"><el-icon><component :is="signal.icon" /></el-icon></span>
          <span class="signal-copy"><small>{{ signal.label }}</small><strong>{{ signal.value }}</strong></span>
          <span class="signal-context">{{ signal.context }}</span>
          <el-icon class="signal-arrow"><ArrowRight /></el-icon>
        </button>
      </div>
    </section>

    <section class="focus-strip" aria-label="待处置队列">
      <header>
        <div><span class="eyebrow">ACTION QUEUE</span><h3>按影响优先处置</h3></div>
        <p>这里只显示行动入口；资产结构与费用分析分别归属云资源和 FinOps。</p>
      </header>
      <div class="focus-list">
        <button
          v-for="item in focusItems"
          :key="item.key"
          type="button"
          :class="`focus-${item.tone}`"
          @click="go(item.route)"
        >
          <span class="focus-index">{{ item.index }}</span>
          <span><strong>{{ item.title }}</strong><small>{{ item.description }}</small></span>
          <b>{{ item.value }}</b>
          <el-icon><Right /></el-icon>
        </button>
      </div>
    </section>

    <section class="operations-grid">
      <article class="activity-panel">
        <header class="panel-heading">
          <div><span class="eyebrow">ACTIVITY</span><h3>运营事件流</h3></div>
          <span>最近 {{ activity.length }} 条</span>
        </header>
        <div v-if="activity.length" class="timeline">
          <button
            v-for="item in activity"
            :key="`${item.source_type}-${item.source_id}`"
            type="button"
            class="timeline-row"
            @click="go(item.route)"
          >
            <span class="timeline-mark" :class="eventTone(item)"><i /></span>
            <span class="timeline-source">{{ sourceLabel(item.source_type) }}</span>
            <span class="timeline-content">
              <strong>{{ item.title }}</strong>
              <small>{{ item.summary || '没有附加说明' }}</small>
            </span>
            <StatusTag :status="item.status" />
            <time>{{ formatTime(item.occurred_at) }}</time>
          </button>
        </div>
        <el-empty v-else description="当前没有运营事件" :image-size="66" />
      </article>

      <aside class="health-panel">
        <header class="panel-heading">
          <div><span class="eyebrow">SERVICE HEALTH</span><h3>平台服务健康</h3></div>
          <span>{{ healthyServiceCount }}/{{ services.length }} 正常</span>
        </header>
        <div class="health-list">
          <button v-for="service in services" :key="service.key" type="button" @click="go(service.route)">
            <span class="health-pulse" :class="service.status"><i /></span>
            <span :title="`${service.source || ''} · ${service.observed_at || ''}`">
              <strong>{{ service.name }}</strong>
              <small>{{ service.detail }}<template v-if="service.latency_ms != null"> · {{ service.latency_ms }}ms</template></small>
            </span>
            <StatusTag :status="service.status" :label="serviceStatusLabel(service.status)" />
          </button>
        </div>
        <div class="health-legend">
          <span><i class="healthy" />正常</span>
          <span><i class="degraded" />降级</span>
          <span><i class="unavailable" />不可用</span>
          <span><i class="unconfigured" />未配置</span>
        </div>
      </aside>
    </section>

    <nav class="quick-actions" aria-label="常用工作入口">
      <span class="eyebrow">QUICK ACCESS</span>
      <button v-for="item in quickActions" :key="item.route" type="button" @click="go(item.route)">
        <el-icon><component :is="item.icon" /></el-icon>
        <span><strong>{{ item.label }}</strong><small>{{ item.note }}</small></span>
        <el-icon><ArrowRight /></el-icon>
      </button>
    </nav>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  Bell,
  Connection,
  DataAnalysis,
  Operation,
  Platform,
  Refresh,
  Right,
  SetUp,
  Upload,
  WarningFilled,
} from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import * as dashboardApi from '@/api/dashboard'
import { formatTime } from '@/utils/format'

const router = useRouter()
const summary = ref(null)
const activity = ref([])
const services = ref([])
const loading = ref(false)
const loadError = ref('')

const observedAt = computed(() => summary.value?.observed_at || new Date().toISOString())
const attentionCount = computed(() => {
  const data = summary.value || {}
  return Number(data.alerts?.critical || 0)
    + Number(data.cloud_sync?.failed || 0)
    + Number(data.cloud_operations?.failed || 0)
    + Number(data.automation?.failed || 0)
    + Number(data.delivery?.failed || 0)
    + Number(data.kubernetes?.unhealthy || 0)
})
const situationTone = computed(() => ({ 'has-critical': Number(summary.value?.alerts?.critical || 0) > 0, 'has-attention': attentionCount.value > 0 }))
const situationTitle = computed(() => attentionCount.value ? `${attentionCount.value} 个信号需要确认` : '当前运行态势稳定')
const situationDescription = computed(() => attentionCount.value
  ? '优先处理严重告警与失败变更，再检查同步、自动化和集群接入状态。'
  : '过去 24 小时未发现严重告警或关键执行失败，继续关注服务健康变化。')

const primarySignals = computed(() => {
  const data = summary.value || {}
  return [
    { key: 'alerts', label: '活动告警', value: data.alerts?.active || 0, context: `严重 ${data.alerts?.critical || 0}`, tone: data.alerts?.critical ? 'danger' : data.alerts?.active ? 'warning' : 'success', icon: Bell, route: '/monitoring/alerts' },
    { key: 'sync', label: '同步失败', value: data.cloud_sync?.failed || 0, context: '最近 24 小时', tone: data.cloud_sync?.failed ? 'danger' : 'success', icon: Connection, route: '/cmdb/sync-tasks' },
    { key: 'cloud', label: '云操作失败', value: data.cloud_operations?.failed || 0, context: `积压 ${data.cloud_operations?.backlog || 0}`, tone: data.cloud_operations?.failed ? 'danger' : data.cloud_operations?.backlog ? 'warning' : 'success', icon: Operation, route: '/cloud-resource-center/operations' },
    { key: 'automation', label: '自动化失败', value: data.automation?.failed || 0, context: '最近 24 小时', tone: data.automation?.failed ? 'danger' : 'success', icon: SetUp, route: '/automation/history' },
    { key: 'delivery', label: '发布失败', value: data.delivery?.failed || 0, context: `回滚 ${data.delivery?.rollback || 0}`, tone: data.delivery?.failed ? 'danger' : data.delivery?.rollback ? 'warning' : 'success', icon: Upload, route: '/cicd/history' },
    { key: 'kubernetes', label: '集群异常', value: data.kubernetes?.unhealthy || 0, context: `接入 ${data.kubernetes?.configured || 0}`, tone: data.kubernetes?.unhealthy ? 'danger' : data.kubernetes?.configured ? 'success' : 'neutral', icon: Platform, route: '/kubernetes/overview' },
  ]
})

const focusItems = computed(() => [
  { key: 'critical', index: '01', title: '严重活动告警', description: '需要立即确认影响范围与负责人', value: summary.value?.alerts?.critical || 0, tone: Number(summary.value?.alerts?.critical || 0) ? 'danger' : 'quiet', route: '/monitoring/alerts' },
  { key: 'failed-change', index: '02', title: '失败变更与执行', description: '云操作、自动化和发布失败合计', value: Number(summary.value?.cloud_operations?.failed || 0) + Number(summary.value?.automation?.failed || 0) + Number(summary.value?.delivery?.failed || 0), tone: 'warning', route: '/cloud-resource-center/operations' },
  { key: 'sync', index: '03', title: '资源同步异常', description: '检查账号权限、限流与 Provider 连接', value: summary.value?.cloud_sync?.failed || 0, tone: 'info', route: '/cmdb/sync-tasks' },
  { key: 'cluster', index: '04', title: 'Kubernetes 接入状态', description: '驾驶舱读取 Kubernetes API 主动探测的短 TTL 快照', value: summary.value?.kubernetes?.unhealthy || 0, tone: 'accent', route: '/kubernetes/overview' },
])

const quickActions = [
  { label: '告警中心', note: '确认与恢复活动告警', icon: Bell, route: '/monitoring/alerts' },
  { label: '同步任务', note: '检查多云同步结果', icon: Connection, route: '/cmdb/sync-tasks' },
  { label: '容器平台', note: '进入多集群资源管理', icon: Platform, route: '/kubernetes/overview' },
  { label: '自动化执行', note: '执行作业并查看审计', icon: SetUp, route: '/automation/history' },
  { label: 'FinOps 云成本', note: '费用、预算与优化治理', icon: DataAnalysis, route: '/finops/overview' },
]

const healthyServiceCount = computed(() => services.value.filter((item) => item.status === 'healthy').length)

function serviceStatusLabel(status) {
  return ({ healthy: '正常', degraded: '降级', unavailable: '不可用', unconfigured: '未配置', unknown: '待探测' })[status] || status
}
function sourceLabel(source) {
  return ({ alert: '告警', cloud_sync: '同步', cloud_operation: '云变更', automation: '自动化' })[source] || source
}
function eventTone(item) {
  if (item.severity === 'critical' || item.severity === 'fatal' || item.status === 'failed') return 'danger'
  if (item.severity === 'warning' || item.status === 'pending') return 'warning'
  if (item.status === 'success' || item.status === 'resolved') return 'success'
  return 'info'
}
function go(route) { if (route) router.push(route) }

async function loadAll() {
  loading.value = true
  loadError.value = ''
  const results = await Promise.allSettled([
    dashboardApi.getOperationsSummary(),
    dashboardApi.getActivityFeed(30),
    dashboardApi.getServiceHealth(),
  ])
  if (results[0].status === 'fulfilled') summary.value = results[0].value
  if (results[1].status === 'fulfilled') activity.value = results[1].value?.items || []
  if (results[2].status === 'fulfilled') services.value = results[2].value?.items || []
  const failed = results.filter((item) => item.status === 'rejected')
  if (failed.length) loadError.value = `${failed.length} 个数据分区读取失败，已保留其余可用结果。`
  loading.value = false
}

onMounted(loadAll)
</script>

<style scoped>
.ops-cockpit { --cockpit-line: color-mix(in srgb, var(--border-color) 78%, transparent); display: flex; flex-direction: column; gap: 18px; min-width: 0; }
.observed-at { color: var(--text-tertiary); font: 11px var(--font-mono); }
.eyebrow { color: var(--color-primary); font: 650 10px var(--font-mono); letter-spacing: .15em; }
.degraded-banner { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border: 1px solid color-mix(in srgb, var(--color-warning) 34%, transparent); background: color-mix(in srgb, var(--color-warning) 7%, var(--bg-container)); color: var(--color-warning); }
.degraded-banner > div { display: grid; flex: 1; gap: 2px; }.degraded-banner span { color: var(--text-secondary); font-size: 12px; }

.situation-stage { display: grid; grid-template-columns: minmax(380px, 1.05fr) minmax(520px, 1.45fr); min-height: 292px; border: 1px solid var(--cockpit-line); background: var(--bg-container); overflow: hidden; }
.situation-lead { position: relative; display: flex; flex-direction: column; justify-content: space-between; min-height: 290px; padding: 28px 30px 24px; overflow: hidden; background: radial-gradient(circle at 86% 15%, rgba(77,203,255,.11), transparent 34%), color-mix(in srgb, var(--bg-container-strong) 74%, var(--bg-container)); border-right: 1px solid var(--cockpit-line); }
.situation-lead.has-attention { background: radial-gradient(circle at 86% 15%, rgba(240,180,90,.12), transparent 34%), color-mix(in srgb, var(--bg-container-strong) 74%, var(--bg-container)); }.situation-lead.has-critical { background: radial-gradient(circle at 86% 15%, rgba(255,102,122,.13), transparent 36%), color-mix(in srgb, var(--bg-container-strong) 74%, var(--bg-container)); }
.lead-copy { position: relative; z-index: 2; max-width: 520px; }.lead-copy h2 { max-width: 12ch; margin: 9px 0 10px; color: var(--text-primary); font-size: clamp(30px, 3.4vw, 48px); line-height: .98; letter-spacing: -.045em; text-wrap: balance; }.lead-copy p { max-width: 48ch; margin: 0; color: var(--text-secondary); font-size: 13px; line-height: 1.7; }
.attention-count { position: relative; z-index: 2; display: grid; width: max-content; grid-template-columns: auto auto; align-items: baseline; gap: 3px 14px; }.attention-count span { color: var(--text-secondary); font-size: 12px; }.attention-count strong { grid-row: span 2; color: var(--text-primary); font: 650 42px var(--font-mono); font-variant-numeric: tabular-nums; }.attention-count small { color: var(--text-tertiary); }
.lead-orbit { position: absolute; right: -54px; bottom: -62px; width: 240px; height: 240px; }.lead-orbit i { position: absolute; inset: calc(var(--orbit-index) * 20px); border: 1px solid rgba(77,203,255,.09); border-radius: 50%; }.lead-orbit span { position: absolute; inset: 102px; border-radius: 50%; background: var(--color-primary); box-shadow: 0 0 34px rgba(77,203,255,.65); }
.signal-board { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); background: var(--cockpit-line); gap: 1px; }
.signal-row { display: grid; grid-template-columns: 34px auto 1fr auto; align-items: center; gap: 11px; min-width: 0; padding: 17px 16px; border: 0; background: var(--bg-container); color: inherit; text-align: left; cursor: pointer; transition: background var(--motion), transform var(--motion); }.signal-row:hover { z-index: 1; background: var(--bg-container-strong); }.signal-row:active { transform: translateY(1px); }.signal-row:focus-visible { outline: 2px solid var(--color-primary); outline-offset: -2px; }
.signal-icon { display: grid; place-items: center; width: 32px; height: 32px; border: 1px solid var(--divider); color: var(--text-tertiary); background: var(--surface-hover); }.signal-copy { display: grid; gap: 3px; }.signal-copy small,.signal-context { color: var(--text-tertiary); font-size: 11px; }.signal-copy strong { color: var(--text-primary); font: 650 24px var(--font-mono); }.signal-context { justify-self: end; }.signal-arrow { color: var(--text-disabled); }.signal-row.is-danger .signal-icon,.signal-row.is-danger .signal-copy strong { color: var(--color-danger); }.signal-row.is-warning .signal-icon,.signal-row.is-warning .signal-copy strong { color: var(--color-warning); }.signal-row.is-success .signal-icon { color: var(--color-success); }

.focus-strip { padding: 20px; border: 1px solid var(--cockpit-line); background: var(--bg-container); }.focus-strip > header { display: flex; align-items: end; justify-content: space-between; gap: 24px; margin-bottom: 14px; }.focus-strip h3,.panel-heading h3 { margin: 5px 0 0; font-size: 18px; letter-spacing: -.02em; }.focus-strip header p { max-width: 58ch; margin: 0; color: var(--text-tertiary); font-size: 12px; text-align: right; }
.focus-list { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); border-top: 1px solid var(--cockpit-line); border-left: 1px solid var(--cockpit-line); }.focus-list button { position: relative; display: grid; grid-template-columns: auto 1fr auto; grid-template-rows: 1fr auto; gap: 10px 12px; min-height: 112px; padding: 15px; border: 0; border-right: 1px solid var(--cockpit-line); border-bottom: 1px solid var(--cockpit-line); background: transparent; color: inherit; text-align: left; cursor: pointer; transition: background var(--motion); }.focus-list button:hover { background: var(--surface-hover); }.focus-index { color: var(--text-disabled); font: 10px var(--font-mono); }.focus-list button > span:nth-child(2) { display: grid; gap: 6px; }.focus-list strong { font-size: 13px; }.focus-list small { color: var(--text-tertiary); font-size: 11px; line-height: 1.45; }.focus-list b { color: var(--text-primary); font: 650 25px var(--font-mono); }.focus-list .el-icon { grid-column: 3; color: var(--text-disabled); }.focus-list .focus-danger b { color: var(--color-danger); }.focus-list .focus-warning b { color: var(--color-warning); }.focus-list .focus-accent b { color: var(--color-primary); }

.operations-grid { display: grid; grid-template-columns: minmax(0,1.65fr) minmax(330px,.75fr); gap: 16px; }.activity-panel,.health-panel { min-width: 0; border: 1px solid var(--cockpit-line); background: var(--bg-container); }.panel-heading { display: flex; align-items: end; justify-content: space-between; gap: 16px; padding: 18px 19px 14px; border-bottom: 1px solid var(--cockpit-line); }.panel-heading > span { color: var(--text-tertiary); font-size: 11px; }
.timeline { max-height: 510px; overflow: auto; }.timeline-row { display: grid; grid-template-columns: 18px 68px minmax(0,1fr) auto 124px; align-items: center; gap: 10px; width: 100%; padding: 12px 17px; border: 0; border-bottom: 1px solid var(--divider); background: transparent; color: inherit; text-align: left; cursor: pointer; transition: background var(--motion); }.timeline-row:hover { background: var(--surface-hover); }.timeline-mark { position: relative; align-self: stretch; }.timeline-mark::after { position: absolute; top: 19px; bottom: -20px; left: 4px; width: 1px; background: var(--divider); content: ''; }.timeline-row:last-child .timeline-mark::after { display: none; }.timeline-mark i { position: absolute; top: 7px; left: 1px; width: 7px; height: 7px; border-radius: 50%; background: var(--text-disabled); }.timeline-mark.danger i { background: var(--color-danger); box-shadow: 0 0 8px color-mix(in srgb,var(--color-danger) 60%,transparent); }.timeline-mark.warning i { background: var(--color-warning); }.timeline-mark.success i { background: var(--color-success); }.timeline-mark.info i { background: var(--color-primary); }.timeline-source { color: var(--text-tertiary); font: 10px var(--font-mono); }.timeline-content { display: grid; min-width: 0; gap: 4px; }.timeline-content strong,.timeline-content small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.timeline-content strong { font-size: 12px; }.timeline-content small { color: var(--text-tertiary); font-size: 11px; }.timeline-row time { color: var(--text-tertiary); font: 10px var(--font-mono); text-align: right; }
.health-list { display: grid; }.health-list button { display: grid; grid-template-columns: 24px minmax(0,1fr) auto; align-items: center; gap: 10px; padding: 14px 16px; border: 0; border-bottom: 1px solid var(--divider); background: transparent; color: inherit; text-align: left; cursor: pointer; transition: background var(--motion); }.health-list button:hover { background: var(--surface-hover); }.health-list button > span:nth-child(2) { display: grid; min-width: 0; gap: 4px; }.health-list strong { font-size: 12px; }.health-list small { overflow: hidden; color: var(--text-tertiary); font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }.health-pulse { display: grid; place-items: center; width: 20px; height: 20px; border: 1px solid var(--divider); }.health-pulse i { width: 6px; height: 6px; border-radius: 50%; background: var(--text-disabled); }.health-pulse.healthy i,.health-legend i.healthy { background: var(--color-success); }.health-pulse.degraded i,.health-legend i.degraded { background: var(--color-warning); }.health-pulse.unavailable i,.health-legend i.unavailable { background: var(--color-danger); }.health-pulse.unconfigured i,.health-legend i.unconfigured { background: var(--text-disabled); }.health-legend { display: flex; flex-wrap: wrap; gap: 13px; padding: 13px 16px; color: var(--text-tertiary); font-size: 10px; }.health-legend span { display: inline-flex; align-items: center; gap: 5px; }.health-legend i { width: 5px; height: 5px; border-radius: 50%; }
.quick-actions { display: grid; grid-template-columns: 110px repeat(5,minmax(0,1fr)); align-items: stretch; border: 1px solid var(--cockpit-line); background: var(--cockpit-line); gap: 1px; }.quick-actions > .eyebrow { display: flex; align-items: center; padding: 16px; background: var(--bg-container-strong); }.quick-actions button { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 10px; min-width: 0; padding: 15px 13px; border: 0; background: var(--bg-container); color: inherit; text-align: left; cursor: pointer; transition: background var(--motion); }.quick-actions button:hover { background: var(--bg-container-strong); }.quick-actions button > .el-icon:first-child { color: var(--color-primary); }.quick-actions button > .el-icon:last-child { color: var(--text-disabled); }.quick-actions button span { display: grid; min-width: 0; gap: 3px; }.quick-actions strong { font-size: 11px; }.quick-actions small { overflow: hidden; color: var(--text-tertiary); font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 1250px) { .situation-stage { grid-template-columns: 1fr; }.situation-lead { border-right: 0; border-bottom: 1px solid var(--cockpit-line); }.focus-list { grid-template-columns: repeat(2,1fr); }.quick-actions { grid-template-columns: repeat(3,1fr); }.quick-actions > .eyebrow { grid-column: 1/-1; } }
@media (max-width: 920px) { .operations-grid { grid-template-columns: 1fr; }.signal-board { min-height: 260px; }.timeline-row { grid-template-columns: 16px 58px minmax(0,1fr) auto; }.timeline-row time { display: none; } }
@media (max-width: 680px) { .situation-stage { border-left: 0; border-right: 0; }.situation-lead { min-height: 270px; padding: 24px 18px; }.signal-board,.focus-list { grid-template-columns: 1fr; }.focus-strip { padding: 17px 0; border-left: 0; border-right: 0; }.focus-strip > header { align-items: start; padding: 0 16px; flex-direction: column; }.focus-strip header p { text-align: left; }.quick-actions { grid-template-columns: 1fr; }.quick-actions > .eyebrow { grid-column: auto; }.timeline-row { grid-template-columns: 16px minmax(0,1fr) auto; }.timeline-source { display: none; } }
</style>
