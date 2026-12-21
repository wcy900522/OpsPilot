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
import type { DashboardTopologyEdge, DashboardTopologyNode } from '@/types/dashboard'

const props = withDefaults(defineProps<{
  nodes: DashboardTopologyNode[]
  edges: DashboardTopologyEdge[]
  height?: string
  loading?: boolean
}>(), { height: '410px', loading: false })

const emit = defineEmits<{ nodeClick: [node: DashboardTopologyNode] }>()

const statusColor: Record<string, string> = {
  healthy: '#39c991', degraded: '#f0b45a', unavailable: '#ff667a', unconfigured: '#707b8c', unknown: '#9b8afb',
}

const option = computed(() => ({
  animationDuration: 800,
  animationEasingUpdate: 'cubicOut',
  tooltip: {
    trigger: 'item',
    backgroundColor: '#101620',
    borderColor: 'rgba(202,216,236,.18)',
    textStyle: { color: '#f3f6fa', fontSize: 14 },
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
      color: '#f3f6fa',
      formatter: (params: any) => {
        const node = params.data as DashboardTopologyNode
        const value = node.value == null ? '—' : node.value
        return node.type === 'core'
          ? `{core|${node.label}}\n{coreMeta|${node.metric_label || '运营领域'} ${value}}`
          : `{name|${node.label}}\n{metric|${node.metric_label || '当前信号'} ${value}}`
      },
      rich: {
        core: { color: '#f3f6fa', fontSize: 16, fontWeight: 700, lineHeight: 24 },
        coreMeta: { color: '#9fabb9', fontSize: 12, lineHeight: 20 },
        name: { color: '#f3f6fa', fontSize: 13, fontWeight: 650, lineHeight: 20 },
        metric: { color: '#8f9baa', fontSize: 11, lineHeight: 18 },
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
        color: node.type === 'core' ? '#101e2a' : 'rgba(13,24,34,.96)',
        borderColor: statusColor[node.status] || statusColor.unknown,
        borderWidth: node.type === 'core' ? 2.4 : 1.6,
        shadowBlur: node.status === 'unavailable' ? 26 : node.type === 'core' ? 22 : 16,
        shadowColor: `${statusColor[node.status] || statusColor.unknown}66`,
      },
    })),
    links: props.edges.map((edge) => ({
      ...edge,
      lineStyle: {
        color: statusColor[edge.status] || 'rgba(77,203,255,.28)',
        width: edge.status === 'unavailable' ? 1.8 : 1.4,
        opacity: edge.status === 'healthy' ? .72 : .86,
        curveness: .07,
        type: edge.animated ? 'solid' : 'dashed',
      },
      effect: edge.animated ? { show: true, symbol: 'circle', symbolSize: 3, color: '#4dcbff', trailLength: .28, period: 4 } : undefined,
    })),
    lineStyle: { color: 'rgba(77,203,255,.3)', width: 1.2 },
  }],
}))

function handleClick(params: any) {
  if (params.dataType === 'node') emit('nodeClick', params.data as DashboardTopologyNode)
}
</script>
