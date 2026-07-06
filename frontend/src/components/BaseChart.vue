<!--
  Thin ECharts wrapper: mounts a chart from a reactive `option`, auto-resizes
  with a ResizeObserver, and disposes on unmount. Keeps view files free of
  imperative echarts lifecycle code.
-->
<template>
  <div ref="el" class="base-chart" :style="{ height }"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  option: { type: Object, required: true },
  height: { type: String, default: '320px' },
})

const el = ref(null)
let chart = null
let observer = null

function render() {
  if (!chart) return
  // `notMerge: true` so stale series don't linger when data shape changes.
  chart.setOption(props.option, true)
}

onMounted(() => {
  chart = echarts.init(el.value)
  render()
  observer = new ResizeObserver(() => chart && chart.resize())
  observer.observe(el.value)
})

// option is always a new object from parent computed() — reference watch suffices.
watch(() => props.option, render)

onBeforeUnmount(() => {
  if (observer) observer.disconnect()
  if (chart) {
    chart.dispose()
    chart = null
  }
})
</script>

<style scoped>
.base-chart {
  width: 100%;
}
</style>
