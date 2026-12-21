import * as echarts from 'echarts'
import { watch } from 'vue'
import { useUiPreferences } from '@/composables/useUiPreferences'

// Loaded with chart routes, so ECharts stays out of the login bundle.
const { motionEnabled, mode, theme } = useUiPreferences()
export const token = (name: string) => {
  // Track the theme in computed option factories. CSS itself is not reactive.
  void theme.value
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
export const chartColor = (name: string) => token(`--chart-${name}`)
export const chartPalette = () => ['blue','violet','green','amber','rose','cyan','pink'].map(chartColor)
export const tint = (color: string, opacity: number) => echarts.color.modifyAlpha(color, opacity)
export function chartGradient(color: string, from = 1, to = .38, horizontal = false) {
  return new echarts.graphic.LinearGradient(0, 0, horizontal ? 1 : 0, horizontal ? 0 : 1, [
    { offset: 0, color: tint(color, from) }, { offset: 1, color: tint(color, to) },
  ])
}
const each = (value: any, update: (item: any) => void) => {
  if (value) (Array.isArray(value) ? value : [value]).forEach(update)
}

echarts.registerPreprocessor((option: any) => {
  option.animation = motionEnabled.value && option.animation !== false
  option.animationDuration = mode.value === 'demo' ? 680 : 410
  option.animationEasing ??= 'cubicOut'
  option.animationDurationUpdate = motionEnabled.value ? 260 : 0
  option.backgroundColor = 'transparent'
  option.textStyle = { ...option.textStyle, color: token('--text-secondary') }
  option.aria = { enabled: true, ...option.aria }
  each(option.tooltip, tooltip => {
    tooltip.backgroundColor = token('--bg-overlay')
    tooltip.borderColor = token('--border-light')
    tooltip.confine ??= true
    tooltip.borderRadius ??= 6
    tooltip.padding ??= [9, 12]
    tooltip.transitionDuration = motionEnabled.value ? .12 : 0
    tooltip.textStyle = { fontSize: 13, ...tooltip.textStyle, color: token('--text-primary') }
    const pointer = tooltip.axisPointer ??= {}
    pointer.lineStyle = { type: 'dashed', color: tint(chartColor('blue'), .7), ...pointer.lineStyle }
    pointer.shadowStyle = { color: tint(chartColor('blue'), .07), ...pointer.shadowStyle }
  })
  each(option.legend, legend => {
    legend.inactiveColor ??= token('--text-disabled')
    legend.textStyle = { fontSize: 13, color: token('--text-secondary'), ...legend.textStyle }
  })
  for (const name of ['xAxis', 'yAxis']) each(option[name], axis => {
    axis.axisLabel = { color: token('--text-secondary'), hideOverlap: true, ...axis.axisLabel }
    axis.axisLine = { ...axis.axisLine, lineStyle: { ...axis.axisLine?.lineStyle, color: token('--border-color') } }
    axis.splitLine = { ...axis.splitLine, lineStyle: { type: 'dashed', color: token('--border-color'), ...axis.splitLine?.lineStyle } }
  })
  each(option.series, series => {
    series.animation = motionEnabled.value && series.animation !== false
    series.animationDuration = option.animationDuration
    series.animationDurationUpdate = option.animationDurationUpdate
    if (series.type === 'bar' && !series.stack && !series.large) {
      series.animationDelay ??= (index: number) => Math.min(index, 8) * 16
    }
    if (series.type === 'pie') {
      series.itemStyle = { borderRadius: 4, borderWidth: 2, borderColor: token('--bg-container'), ...series.itemStyle }
    }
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
