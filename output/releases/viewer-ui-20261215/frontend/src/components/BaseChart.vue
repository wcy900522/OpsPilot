<!--
  Thin ECharts wrapper: mounts a chart from a reactive `option`, auto-resizes
  with a ResizeObserver, and disposes on unmount. Keeps view files free of
  imperative echarts lifecycle code.
-->
<template>
  <div
    ref="shell"
    class="base-chart-shell"
    :class="{ 'is-loading': loading }"
    :style="{ height }"
    role="img"
    :aria-busy="loading"
    :aria-label="empty && !loading ? `${ariaLabel}，${emptyText}` : ariaLabel"
  >
    <span v-if="summary" class="chart-summary">{{ summary }}</span>
    <div v-show="!empty" ref="el" class="base-chart"></div>
    <div v-if="empty && !loading" class="base-chart-empty">
      <el-icon aria-hidden="true"><TrendCharts /></el-icon>{{ emptyText }}
    </div>
    <div v-if="loading" class="base-chart-loading" aria-live="polite">
      <span />正在更新图表
    </div>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { TrendCharts } from '@element-plus/icons-vue'
import { chartPalette, token } from '@/utils/chart-policy'
import { useUiPreferences } from '@/composables/useUiPreferences'

const props = defineProps({
  option: { type:Object, required:true }, height: { type:String, default:'320px' },
  theme: { type:String, default:'opspilot' }, renderer: { type:String, default:'canvas' },
  loading: { type:Boolean, default:false }, empty: { type:Boolean, default:false },
  emptyText: { type:String, default:'暂无可用数据' }, ariaLabel: { type:String, default:'数据图表' },
  summary: { type:String, default:'' },
})
const emit = defineEmits(['chart-click'])
const { motionEnabled, mode, theme } = useUiPreferences()
const el = ref(null)
const shell = ref(null)
let chart, observer, resizeFrame = 0, disposed = false
let interaction = {}
function themeTokens() {
  const text = token('--text-secondary'), line = token('--border-color')
  const axis = { axisLine:{lineStyle:{color:line}}, axisLabel:{color:text}, splitLine:{lineStyle:{color:line}} }
  return {
    color:chartPalette(),
    backgroundColor:'transparent', textStyle:{color:text,fontFamily:'Inter, Microsoft YaHei, sans-serif'},
    title:{textStyle:{color:token('--text-primary')}}, legend:{textStyle:{color:text}},
    categoryAxis:axis, valueAxis:axis,
  }
}
function remember() {
  if (!chart) return
  const current = chart.getOption()
  if (!current) return
  interaction = {
    legend:current.legend?.map(item => ({selected:item.selected})),
    dataZoom:current.dataZoom?.map(item => ({start:item.start,end:item.end})),
    graph:current.series?.map(item => item.type === 'graph' ? {center:item.center,zoom:item.zoom} : null),
  }
}
function render() {
  if (!chart || props.empty) return
  remember()
  const original = props.option
  const tooltip = original.tooltip ?? {}
  // A single motion policy wins over local chart animation declarations.
  const option = {...original, tooltip, aria:{enabled:true,label:{description:props.summary || props.ariaLabel},...original.aria},
    animation:motionEnabled.value && original.animation !== false,
    animationDuration:mode.value === 'demo' ? 600 : 240,animationDurationUpdate:motionEnabled.value ? 260 : 0,
    series:original.series?.map((item,index) => ({...item,...(item.type === 'graph' && interaction.graph?.[index]),animation:motionEnabled.value && item.animation !== false,
      animationDuration:mode.value === 'demo' ? 600 : 240,animationDurationUpdate:motionEnabled.value ? 260 : 0})),
  }
  if (interaction.legend && original.legend) {
    option.legend = (Array.isArray(original.legend) ? original.legend : [original.legend]).map((item,index) => ({...item,selected:interaction.legend[index]?.selected || item.selected}))
  }
  if (interaction.dataZoom && original.dataZoom) {
    option.dataZoom = (Array.isArray(original.dataZoom) ? original.dataZoom : [original.dataZoom]).map((item,index) => ({...item,...interaction.dataZoom[index]}))
  }
  chart.setOption(option,{notMerge:true,lazyUpdate:false})
}
async function createChart() {
  await nextTick()
  if (disposed || props.empty || !el.value || chart) return
  chart = echarts.init(el.value,props.theme && props.theme !== 'opspilot' ? props.theme : themeTokens(),{renderer:props.renderer})
  chart.on('click', params => emit('chart-click', params))
  render()
}
function disposeChart() { remember();chart?.dispose();chart = null }
onMounted(() => {
  void createChart()
  observer = new ResizeObserver(() => {
    cancelAnimationFrame(resizeFrame)
    resizeFrame = requestAnimationFrame(() => chart?.resize())
  })
  // Observe the shell even when the first response is empty.
  if (shell.value) observer.observe(shell.value)
})
watch(() => props.option,render)
watch([motionEnabled,mode],render)
watch(() => props.empty,empty => { if(empty) disposeChart();else void createChart() })
watch([theme, () => props.theme, () => props.renderer],() => {disposeChart();void createChart()})
onBeforeUnmount(() => {disposed = true;observer?.disconnect();cancelAnimationFrame(resizeFrame);disposeChart()})
</script>

<style scoped>
.chart-summary { position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%); }
.base-chart-shell {
  position: relative;
  width: 100%;
  min-height: 120px;
}
.base-chart {
  width: 100%;
  height: 100%;
}
.base-chart-empty,
.base-chart-loading {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  align-content: center;
  gap: 6px;
  padding-inline: 12px;
  text-align: center;
  color: var(--text-tertiary);
  font-size: var(--font-size-body, 14px);
}
.base-chart-loading {
  align-content: center;
  gap: 9px;
  background: color-mix(in srgb, var(--bg-container) 78%, transparent);
  backdrop-filter: blur(2px);
}
.base-chart-loading span {
  width: 18px;
  height: 18px;
  border: 2px solid var(--divider);
  border-top-color: var(--color-primary);
  border-radius: 50%;
  animation: chart-spin .8s linear infinite;
}
@keyframes chart-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
  .base-chart-loading span { animation: none; }
}
</style>
