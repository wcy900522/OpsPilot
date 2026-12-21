<template>
  <BaseChart
    :option="option"
    :height="height"
    theme="opspilot"
    :loading="loading"
    :empty="nodes.length === 0"
    empty-text="暂无运营关系数据"
    aria-label="跨域运营关系拓扑"
    @chart-click="handleClick"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, token, tint } from '@/utils/chart-policy'
import type { DashboardTopologyEdge, DashboardTopologyNode } from '@/types/dashboard'

const props = withDefaults(defineProps<{
  nodes: DashboardTopologyNode[]
  edges: DashboardTopologyEdge[]
  height?: string
  loading?: boolean
}>(), { height: '410px', loading: false })

const emit = defineEmits<{ nodeClick: [node: DashboardTopologyNode] }>()

const statusColor = computed<Record<string, string>>(() => ({
  healthy: chartColor('green'), degraded: chartColor('amber'), unavailable: chartColor('rose'), unconfigured: token('--text-tertiary'), unknown: chartColor('violet'),
}))

const option = computed(() => ({
  animationDuration: 800,
  animationEasingUpdate: 'cubicOut',
  tooltip: {
    trigger: 'item',
    backgroundColor: token('--bg-overlay'),
    borderColor: 'rgba(202,216,236,.18)',
    textStyle: { color: token('--text-primary'), fontSize: 14 },
    formatter: (params: any) => {
      if (params.dataType === 'edge') return `${params.data.source} → ${params.data.target}`
      const data = params.data as DashboardTopologyNode
      const metric = data.metric_label ? `<br/>${data.metric_label}：${data.value ?? '—'}` : ''
      return `${data.label}<br/>状态：${data.status}${metric}`
    },
  },
  series: [{
    type: 'graph',
    layout: 'none',
    coordinateSystem: null,
    roam: false,
    symbol: 'circle',
    edgeSymbol: ['none', 'arrow'],
    edgeSymbolSize: [0, 6],
    label: {
      show: true,
      position: 'inside',
      color: token('--text-primary'),
      formatter: (params: any) => {
        const node = params.data as DashboardTopologyNode
        const value = node.value == null ? '—' : node.value
        return node.type === 'core'
          ? `{core|${node.label}}\n{coreMeta|${node.metric_label || '运营领域'} ${value}}`
          : `{name|${node.label}}\n{metric|${node.metric_label || '当前信号'} ${value}}`
      },
      rich: {
        core: { color: token('--text-primary'), fontSize: 16, fontWeight: 700, lineHeight: 24 },
        coreMeta: { color: token('--text-secondary'), fontSize: 12, lineHeight: 20 },
        name: { color: token('--text-primary'), fontSize: 13, fontWeight: 650, lineHeight: 20 },
        metric: { color: token('--text-secondary'), fontSize: 11, lineHeight: 18 },
      },
    },
    edgeLabel: { show: false },
    emphasis: { focus: 'adjacency', scale: 1.08, lineStyle: { width: 2.6, opacity: .95 } },
    data: props.nodes.map((node, index) => ({
      ...node,
      name: node.label,
      x: node.type === 'core' ? 50 : 50 + 40 * Math.cos((index - 1) * Math.PI * 2 / Math.max(props.nodes.length - 1, 1)),
      y: node.type === 'core' ? 50 : 50 + 36 * Math.sin((index - 1) * Math.PI * 2 / Math.max(props.nodes.length - 1, 1)),
      symbolSize: node.type === 'core' ? 112 : 76,
      draggable: false,
      itemStyle: {
        color: node.type === 'core' ? token('--bg-elevated') : token('--bg-container'),
        borderColor: statusColor.value[node.status] || statusColor.value.unknown,
        borderWidth: node.type === 'core' ? 2.4 : 1.6,
        shadowBlur: node.status === 'unavailable' ? 14 : node.type === 'core' ? 12 : 8,
        shadowColor: tint(statusColor.value[node.status] || statusColor.value.unknown, .25),
      },
    })),
    links: props.edges.map((edge) => ({
      ...edge,
      lineStyle: {
        color: statusColor.value[edge.status] || tint(chartColor('blue'), .28),
        width: edge.status === 'unavailable' ? 1.8 : 1.4,
        opacity: edge.status === 'healthy' ? .72 : .86,
        curveness: .07,
        type: edge.animated ? 'solid' : 'dashed',
      },
      effect: edge.animated ? { show: true, symbol: 'circle', symbolSize: 3, color: chartColor('blue'), trailLength: .28, period: 4 } : undefined,
    })),
    lineStyle: { color: tint(chartColor('blue'), .3), width: 1.2 },
  }],
}))

function handleClick(params: any) {
  if (params.dataType === 'node') emit('nodeClick', params.data as DashboardTopologyNode)
}
</script>
