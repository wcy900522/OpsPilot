<template>
  <div class="cloud-page ui-workbench">
    <PageHeader :title="&quot;资源关系拓扑&quot;" :description="&quot;展示应用、环境和云资源之间的绑定关系。&quot;" icon="Document" accent="var(--color-primary)"><template #actions><el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <section class="panel">
      <div class="toolbar">
        <el-input v-model="query.keyword" clearable placeholder="搜索节点" class="filter" @keyup.enter="loadData" />
      </div>
      <BaseChart :option="graphOption" :height="graphData.nodes.length ? 'clamp(360px, 65vh, 820px)' : '180px'" :loading="pageQueryState.loading" :empty="!!pageQueryState.error || !graphData.nodes.length" :empty-text="pageQueryState.error ? '资源拓扑读取失败' : '暂无资源关系'" aria-label="应用环境与云资源绑定关系" />
    </section>
  </div>
</template>

<script setup>
import BaseChart from '@/components/BaseChart.vue'
import { chartColor, token } from '@/utils/chart-policy'

import { computed, onMounted, reactive, ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()

const query = reactive({ keyword: '' })

const graphData=ref({nodes:[],edges:[]})
const graphOption = computed(() => {
  const { nodes, edges } = graphData.value
  const categories = [
    { name: '应用', symbol: 'roundRect', itemStyle: { color: chartColor('blue') } },
    { name: '环境', symbol: 'diamond', itemStyle: { color: chartColor('green') } },
    { name: '资源', symbol: 'circle', itemStyle: { color: chartColor('amber') } },
  ]
  return ({
    backgroundColor: 'transparent',
    tooltip: {
      formatter: (params) => {
        if (params.dataType === 'node') return `${params.data.displayName}<br/>${params.data.type}`
        return `${params.data.type || 'edge'}`
      },
    },
    legend: [{ data: categories.map(({name, symbol}) => ({ name, icon: symbol })) }],
    series: [{
      type: 'graph',
      layout: 'force',
      roam: true,
      draggable: true,
      force: { repulsion: 240, edgeLength: 120 },
      data: nodes.map((item) => ({
        id: item.id,
        name: item.id,
        displayName: item.label || item.id,
        type: item.group,
        category: ['application', 'environment', 'resource'].indexOf(item.group),
        symbolSize: item.group === 'resource' ? 36 : 48,
      })),
      edges: edges.map((item) => ({
        source: item.source,
        target: item.target,
        type: item.type,
      })),
      categories,
      label: { show: true, position: 'bottom', formatter: p => p.data.displayName, color: token('--text-primary'), backgroundColor: token('--bg-container'), padding: 2 },
      labelLayout: { hideOverlap: true },
      lineStyle: { color: token('--border-control'), width: 1.2, opacity: 1, curveness: 0.1 },
    }],
  })})

async function loadData() {
  return pageQueryState.run('loadData', async isCurrent => {
    graphData.value = { nodes: [], edges: [] }
    const keyword = query.keyword.trim().toLowerCase()
    const data = await api.getTopology()
    if (!isCurrent()) return
    const nodes = (data.nodes || []).filter(item => !keyword ||
      [item.label, item.id, item.resource_type, item.cloud_type, item.region]
        .some(value => String(value || '').toLowerCase().includes(keyword)))
    const nodeIds = new Set(nodes.map(item => item.id))
    const edges = (data.edges || []).filter(edge => nodeIds.has(edge.source) && nodeIds.has(edge.target))
    graphData.value = { nodes, edges }
  })
}

onMounted(() => {
  loadData()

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
