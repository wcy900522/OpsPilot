<template>
  <DashboardPanel class="trend-panel" title="运行信号趋势" description="任务按结束时间统计；异常保留原事件时间口径">
    <div class="trend-tabs" role="group" aria-label="趋势视图">
      <button type="button" :aria-pressed="view === 'activity'" @click="view = 'activity'">运行活动</button>
      <button type="button" :aria-pressed="view === 'signals'" @click="view = 'signals'">异常信号</button>
      <span :class="stateTone" role="status">{{ stateLabel }}</span>
    </div>
    <div v-if="view === 'activity'" class="activity-summary">
      <div><span>成功任务</span><strong>{{ valid ? activity.success : '—' }}</strong></div>
      <div><span>失败任务</span><strong :class="{danger:valid && activity.failed > 0}">{{ valid ? activity.failed : '—' }}</strong></div>
      <div><span>部分完成</span><strong>{{ valid ? activity.partial || 0 : '—' }}</strong></div>
      <div><span>任务成功率</span><strong>{{ complete && activity.success + activity.failed + (activity.partial || 0) > 0 && activity.success_rate != null ? `${activity.success_rate}%` : '—' }}</strong></div>
    </div>
    <div v-if="unavailable" class="trend-unavailable" role="status"><strong>{{ loading ? '正在读取运行数据' : '数据暂不可用' }}</strong><p>{{ unavailableNote }}</p></div>
    <template v-else>
      <TrendChart :series="visibleSeries" :samples="samples" :loading="loading" height="226px" />
      <p v-if="view === 'activity' && activity" class="trend-note">{{ formatTime(activity.window_start) }} — {{ formatTime(activity.window_end) }} · 每小时，当前小时未结束。{{ activityNote }}</p>
      <p v-else class="trend-note">最近 24 小时事件数量；严重告警按发生时间统计，区别于活动告警库存。</p>
      <details class="trend-data"><summary>查看采样数据与口径</summary>
        <p v-if="view === 'activity'">成功执行包含云资源任务、自动化和发布；同步单独统计。取消及执行中的任务不计入；部分完成单独统计。</p>
        <div class="data-scroll" tabindex="0" role="region" aria-label="趋势采样数值"><table>
          <caption>本地时间 · 数量（项） · — 表示无有效采样</caption>
          <thead><tr><th scope="col">时间桶起点</th><th v-for="item in visibleSeries" :key="item.key" scope="col">{{ item.label }}</th></tr></thead>
          <tbody><tr v-for="row in samples" :key="row.bucket"><th scope="row">{{ formatTime(row.bucket) }}</th><td v-for="(value,i) in row.values" :key="visibleSeries[i].key">{{ value ?? '—' }}</td></tr></tbody>
        </table></div>
      </details>
    </template>
  </DashboardPanel>
</template>
<script setup lang="ts">
import { computed,ref } from 'vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
const {now} = useUiPreferences()
import TrendChart from '@/components/charts/TrendChart.vue'
import { alignSamples } from '@/utils/trend-samples'
import DashboardPanel from './DashboardPanel.vue'
import { formatTime } from '@/utils/format'
import type { DashboardTaskActivity,DashboardTrendSeries } from '@/types/dashboard'
const props = defineProps<{series:DashboardTrendSeries[];activity:DashboardTaskActivity|null;activityError?:boolean;signalError?:boolean;signalStale?:boolean;signalLoading?:boolean;activityLoading?:boolean}>()
const view = ref('activity')
const loading = computed(() => view.value === 'activity' ? props.activityLoading : props.signalLoading)
const valid = computed(() => !!props.activity && !props.activityError && Date.parse(props.activity.expires_at) > now.value)
const complete = computed(() => valid.value && props.activity.completeness === 'complete')
const unavailable = computed(() => view.value === 'activity' ? !valid.value : props.signalError || props.signalStale || !props.series.length)
const visibleSeries = computed(() => view.value === 'activity' ? valid.value ? props.activity.series : [] : props.series)
const samples = computed(() => alignSamples(visibleSeries.value))
const stateLabel = computed(() => unavailable.value ? loading.value ? '正在读取' : '状态未知' : view.value === 'signals' ? '异常事件口径' : !complete.value ? '存在结束时间待补录任务' : props.activity.failed ? '存在失败任务' : props.activity.partial ? '存在部分完成任务' : props.activity.success ? '当前窗口无失败任务' : '当前窗口暂无任务')
const stateTone = computed(() => unavailable.value ? 'neutral' : view.value === 'signals' ? 'neutral' : !complete.value ? 'warning' : props.activity.failed ? 'danger' : props.activity.partial ? 'warning' : props.activity.success ? 'success' : 'neutral')
const unavailableNote = computed(() => {
  if (loading.value) return '正在获取当前窗口的采样结果。'
  if (view.value === 'signals') {
    if (props.signalError) return '异常信号读取失败，请刷新重试。当前状态未知。'
    return props.signalStale ? '异常信号已过期，请刷新后再判断运行状态。' : '等待异常信号采集结果。当前状态未知。'
  }
  if (props.activityError) return '任务活动读取失败，请刷新重试。当前状态未知。'
  if (props.activity && Date.parse(props.activity.expires_at) <= now.value) return '任务活动已过期，请刷新后再判断运行状态。'
  return '等待有效采集结果。当前状态未知。'
})
const activityNote = computed(() => {
  if (!complete.value) return `${props.activity?.unclassified || 0} 项未记录结束时间，单独计数，未归入小时趋势。`
  return props.activity.success + props.activity.failed + (props.activity.partial || 0) === 0 ? '当前窗口暂无已完成任务，保留真实零线，成功率不适用。' : '成功、失败与部分完成均已纳入统计。'
})
</script>
<style scoped>
.trend-tabs{display:flex;align-items:center;gap:8px;padding:12px 18px 0;flex-wrap:wrap}.trend-tabs button{padding:7px 12px;border:1px solid var(--border-color);border-radius:4px;background:transparent;color:var(--text-secondary);cursor:pointer;font:500 13px var(--font-sans)}.trend-tabs button[aria-pressed=true]{background:var(--bg-elevated);color:var(--color-primary-light);border-color:var(--color-primary)}.trend-tabs>span{margin-left:auto;color:var(--color-success);font-size:12px}.trend-tabs>span.warning{color:var(--color-warning)}.activity-summary{display:grid;grid-template-columns:repeat(4,1fr);padding:16px 20px 0;gap:16px}.activity-summary>div{display:grid;gap:6px}.activity-summary span{color:var(--text-secondary);font-size:12px}.activity-summary strong{font:600 24px var(--font-mono);color:var(--text-primary)}.activity-summary .danger{color:var(--color-danger)}.trend-note{padding:0 20px 12px;font-size:12px;color:var(--text-secondary);line-height:1.6}.trend-unavailable{display:grid;place-content:center;min-height:240px;text-align:center;gap:10px;color:var(--text-secondary);font-size:14px}.trend-data{padding:12px 20px;border-top:1px solid var(--divider);font-size:12px;color:var(--text-secondary)}summary{cursor:pointer;color:var(--color-primary-light)}.trend-data p{margin:12px 0;line-height:1.7}.data-scroll{max-height:240px;overflow:auto}table{border-collapse:collapse;min-width:100%;font-variant-numeric:tabular-nums}th,td{padding:8px;text-align:left;border-bottom:1px solid var(--border-color);white-space:nowrap}caption{text-align:left;padding:8px}
.trend-tabs>span.neutral{color:var(--text-secondary)}
.trend-tabs>span.danger{color:var(--color-danger)}
.trend-tabs>span.success{color:var(--color-success)}
@media(max-width:640px){.activity-summary{grid-template-columns:repeat(2,1fr)}}
</style>
