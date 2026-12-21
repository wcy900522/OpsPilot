<template>
  <section ref="cockpitRoot" class="ops-cockpit page-container">
    <DigitalHeader
      :observed-at="observedAt"
      :countdown="remainingSeconds"
      :loading="loading"
      :fullscreen="fullscreen"
      :paused="paused"
      @toggle-pause="paused = !paused"
      @refresh="refreshNow"
      @toggle-fullscreen="toggleFullscreen"
    />

    <div v-if="loadError" class="degraded-banner" role="status">
      <el-icon><WarningFilled /></el-icon>
      <div><strong>部分运营数据暂不可用</strong><span>{{ loadError }}</span></div>
      <el-button text @click="refreshNow">重新读取</el-button>
    </div>

    <section class="metric-rail" aria-label="核心运营信号" :aria-busy="pending.summary">
      <template v-if="pending.summary && !summary"><el-skeleton v-for="index in 8" :key="index" :rows="2" class="metric-skeleton" /></template>
      <template v-else>
      <DigitalMetricCard
        v-for="metric in coreMetrics"
        :key="metric.key"
        :label="metric.label"
        :value="metric.value"
        :context="metric.context"
        :tone="metric.tone"
        :icon="metric.icon"
        :display="metric.display"
        @select="selectMetric(metric)"
      />
      </template>
    </section>

    <section class="cockpit-priority" aria-label="运行与处置">
      <SignalTrend :series="trends" :activity="taskActivity" :activity-error="activityError" :signal-error="signalError" :signal-stale="signalStale" :signal-loading="pending.signals" :activity-loading="pending.tasks" />
      <PriorityPanel :summary="summary" :governance="governance" :execution-failures="executionFailures" :stale="summaryFailed || summaryStale" :kubernetes-valid="kubernetesValid" @risk-click="goRisk" />
    </section>
    <section class="cockpit-relations" aria-label="跨域关联与接入">
      <ResourceTopology :nodes="topologyNodes" :edges="topologyEdges" :loading="pending.summary && !summary" @node-click="goNode" />
      <ServiceHealthPanel :services="services" :failed="servicesFailed" @service-click="goService" />
    </section>
    <section class="cockpit-bottom" aria-label="执行与事件">
      <TaskOutcomes :activity="taskActivity" :failed="activityError" />
      <EventSources :events="activity" :failed="eventsFailed" :stale="eventsStale" :loading="pending.events" />
      <RealtimeStream :events="activity" :failed="eventsFailed" :stale="eventsStale" :loading="pending.events" @event-click="goEvent" />
    </section>
    <el-drawer v-model="showExecutionSources" title="失败执行来源" size="min(420px, 100%)">
      <p class="scope-note">按摘要时间前 24 小时的创建时间筛选。明细仅显示当前账号可见的记录。</p>
      <p v-if="observedAt" class="scope-note">摘要时间：{{ formatTime(observedAt) }}</p>
      <router-link v-for="item in executionSources" :key="item.path" class="execution-source" :to="{path:item.path, query:item.query}">
        <span>{{ item.label }}</span><strong>{{ item.count == null ? '未知' : item.count }}</strong><el-icon aria-hidden="true"><ArrowRight /></el-icon>
      </router-link>
    </el-drawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Bell, Connection, Operation, Platform, SetUp, WarningFilled } from '@element-plus/icons-vue'
import { formatTime } from '@/utils/format'
import DigitalHeader from '@/components/dashboard/DigitalHeader.vue'
import DigitalMetricCard from '@/components/dashboard/DigitalMetricCard.vue'
import RealtimeStream from '@/components/dashboard/RealtimeStream.vue'
import ResourceTopology from '@/components/dashboard/ResourceTopology.vue'
import PriorityPanel from '@/components/dashboard/PriorityPanel.vue'
import ServiceHealthPanel from '@/components/dashboard/ServiceHealthPanel.vue'
import TaskOutcomes from '@/components/dashboard/TaskOutcomes.vue'
import EventSources from '@/components/dashboard/EventSources.vue'
import SignalTrend from '@/components/dashboard/SignalTrend.vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
const {now} = useUiPreferences()
import { useAutoRefresh } from '@/composables/useAutoRefresh'
import { isDashboardFresh, serviceSnapshotStatus } from '@/utils/dashboard-state'
import * as dashboardApi from '@/api/dashboard'
import type {
  DashboardActivityFeed,
  DashboardTaskActivity,
  DashboardEvent,
  DashboardGovernanceSummary,
  DashboardMetricView,
  DashboardOperationsSummary,
  DashboardRouteTarget,
  DashboardService,
  DashboardServiceHealth,
  DashboardSignalTrends,
  DashboardTopologyEdge,
  DashboardTopologyNode,
  HealthStatus,
} from '@/types/dashboard'

const router = useRouter()
const cockpitRoot = ref<HTMLElement | null>(null)
const summary = ref<DashboardOperationsSummary | null>(null)
const activity = ref<DashboardEvent[]>([])
const eventsObservedAt = ref<string | null>(null)
const eventsFailed = ref(false)
const services = ref<DashboardService[]>([])
const governance = ref<DashboardGovernanceSummary | null>(null)
const trends = ref<DashboardSignalTrends['series']>([])
const taskActivity = ref<DashboardTaskActivity | null>(null)
const activityError = ref(false)
const signalError = ref(false)
const signalsObservedAt = ref<string | null>(null)
const summaryFailed = ref(false)
const servicesFailed = ref(false)
const partitionLabels = { summary:'运营摘要', events:'事件流', services:'服务健康', governance:'成本治理摘要', signals:'信号趋势', tasks:'任务运行活动' }
type Partition = keyof typeof partitionLabels
const pending = reactive({summary:false, events:false, services:false, governance:false, signals:false, tasks:false})
const loading = computed(() => Object.values(pending).some(Boolean))
const failures = reactive(new Set<Partition>())
const loadError = computed(() => failures.size ? `${Array.from(failures, key => partitionLabels[key]).join('、')}读取失败，已保留其余可用结果。` : '')
let disposed = false
const fullscreen = ref(false)

const summaryStale = computed(() => !!summary.value && !isDashboardFresh(summary.value.observed_at, now.value))
const summaryValid = computed(() => !!summary.value && !summaryFailed.value && !summaryStale.value)
const governanceValid = computed(() => !!governance.value?.available && isDashboardFresh(governance.value.observed_at, now.value))
const eventsStale = computed(() => !!eventsObservedAt.value && !isDashboardFresh(eventsObservedAt.value, now.value))
const signalStale = computed(() => !!signalsObservedAt.value && !isDashboardFresh(signalsObservedAt.value, now.value))
const kubernetesValid = computed(() => summaryValid.value && ['healthy', 'degraded', 'unavailable'].includes(serviceStatus('kubernetes')))
const observedAt = computed(() => summary.value?.observed_at || null)
const governanceTarget = computed(() => ({path:'/finops/overview',query:{focus:'risk',billing_cycle:governance.value?.billing_cycle || undefined}}))
const syncFailureTarget = computed(() => ({ path: '/cmdb/sync-tasks', query: { status: 'failed', observed_at: observedAt.value || undefined } }))
const showExecutionSources = ref(false)
const executionSources = computed(() => {
  const s = summaryValid.value ? summary.value : null
  return [
    {label:'云操作', path:'/cloud-resource-center/operations', count:s?.cloud_operations?.failed},
    {label:'自动化执行', path:'/automation/executions', count:s?.automation?.failed},
    {label:'发布', path:'/cicd/releases', count:s?.delivery?.failed},
  ].map(item => ({...item, query:{status:'failed', observed_at:observedAt.value || undefined}, count:typeof item.count === 'number' && Number.isSafeInteger(item.count) && item.count >= 0 ? item.count : null}))
})
const executionFailures = computed(() => executionSources.value.reduce<number|null>((sum, item) =>
  sum == null || item.count == null ? null : sum + item.count, 0))
const costRiskCount = computed(() => governanceValid.value
  ? Number(governance.value.budget_warning_count || 0) + Number(governance.value.cost_anomaly_count || 0)
  : null)

const coreMetrics = computed<DashboardMetricView[]>(() => {
  const d = summary.value
  const valid = summaryValid.value
  const k8sValid = kubernetesValid.value
  const monitorValid = valid && ['healthy','degraded','unavailable'].includes(serviceStatus('monitoring'))
  const g = governance.value
  const totalGovernance = governanceValid.value ? Number(g.budget_warning_count ?? 0) + Number(g.cost_anomaly_count ?? 0) + Number(g.optimization_count ?? 0) : null
  return [
    {key:'alerts',label:'活动告警',value:valid ? d.alerts.active : null,context:valid ? `严重 ${d.alerts.critical} · 当前活动` : '摘要不可用',tone:valid ? d.alerts.critical ? 'danger' : d.alerts.active ? 'warning' : 'success' : 'neutral',icon:Bell,target:{path:'/monitoring/alerts',query:{status:'firing,active'}}},
    {key:'execution',label:'失败执行',value:executionFailures.value,context:'云操作 / 自动化 / 发布 · 24H',tone:executionFailures.value == null ? 'neutral' : executionFailures.value ? 'danger' : 'success',icon:Operation},
    {key:'sync',label:'同步失败',value:valid ? d.cloud_sync.failed : null,context:'按同步开始时间 · 24H',tone:valid ? d.cloud_sync.failed ? 'danger' : 'success' : 'neutral',icon:Connection,target:syncFailureTarget.value},
    {key:'kubernetes',label:'异常集群',value:k8sValid ? d.kubernetes.unhealthy : null,context:k8sValid ? `共 ${d.kubernetes.configured} 个已配置集群` : d?.kubernetes.status === 'unconfigured' ? '尚未配置集群' : '快照未知或过期',tone:k8sValid ? d.kubernetes.unhealthy ? 'danger' : 'success' : 'neutral',icon:Platform,target:{path:'/kubernetes/overview'}},
    {key:'backlog',label:'云任务积压',value:valid ? d.cloud_operations.backlog : null,context:'排队与执行中 · 不等于故障',tone:valid ? 'info' : 'neutral',icon:Operation,target:{path:'/cloud-resource-center/tasks'}},
    {key:'monitoring',label:'监控接入',value:monitorValid ? d.monitoring.healthy : null,display:monitorValid ? `${d.monitoring.healthy} / ${d.monitoring.configured}` : '—',context:monitorValid ? '健康 / 已配置数据源' : d?.monitoring.status === 'unconfigured' ? '尚未配置监控数据源' : '快照未知或过期',tone:monitorValid ? d.monitoring.status === 'healthy' ? 'success' : 'warning' : 'neutral',icon:Connection,target:{path:'/monitoring/overview'}},
    {key:'rollback',label:'发布回滚',value:valid ? d.delivery.rollback : null,context:'已触发回滚的发布记录 · 24H',tone:valid ? 'info' : 'neutral',icon:Operation,target:{path:'/cicd/releases',query:{rollback_triggered:'true',observed_at:observedAt.value || undefined}}},
    {key:'governance',label:'成本治理信号',value:totalGovernance,context:governanceValid.value ? `预算 ${g.budget_warning_count} · 异常 ${g.cost_anomaly_count} · 建议 ${g.optimization_count}` : '治理摘要不可用或过期',tone:governanceValid.value ? costRiskCount.value ? 'warning' : 'info' : 'neutral',icon:SetUp,target:governanceTarget.value},
  ]
})

function serviceStatus(key: string): HealthStatus {
  const service = services.value.find(item => item.key === key)
  if (!service) return 'unknown'
  const status = serviceSnapshotStatus(service, now.value, servicesFailed.value)
  return status === 'stale' ? 'unknown' : status
}

const topologyNodes = computed<DashboardTopologyNode[]>(() => {
  const data = summary.value
  const metricWindow = data?.window_hours ? `近 ${data.window_hours} 小时` : undefined
  const anyUnavailable = services.value.some((item) => serviceStatus(item.key) === 'unavailable')
  const anyDegraded = services.value.some((item) => serviceStatus(item.key) === 'degraded')
  const coreStatus: HealthStatus = anyUnavailable ? 'unavailable' : anyDegraded ? 'degraded' : services.value.length && services.value.every(item => serviceStatus(item.key) === 'healthy') ? 'healthy' : 'unknown'
  return [
    { id: 'ich', type: 'core', label: 'InfraControlHub', status: coreStatus, metric_label: '服务状态项', value: servicesFailed.value ? null : services.value.length || null },
    { id: 'cloud_sync', type: 'domain', label: '多云同步', status: serviceStatus('cloud_sync'), metric_label: '失败任务', metric_window: metricWindow, value: (summaryFailed.value || summaryStale.value) ? null : data?.cloud_sync.failed ?? null, route: '/cmdb/sync-tasks' },
    { id: 'monitoring', type: 'domain', label: '可观测性', status: serviceStatus('monitoring'), metric_label: '活动告警', value: (summaryFailed.value || summaryStale.value) ? null : data?.alerts.active ?? null, route: '/monitoring/overview' },
    { id: 'kubernetes', type: 'domain', label: 'Kubernetes', status: serviceStatus('kubernetes'), metric_label: '异常集群', value: kubernetesValid.value ? data?.kubernetes.unhealthy ?? null : null, route: '/kubernetes/overview' },
    { id: 'delivery', type: 'domain', label: '交付中心', status: serviceStatus('delivery'), metric_label: '失败发布', metric_window: metricWindow, value: (summaryFailed.value || summaryStale.value) ? null : data?.delivery.failed ?? null, route: '/cicd/history' },
    { id: 'automation', type: 'domain', label: '自动化', status: serviceStatus('automation'), metric_label: '失败执行', metric_window: metricWindow, value: (summaryFailed.value || summaryStale.value) ? null : data?.automation.failed ?? null, route: '/automation/executions' },
    {
      id: 'finops', type: 'domain', label: 'FinOps',
      status: serviceStatus('finops'),
      status_scope: '每日计划',
      metric_label: '预算预警', value: governanceValid.value ? governance.value?.budget_warning_count ?? null : null, route: '/finops/overview',
    },
  ]
})

const topologyEdges = computed<DashboardTopologyEdge[]>(() => topologyNodes.value
  .filter((node) => node.id !== 'ich')
  .map((node) => ({
    id: `${node.id}-ich`, source: node.id, target: 'ich', type: 'operations_signal', status: node.status, animated: node.status === 'healthy',
  })))

async function loadAll() {
  if (disposed || loading.value) return
  async function read<T>(key: Partition, request: () => Promise<T>, accept: (value: T) => void, setFailed: (failed: boolean) => void) {
    pending[key] = true
    try {
      const value = await request()
      if (disposed) return
      accept(value)
      failures.delete(key)
      setFailed(false)
    } catch {
      if (disposed) return
      failures.add(key)
      setFailed(true)
    } finally {
      if (!disposed) pending[key] = false
    }
  }
  await Promise.all([
    read('summary', dashboardApi.getOperationsSummary, (d:DashboardOperationsSummary) => { summary.value = d }, failed => { summaryFailed.value = failed }),
    read('events', () => dashboardApi.getActivityFeed(30), (d:DashboardActivityFeed) => {
      activity.value = d.items
      eventsObservedAt.value = d.observed_at
    }, failed => { eventsFailed.value = failed }),
    read('services', dashboardApi.getServiceHealth, (d:DashboardServiceHealth) => { services.value = d.items }, failed => { servicesFailed.value = failed }),
    read('governance', dashboardApi.getGovernanceSummary, (d:DashboardGovernanceSummary) => { governance.value = d }, failed => { if (failed) governance.value = null }),
    read('signals', () => dashboardApi.getSignalTrends(24, 60), (d:DashboardSignalTrends) => {
      trends.value = d.series
      signalsObservedAt.value = d.observed_at
    }, failed => { signalError.value = failed }),
    read('tasks', dashboardApi.getTaskActivity, (d:DashboardTaskActivity) => { taskActivity.value = d }, failed => { activityError.value = failed }),
  ])
}

const { remainingSeconds, paused, refreshNow } = useAutoRefresh(loadAll)

function go(target?: DashboardRouteTarget | string | null) {
  if (!target) return
  if (typeof target === 'string') void router.push(target)
  else void router.push({ path: target.path, query: target.query })
}
function goEvent(event: DashboardEvent) { go(event.target || event.route) }
function goService(service: DashboardService) { go(service.route) }
function goNode(node: DashboardTopologyNode) { go(node.route) }
function selectMetric(metric: DashboardMetricView) {
  if (metric.key === 'execution') showExecutionSources.value = true
  else go(metric.target)
}
function goRisk(key: string) {
  if (key === 'executions') { showExecutionSources.value = true; return }
  const targets: Record<string, DashboardRouteTarget> = {
    alerts: { path: '/monitoring/alerts', query: { status: 'firing,active', severity:'critical,fatal' } },
    sync: syncFailureTarget.value,
    kubernetes: { path: '/kubernetes/overview', query: { health: 'unhealthy' } },
    cost: governanceTarget.value,
  }
  go(targets[key])
}

async function toggleFullscreen() {
  if (!document.fullscreenElement && cockpitRoot.value) await cockpitRoot.value.requestFullscreen()
  else if (document.fullscreenElement) await document.exitFullscreen()
}
function onFullscreenChange() { fullscreen.value = document.fullscreenElement === cockpitRoot.value }

onMounted(() => {
  document.addEventListener('fullscreenchange', onFullscreenChange)
  void loadAll()
})
onBeforeUnmount(() => {
  disposed = true
  document.removeEventListener('fullscreenchange', onFullscreenChange)
})
</script>

<style scoped>
.scope-note{color:var(--text-secondary);line-height:1.6;margin:0 0 12px}.execution-source{display:flex;align-items:center;gap:12px;min-height:44px;padding:8px 4px;border-bottom:1px solid var(--divider);color:var(--text-primary);text-decoration:none}.execution-source strong{margin-inline-start:auto;font-variant-numeric:tabular-nums}.execution-source:focus-visible{outline:2px solid var(--color-primary);outline-offset:2px}
.ops-cockpit{position:relative;isolation:isolate;gap:16px;min-width:0;color:var(--text-secondary);background:radial-gradient(circle at 50% 0,rgba(54,183,232,.045),transparent 40%),var(--bg-page)}
.ops-cockpit:fullscreen{width:100%;max-width:none;height:100dvh;padding:20px;overflow:auto}
.degraded-banner{display:flex;align-items:center;gap:12px;padding:12px 16px;border:1px solid var(--color-warning);background:var(--bg-container);color:var(--color-warning)}.degraded-banner>div{display:grid;flex:1;gap:4px}.degraded-banner span{font-size:13px;color:var(--text-secondary)}
.metric-skeleton{min-height:108px;padding:18px;border:1px solid var(--border-color);background:var(--bg-container)}
.metric-rail{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:10px}
.cockpit-priority,.cockpit-relations{display:grid;grid-template-columns:minmax(0,1.8fr) minmax(0,1fr);gap:16px;align-items:stretch}
.cockpit-bottom{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(0,1.4fr);gap:16px}
@media(max-width:1650px){.metric-rail{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(max-width:1100px){.cockpit-priority,.cockpit-relations{grid-template-columns:1fr}.cockpit-bottom{grid-template-columns:repeat(2,minmax(0,1fr))}.cockpit-bottom>:last-child{grid-column:1/-1}}
@media(max-width:600px){.ops-cockpit{padding:16px 12px}.metric-rail{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.cockpit-bottom{grid-template-columns:1fr}.cockpit-bottom>:last-child{grid-column:auto}.degraded-banner{align-items:flex-start;flex-wrap:wrap}}
</style>
