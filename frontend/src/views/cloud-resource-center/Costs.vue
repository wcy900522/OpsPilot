<template>
  <div class="cloud-page">
    <div class="page-head">
      <div>
        <h2>成本分析</h2>
        <p>成本数据来自云厂商账单 API，同步失败会保留真实权限或接口错误。</p>
      </div>
      <div class="actions">
        <el-button :icon="Download" @click="sync">同步账单</el-button>
        <el-button type="primary" :icon="Refresh" @click="loadData">刷新</el-button>
      </div>
    </div>
    <el-row :gutter="16">
      <el-col :xs="24" :lg="8">
        <section class="metric-panel">
          <span>账期</span>
          <strong>{{ summary.billing_cycle || '-' }}</strong>
        </section>
      </el-col>
      <el-col :xs="24" :lg="8">
        <section class="metric-panel">
          <span>总成本</span>
          <strong>{{ Number(summary.total_amount || 0).toFixed(2) }}</strong>
        </section>
      </el-col>
      <el-col :xs="24" :lg="8">
        <section class="metric-panel">
          <span>币种</span>
          <strong>{{ summary.currency || 'CNY' }}</strong>
        </section>
      </el-col>
    </el-row>
    <el-row :gutter="16">
      <el-col :xs="24" :lg="12">
        <section class="panel">
          <div class="panel-title">云厂商成本</div>
          <div ref="cloudChartRef" class="chart"></div>
        </section>
      </el-col>
      <el-col :xs="24" :lg="12">
        <section class="panel">
          <div class="panel-title">产品成本 Top 20</div>
          <div ref="productChartRef" class="chart"></div>
        </section>
      </el-col>
    </el-row>
    <section class="panel">
      <div class="toolbar">
        <el-input v-model="query.billing_cycle" clearable placeholder="账期 YYYY-MM" class="filter" @keyup.enter="loadData" />
        <el-button :icon="Search" @click="loadData">查询</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" height="580" empty-text="暂无成本数据，请先同步账单或检查云账号财务权限">
        <el-table-column prop="billing_cycle" label="账期" width="120" />
        <el-table-column prop="cloud_type" label="云厂商" width="110" />
        <el-table-column prop="account_id" label="账号ID" width="100" />
        <el-table-column prop="product_name" label="产品" min-width="220" />
        <el-table-column prop="amount" label="金额" width="140">
          <template #default="{ row }">{{ Number(row.amount || 0).toFixed(2) }}</template>
        </el-table-column>
        <el-table-column prop="currency" label="币种" width="100" />
        <el-table-column prop="updated_at" label="更新时间" min-width="170" />
      </el-table>
      <div class="footer">
        <el-pagination v-model:current-page="query.page" v-model:page-size="query.page_size" background layout="total, sizes, prev, pager, next" :total="total" @current-change="loadData" @size-change="loadData" />
      </div>
    </section>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { Download, Refresh, Search } from '@element-plus/icons-vue'
import * as api from '@/api/cloudResourceCenter'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const summary = ref({})
const cloudChartRef = ref(null)
const productChartRef = ref(null)
let cloudChart
let productChart
const query = reactive({ page: 1, page_size: 20, billing_cycle: '' })

function drawPie(instance, el, data) {
  if (!el) return null
  const chart = instance || echarts.init(el, 'dark')
  chart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'item' },
    series: [{ type: 'pie', radius: ['42%', '68%'], data, label: { color: '#d7e3f4' } }],
  })
  return chart
}

function drawBar(instance, el, data) {
  if (!el) return null
  const chart = instance || echarts.init(el, 'dark')
  chart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    grid: { top: 24, left: 48, right: 24, bottom: 64 },
    xAxis: { type: 'category', data: data.map((i) => i.name), axisLabel: { interval: 0, rotate: 25 } },
    yAxis: { type: 'value' },
    series: [{ type: 'bar', data: data.map((i) => i.value), barWidth: 24, itemStyle: { color: '#22c55e' } }],
  })
  return chart
}

async function loadSummary() {
  summary.value = await api.getCostSummary({ billing_cycle: query.billing_cycle || undefined })
  await nextTick()
  cloudChart = drawPie(cloudChart, cloudChartRef.value, summary.value.by_cloud || [])
  productChart = drawBar(productChart, productChartRef.value, summary.value.by_product || [])
}

async function loadData() {
  loading.value = true
  try {
    const [page] = await Promise.all([
      api.listCosts({ ...query, billing_cycle: query.billing_cycle || undefined }),
      loadSummary(),
    ])
    rows.value = page?.items || []
    total.value = page?.total || 0
  } finally {
    loading.value = false
  }
}

async function sync() {
  const result = await api.syncCosts()
  ElMessage.success(`账期 ${result.billing_cycle} 同步完成`)
  loadData()
}

function resizeCharts() {
  cloudChart?.resize()
  productChart?.resize()
}

onMounted(() => {
  loadData()
  window.addEventListener('resize', resizeCharts)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeCharts)
  cloudChart?.dispose()
  productChart?.dispose()
})
</script>

<style scoped>
.cloud-page { display: flex; flex-direction: column; gap: 16px; }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.page-head h2 { margin: 0 0 6px; color: #f8fafc; font-size: 22px; }
.page-head p { margin: 0; color: #8ea4bf; }
.actions, .toolbar { display: flex; gap: 10px; flex-wrap: wrap; }
.panel { border: 1px solid rgba(148, 163, 184, .18); border-radius: 8px; background: #101827; padding: 16px; }
.metric-panel { min-height: 88px; border: 1px solid rgba(148, 163, 184, .18); border-radius: 8px; background: #101827; padding: 16px; display: flex; flex-direction: column; justify-content: space-between; margin-bottom: 16px; }
.metric-panel span { color: #91a4bd; font-size: 13px; }
.metric-panel strong { color: #f8fafc; font-size: 28px; }
.panel-title { color: #e2e8f0; font-weight: 600; margin-bottom: 12px; }
.chart { height: 300px; }
.toolbar { margin-bottom: 14px; }
.filter { width: 180px; }
.footer { display: flex; justify-content: flex-end; margin-top: 14px; }
</style>
