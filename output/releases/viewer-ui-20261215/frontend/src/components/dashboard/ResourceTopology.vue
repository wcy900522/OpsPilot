<template>
  <DashboardPanel class="topology-panel" title="跨域运营关联" description="节点展示服务状态和各领域风险计数">
    <template #meta>{{ nodes.length }} 个运营节点</template>
    <div class="topology-scroll" :aria-busy="loading">
      <svg viewBox="0 0 800 370" class="topology-map" aria-label="运营领域逻辑关系，可按 Tab 选择节点">
        <defs><radialGradient id="ich-core-fill"><stop offset="0" stop-color="var(--bg-elevated)" /><stop offset="1" stop-color="var(--bg-container-strong)" /></radialGradient><radialGradient id="ich-node-fill"><stop offset="0" stop-color="var(--bg-container-strong)" /><stop offset="1" stop-color="var(--bg-container)" /></radialGradient><pattern id="ich-grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="var(--chart-blue)" stroke-opacity=".06" /></pattern></defs>
        <rect width="800" height="370" fill="url(#ich-grid)" />
        <g aria-hidden="true" class="core-orbits" :class="{'is-moving':decorativeMotion}"><circle cx="400" cy="185" r="76" /><circle cx="400" cy="185" r="95" stroke-dasharray="3 10" /><ellipse cx="400" cy="185" rx="235" ry="133" /></g>
        <g v-for="edge in paths" :key="edge.id" aria-hidden="true">
          <path :d="edge.d" fill="none" :stroke="color(edge.status)" :stroke-opacity="selected && ![edge.source,edge.target].includes(selected) ? .1 : .45" :stroke-width="selected && [edge.source,edge.target].includes(selected) ? 2 : 1" />
          <circle v-if="decorativeMotion && edge.animated" r="2.5" :fill="color(edge.status)"><animateMotion :dur="`${5 + edge.index}s`" repeatCount="indefinite" :path="edge.d" /></circle>
        </g>
        <g v-for="node in positions" :key="node.id" role="button" tabindex="0" :aria-label="`${node.label}，${nodeStatus(node)}，${node.metric_label || ''} ${node.value ?? '未知'}`" :aria-pressed="selected === node.id" class="topology-node" :class="{selected:selected === node.id}" @click="selected = node.id" @keydown.enter.prevent="selected = node.id" @keydown.space.prevent="selected = node.id" :style="{'--node-color':color(node.status)}">
          <circle :cx="node.x" :cy="node.y" :r="node.type === 'core' ? 61 : 44" :fill="node.type === 'core' ? 'url(#ich-core-fill)' : 'url(#ich-node-fill)'" :stroke="color(node.status)" :stroke-width="node.type === 'core' ? 2 : 1.4" class="node-disc" />
          <circle :cx="node.x" :cy="node.y" :r="node.type === 'core' ? 67 : 49" fill="none" :stroke="color(node.status)" stroke-opacity=".2" />
          <text :x="node.x" :y="node.y-5" text-anchor="middle" class="node-name">{{ node.type === 'core' ? 'ICH' : node.label }}</text>
          <text :x="node.x" :y="node.y+16" text-anchor="middle" class="node-value">{{ node.type === 'core' ? '运营关联' : `${node.metric_label} ${node.value ?? '—'}` }}</text>
        </g>
      </svg>
    </div>
    <footer class="topology-detail">
      <div v-if="selectedNode">
        <strong>{{ selectedNode.label }}</strong>
        <span>{{ nodeStatus(selectedNode) }}</span>
        <span>{{ selectedNode.metric_window }} {{ selectedNode.metric_label }} {{ selectedNode.value ?? '—' }}</span>
      </div>
      <span v-else>选择节点查看范围与状态</span>
      <el-button v-if="selectedNode?.route" link type="primary" @click="$emit('node-click', selectedNode)">进入工作台 →</el-button>
    </footer>
  </DashboardPanel>
</template>
<script setup lang="ts">
import { computed,ref } from 'vue'
import DashboardPanel from './DashboardPanel.vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
import type { DashboardTopologyEdge,DashboardTopologyNode } from '@/types/dashboard'
const props = defineProps<{nodes:DashboardTopologyNode[];edges:DashboardTopologyEdge[];loading?:boolean}>()
defineEmits(['node-click'])
const { decorativeMotion } = useUiPreferences()
const selected = ref('ich')
const spots = [[160,82],[400,52],[640,82],[640,288],[400,318],[160,288]]
const positions = computed(() => {let index=0;return props.nodes.map(node => {const [x,y] = node.type === 'core' ? [400,185] : spots[index++ % spots.length];return {...node,x,y}})})
const selectedNode = computed(() => props.nodes.find(node => node.id === selected.value))
const paths = computed(() => props.edges.flatMap((edge,index) => {const a=positions.value.find(node => node.id === edge.source),b=positions.value.find(node => node.id === edge.target);return a && b ? [{...edge,index,d:`M ${a.x} ${a.y} Q ${(a.x+b.x)/2} ${(a.y+b.y)/2+22} ${b.x} ${b.y}`}] : []}))
const color = (status:string) => ({healthy:'var(--color-success)',degraded:'var(--color-warning)',unavailable:'var(--color-danger)',unknown:'var(--chart-violet)',unconfigured:'var(--text-tertiary)'}[status] || 'var(--text-tertiary)')
function nodeStatus(node: DashboardTopologyNode) {
  const labels = { healthy: '健康', degraded: '降级', unavailable: '不可用', unknown: '未知或过期', unconfigured: '未配置' }
  const label = labels[node.status]
  return node.status_scope ? `${node.status_scope}${label}` : label
}
</script>
<style scoped>
.topology-scroll{overflow:auto;background:var(--surface-muted)}.topology-map{display:block;width:100%;min-width:570px;max-height:390px}.core-orbits{fill:none;stroke:var(--chart-blue);stroke-opacity:.15;transform-origin:400px 185px}.core-orbits.is-moving{animation:orbit-turn 80s linear infinite}.core-orbits circle:nth-child(2){stroke:var(--chart-violet);stroke-opacity:.4}.topology-node{cursor:pointer;outline:none}.node-disc{filter:drop-shadow(0 0 7px color-mix(in srgb,var(--node-color) 28%,transparent));transition:stroke-width 150ms,filter 150ms}.topology-node.selected .node-disc,.topology-node:hover .node-disc,.topology-node:focus-visible .node-disc{stroke-width:3;filter:drop-shadow(0 0 12px color-mix(in srgb,var(--node-color) 50%,transparent))}.topology-node:focus-visible circle:last-of-type{stroke-width:2;stroke-opacity:1;stroke-dasharray:4 3}.node-name{fill:var(--text-primary);font:600 14px var(--font-sans);pointer-events:none}.node-value{fill:var(--text-secondary);font:11px var(--font-sans);pointer-events:none}.topology-detail{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 18px;min-height:58px;border-top:1px solid var(--border-color);font-size:13px;color:var(--text-secondary)}.topology-detail>div{display:flex;flex-wrap:wrap;gap:8px 16px}.topology-detail strong{color:var(--text-primary);font-weight:550}@keyframes orbit-turn{to{transform:rotate(360deg)}}
</style>
