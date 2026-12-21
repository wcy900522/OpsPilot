<!--
  ChinaMap — 资源地理分布地图。
  Registers the OFFLINE China GeoJSON (src/assets/china.json, no CDN), then
  renders a dark tech map: provinces tinted by aggregated resource count
  (visualMap heat) plus glowing effectScatter markers on regions that hold
  resources. Overseas regions (no province) are surfaced via the parent.

  Prop `regions`: [{ name: <raw region code>, value: <count> }]  (dashboard
  /dashboard/regions shape). Aggregation to provinces happens here.
-->
<template>
  <div class="china-map-wrap">
    <div ref="el" class="china-map"></div>
    <div v-if="overseas.length" class="overseas">
      <span class="overseas-title">海外 / 其他</span>
      <el-tag
        v-for="o in overseas"
        :key="o.name"
        size="small"
        effect="dark"
        type="info"
      >
        {{ o.label }} · {{ o.value }}
      </el-tag>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import '@/utils/chart-policy'
import chinaJson from '@/assets/china.json'
import { resolveRegion } from '@/utils/regionGeo'

const props = defineProps({
  regions: { type: Array, default: () => [] },
  height: { type: String, default: '440px' },
})

const el = ref(null)
let chart = null
let observer = null
let registered = false
const overseas = ref([])

function ensureMap() {
  if (!registered) {
    echarts.registerMap('china', chinaJson)
    registered = true
  }
}

/** Build province heat data + scatter markers + overseas list from props. */
function build() {
  const provinceTotals = {} // province name -> count
  const scatter = [] // { name, value: [lng, lat, count] }
  const overseasList = []

  for (const r of props.regions) {
    // Prefer a raw provider code (most precise); fall back to the friendly
    // label. The dashboard merges codes under a Chinese label and exposes the
    // originals via `codes`.
    const key = (r.codes && r.codes[0]) || r.name
    const geo = resolveRegion(key)
    const count = Number(r.value) || 0
    if (geo.province) {
      provinceTotals[geo.province] = (provinceTotals[geo.province] || 0) + count
      if (geo.coord) {
        scatter.push({ name: geo.name, value: [...geo.coord, count] })
      }
    } else {
      overseasList.push({ label: geo.name, value: count })
    }
  }
  overseas.value = overseasList

  const mapData = Object.entries(provinceTotals).map(([name, value]) => ({
    name,
    value,
  }))
  const maxVal = Math.max(1, ...mapData.map((d) => d.value))
  return { mapData, scatter, maxVal }
}

function render() {
  if (!chart) return
  const { mapData, scatter, maxVal } = build()

  chart.setOption(
    {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(24,34,49,0.94)',
        borderColor: 'rgba(89,164,255,0.34)',
        textStyle: { color: '#f4f7fb' },
        formatter: (p) => {
          if (p.seriesType === 'effectScatter') {
            return `${p.name}<br/>资源数：<b style="color:#59a4ff">${p.value[2]}</b>`
          }
          const v = p.value
          return `${p.name}<br/>资源数：<b style="color:#59a4ff">${
            Number.isFinite(v) ? v : 0
          }</b>`
        },
      },
      visualMap: {
        min: 0,
        max: maxVal,
        left: 16,
        bottom: 16,
        text: ['高', '低'],
        calculable: true,
        inRange: {
          color: ['#101720', '#173454', '#2f7df6', '#18c7be'],
        },
        textStyle: { color: '#8d9aaa' },
        itemWidth: 12,
        itemHeight: 90,
      },
      geo: {
        map: 'china',
        roam: true,
        scaleLimit: { min: 1, max: 6 },
        zoom: 1.18,
        itemStyle: {
          areaColor: 'rgba(16,23,32,0.72)',
          borderColor: 'rgba(89,164,255,0.44)',
          borderWidth: 1,
          shadowColor: 'rgba(47,125,246,0.22)',
          shadowBlur: 10,
        },
        emphasis: {
          itemStyle: {
            areaColor: 'rgba(47,125,246,0.26)',
            borderColor: '#59a4ff',
            borderWidth: 1.4,
          },
          label: { show: false },
        },
        silent: true, // let the map series above handle hover
      },
      series: [
        {
          name: '资源分布',
          type: 'map',
          map: 'china',
          geoIndex: 0,
          data: mapData,
        },
        {
          name: '热点',
          type: 'effectScatter',
          coordinateSystem: 'geo',
          data: scatter,
          symbolSize: (val) => Math.min(26, 8 + (val[2] || 0) * 3),
          showEffectOn: 'render',
          rippleEffect: { brushType: 'stroke', scale: 3.5 },
          itemStyle: {
            color: '#18c7be',
            shadowBlur: 12,
            shadowColor: '#18c7be',
          },
          label: {
            show: true,
            position: 'right',
            formatter: '{b}',
            color: '#cfe6ff',
            fontSize: 11,
          },
          zlevel: 2,
        },
      ],
    },
    true
  )
}

onMounted(() => {
  ensureMap()
  chart = echarts.init(el.value)
  render()
  observer = new ResizeObserver(() => chart && chart.resize())
  observer.observe(el.value)
})

watch(() => props.regions, render, { deep: true })

onBeforeUnmount(() => {
  if (observer) observer.disconnect()
  if (chart) {
    chart.dispose()
    chart = null
  }
})
</script>

<style scoped>
.china-map-wrap {
  position: relative;
}
.china-map {
  width: 100%;
  height: v-bind(height);
}
.overseas {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 8px 4px 2px;
}
.overseas-title {
  color: var(--txt-muted);
  font-size: 12px;
  margin-right: 4px;
}
</style>
