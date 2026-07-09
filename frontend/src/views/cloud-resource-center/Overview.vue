<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>云资源概览</h2>
        <p>基于 CMDB 同步资源、云账号和云厂商账单接口汇总，不维护重复资源。</p>
      </div>
      <el-button type="primary" :icon="Refresh" @click="loadAll">刷新</el-button>
    </div>

    <el-row :gutter="16" class="metric-grid">
      <el-col v-for="item in metrics" :key="item.key" :xs="12" :sm="8" :lg="6">
        <div class="metric-tile">
          <span>{{ item.label }}</span>
          <strong>{{ item.value }}</strong>
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="16">
      <el-col :xs="24" :lg="14">
        <section class="panel">
          <div class="panel-title">资源类型分布</div>
          <div ref="typeChartRef" class="chart"></div>
        </section>
      </el-col>
      <el-col :xs="24" :lg="10">
        <section class="panel">
          <div class="panel-title">云厂商分布</div>
          <div ref="cloudChartRef" class="chart"></div>
        </section>
      </el-col>
    </el-row>

    <section class="panel">
      <div class="panel-title">异常与状态分布</div>
      <el-table v-loading="loading" :data="overview.by_status || []" height="280" empty-text="暂无状态数据">
        <el-table-column prop="name" label="状态" min-width="180" />
        <el-table-column prop="value" label="数量" width="140" />
      </el-table>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { Refresh } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'

const loading = ref(false)
const overview = ref({})
const typeChartRef = ref(null)
const cloudChartRef = ref(null)
let typeChart
let cloudChart

const metrics = computed(() => [
  { key: 'total', label: '云资源总数', value: overview.value.total_resources ?? 0 },
  { key: 'accounts', label: '活跃云账号', value: overview.value.active_accounts ?? 0 },
  { key: 'running', label: '运行中资源', value: overview.value.running_resources ?? 0 },
  { key: 'stopped', label: '停机资源', value: overview.value.stopped_resources ?? 0 },
  { key: 'abnormal', label: '异常资源', value: overview.value.abnormal_resources ?? 0 },
  { key: 'untagged', label: '未绑定标签', value: overview.value.untagged_resources ?? 0 },
  { key: 'snapshots', label: '快照数量', value: overview.value.snapshots ?? 0 },
  { key: 'cost', label: '本月成本', value: Number(overview.value.monthly_cost || 0).toFixed(2) },
])

function drawChart(instance, el, data, type = 'bar') {
  if (!el) return null
  const chart = instance || echarts.init(el, 'dark')
  chart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'item' },
    grid: type === 'bar' ? { top: 28, left: 44, right: 24, bottom: 48 } : undefined,
    xAxis: type === 'bar' ? { type: 'category', data: data.map((i) => i.name), axisLabel: { interval: 0, rotate: 20 } } : undefined,
    yAxis: type === 'bar' ? { type: 'value' } : undefined,
    series: type === 'bar'
      ? [{ type: 'bar', data: data.map((i) => i.value), barWidth: 28, itemStyle: { color: '#38bdf8' } }]
      : [{ type: 'pie', radius: ['42%', '68%'], data, label: { color: '#d7e3f4' } }],
  })
  return chart
}

async function loadAll() {
  loading.value = true
  try {
    overview.value = await api.getOverview()
    await nextTick()
    typeChart = drawChart(typeChart, typeChartRef.value, overview.value.by_type || [], 'bar')
    cloudChart = drawChart(cloudChart, cloudChartRef.value, overview.value.by_cloud || [], 'pie')
  } finally {
    loading.value = false
  }
}

function resizeCharts() {
  typeChart?.resize()
  cloudChart?.resize()
}

onMounted(() => {
  loadAll()
  window.addEventListener('resize', resizeCharts)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeCharts)
  typeChart?.dispose()
  cloudChart?.dispose()
})
</script>

<style scoped>
.cloud-page { display: flex; flex-direction: column; gap: 16px; }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.page-head h2 { margin: 0 0 6px; color: #f8fafc; font-size: 22px; }
.page-head p { margin: 0; color: #8ea4bf; }
.metric-grid { row-gap: 16px; }
.metric-tile { min-height: 92px; padding: 16px; border: 1px solid rgba(148, 163, 184, .18); border-radius: 8px; background: #101827; display: flex; flex-direction: column; justify-content: space-between; }
.metric-tile span { color: #91a4bd; font-size: 13px; }
.metric-tile strong { color: #f8fafc; font-size: 28px; font-weight: 700; }
.panel { border: 1px solid rgba(148, 163, 184, .18); border-radius: 8px; background: #101827; padding: 16px; }
.panel-title { color: #e2e8f0; font-weight: 600; margin-bottom: 12px; }
.chart { height: 320px; min-width: 0; }
</style>
