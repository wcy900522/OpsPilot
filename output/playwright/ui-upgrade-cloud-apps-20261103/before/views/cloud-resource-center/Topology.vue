<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>资源关系拓扑</h2>
        <p>展示应用、环境和云资源之间的绑定关系。</p>
      </div>
      <el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button>
    </div>
    <section class="panel">
      <div class="toolbar">
        <el-input v-model="query.keyword" clearable placeholder="搜索节点" class="filter" @keyup.enter="loadData" />
      </div>
      <div ref="chartRef" class="chart"></div>
    </section>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import * as echarts from 'echarts'
import '@/utils/chart-policy'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'

const chartRef = ref(null)
const query = reactive({ keyword: '' })
let chart

function render(nodes, edges) {
  if (!chartRef.value) return
  chart = chart || echarts.init(chartRef.value, 'dark')
  const categories = [
    { name: 'application' },
    { name: 'environment' },
    { name: 'resource' },
  ]
  chart.setOption({
    backgroundColor: 'transparent',
    tooltip: {
      formatter: (params) => {
        if (params.dataType === 'node') return `${params.data.label}<br/>${params.data.type}`
        return `${params.data.type || 'edge'}`
      },
    },
    legend: [{ data: categories.map((item) => item.name), textStyle: { color: '#cbd5e1' } }],
    series: [{
      type: 'graph',
      layout: 'force',
      roam: true,
      draggable: true,
      force: { repulsion: 240, edgeLength: 120 },
      data: nodes.map((item) => ({
        id: item.id,
        name: item.id,
        label: item.label,
        type: item.group,
        category: ['application', 'environment', 'resource'].indexOf(item.group),
        symbolSize: item.group === 'resource' ? 36 : 48,
        itemStyle: {
          color: item.group === 'application' ? '#3b82f6' : item.group === 'environment' ? '#10b981' : '#f59e0b',
        },
      })),
      edges: edges.map((item) => ({
        source: item.source,
        target: item.target,
        type: item.type,
        lineStyle: { color: '#64748b', width: 1.2 },
      })),
      categories,
      label: { show: true, color: '#e2e8f0' },
      lineStyle: { curveness: 0.1 },
    }],
  })
}

async function loadData() {
  const data = await api.getTopology()
  await nextTick()
  const nodes = (data.nodes || []).filter((item) => {
    if (!query.keyword) return true
    const keyword = query.keyword.trim().toLowerCase()
    return [item.label, item.id, item.resource_type, item.cloud_type, item.region].some((value) => String(value || '').toLowerCase().includes(keyword))
  })
  const nodeIds = new Set(nodes.map((item) => item.id))
  const edges = (data.edges || []).filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target))
  render(nodes, edges)
}

function resizeChart() {
  chart?.resize()
}

onMounted(() => {
  loadData()
  window.addEventListener('resize', resizeChart)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
  chart?.dispose()
})
</script>

<style scoped>
.cloud-page { display: flex; flex-direction: column; gap: 16px; }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.page-head h2 { margin: 0 0 4px; color: var(--text-primary); font-size: 20px; }
.page-head p { margin: 0; color: var(--text-tertiary); }
.panel { border: 1px solid var(--border-color); border-radius: var(--radius-card); background: var(--bg-container); padding: 16px; }
.toolbar { display: flex; gap: 10px; margin-bottom: 14px; }
.filter { width: 220px; }
.chart { height: 760px; min-width: 0; }
</style>
