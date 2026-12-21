<template>
  <DashboardPanel class="risk-panel" title="风险信号强度" kicker="RISK SIGNAL" description="按真实事件数量分级，识别当前最需要处置的运营领域">
    <template #meta><b :class="riskTone">{{ riskLabel }}</b></template>
    <RadarChart :dimensions="dimensions" height="270px" />
    <div class="risk-dimensions" aria-label="各领域风险数量">
      <button v-for="item in dimensions" :key="item.key" type="button" @click="$emit('risk-click', item.key)">
        <span>{{ item.name }}</span><strong>{{ item.raw }}</strong>
      </button>
    </div>
    <p>按真实事件数量分级：0 / 1 / 2–3 / 4–9 / 10+，用于处置排序，不作为系统健康评分。</p>
  </DashboardPanel>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import RadarChart from '@/components/charts/RadarChart.vue'
import DashboardPanel from '@/components/dashboard/DashboardPanel.vue'

const props = defineProps<{
  alerts: number
  executions: number
  sync: number
  kubernetes: number
  cost: number | null
}>()

defineEmits<{ 'risk-click': [key: string] }>()

function strength(value: number) {
  if (value <= 0) return 0
  if (value === 1) return 35
  if (value <= 3) return 60
  if (value <= 9) return 80
  return 100
}

const dimensions = computed(() => [
  { key: 'alerts', name: '告警', raw: props.alerts, value: strength(props.alerts) },
  { key: 'executions', name: '执行', raw: props.executions, value: strength(props.executions) },
  { key: 'sync', name: '同步', raw: props.sync, value: strength(props.sync) },
  { key: 'kubernetes', name: '容器', raw: props.kubernetes, value: strength(props.kubernetes) },
  ...(props.cost == null ? [] : [{ key: 'cost', name: '成本', raw: props.cost, value: strength(props.cost) }]),
])
const maxStrength = computed(() => Math.max(...dimensions.value.map((item) => item.value), 0))
const riskLabel = computed(() => maxStrength.value >= 80 ? '高风险' : maxStrength.value >= 35 ? '需关注' : '态势稳定')
const riskTone = computed(() => maxStrength.value >= 80 ? 'danger' : maxStrength.value >= 35 ? 'warning' : 'success')
</script>

<style scoped>
.risk-panel :deep(.dashboard-panel__meta b){padding:5px 9px;border:1px solid currentColor;font-size:var(--font-size-caption);font-weight:650;background:rgba(255,255,255,.018)}
.risk-panel :deep(.dashboard-panel__meta b.danger){color:var(--color-danger);box-shadow:0 0 14px rgba(255,102,122,.08)}
.risk-panel :deep(.dashboard-panel__meta b.warning){color:var(--color-warning);box-shadow:0 0 14px rgba(240,180,90,.08)}
.risk-panel :deep(.dashboard-panel__meta b.success){color:var(--color-success);box-shadow:0 0 14px rgba(57,201,145,.08)}
.risk-dimensions{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:1px;margin:0 14px 14px;background:var(--divider)}
.risk-dimensions button{display:grid;justify-items:center;gap:5px;min-width:0;padding:10px 5px;border:0;background:linear-gradient(160deg,rgba(255,255,255,.018),transparent),var(--bg-container);color:var(--text-secondary);cursor:pointer;transition:background var(--motion-fast),color var(--motion-fast)}
.risk-dimensions button:hover{background:var(--bg-container-strong);color:var(--text-primary)}
.risk-dimensions button:focus-visible{position:relative;z-index:1;outline:2px solid var(--color-primary);outline-offset:-2px}
.risk-dimensions span{overflow:hidden;max-width:100%;font-size:var(--font-size-caption);text-overflow:ellipsis;white-space:nowrap}
.risk-dimensions strong{color:var(--text-primary);font:680 20px var(--font-mono);font-variant-numeric:tabular-nums}
.risk-panel p{margin:0;padding:11px 15px 13px;border-top:1px solid var(--divider);color:var(--text-tertiary);font-size:var(--font-size-caption);line-height:var(--line-height-body)}
@media(max-width:1180px){.risk-dimensions{grid-template-columns:repeat(3,1fr)}}
</style>
