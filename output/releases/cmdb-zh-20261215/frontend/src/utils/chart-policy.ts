import * as echarts from 'echarts'
import { watch } from 'vue'
import { useUiPreferences } from '@/composables/useUiPreferences'

// Loaded with chart routes, so ECharts stays out of the login bundle.
const { motionEnabled, mode } = useUiPreferences()
const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()
const each = (value: any, update: (item: any) => void) => {
  if (value) (Array.isArray(value) ? value : [value]).forEach(update)
}

echarts.registerPreprocessor((option: any) => {
  option.animation = motionEnabled.value && option.animation !== false
  option.animationDuration = mode.value === 'demo' ? 600 : 240
  option.animationDurationUpdate = motionEnabled.value ? 260 : 0
  option.backgroundColor = 'transparent'
  option.textStyle = { ...option.textStyle, color: token('--text-secondary') }
  option.aria = { enabled: true, ...option.aria }
  each(option.tooltip, tooltip => {
    tooltip.backgroundColor = token('--bg-overlay')
    tooltip.borderColor = token('--border-light')
    tooltip.textStyle = { ...tooltip.textStyle, color: token('--text-primary') }
  })
  each(option.legend, legend => { legend.textStyle = { ...legend.textStyle, color: token('--text-secondary') } })
  for (const name of ['xAxis', 'yAxis']) each(option[name], axis => {
    axis.axisLabel = { ...axis.axisLabel, color: token('--text-secondary') }
    axis.axisLine = { ...axis.axisLine, lineStyle: { ...axis.axisLine?.lineStyle, color: token('--border-color') } }
    axis.splitLine = { ...axis.splitLine, lineStyle: { ...axis.splitLine?.lineStyle, color: token('--border-color') } }
  })
  each(option.series, series => {
    series.animation = motionEnabled.value && series.animation !== false
    series.animationDuration = option.animationDuration
    series.animationDurationUpdate = option.animationDurationUpdate
  })
})

watch([motionEnabled, mode], () => {
  // Legacy views own their chart lifecycle. Update live instances without
  // recreating them or clearing zoom, legend selection, or data.
  document.querySelectorAll<HTMLElement>('[_echarts_instance_]').forEach(element => {
    if (element.classList.contains('base-chart')) return
    const chart = echarts.getInstanceByDom(element)
    const current = chart?.getOption()
    if (!chart || !current) return
    chart.setOption({ animation: motionEnabled.value,
      series: (current.series as any[] || []).map(series => ({ id: series.id, type: series.type, animation: motionEnabled.value })),
    })
  })
})
