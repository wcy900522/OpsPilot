<template>
  <div class="cluster-orbit" :class="{ 'is-moving': animate, 'is-demo': animate && decorativeMotion, 'is-muted': !online }">
    <div class="orbit-toolbar">
      <span><i />RESOURCE ORBIT</span>
      <button type="button" :disabled="!motionEnabled || !online" :aria-pressed="paused" @click="paused = !paused">
        <el-icon><component :is="animate ? VideoPause : VideoPlay" /></el-icon>
        {{ !online ? '静态快照' : !motionEnabled ? '静态模式' : paused ? '播放动效' : '暂停动效' }}
      </button>
    </div>

    <div class="orbit-scene" aria-label="集群资源域关联视图">
      <svg class="orbit-map" viewBox="0 0 800 500" preserveAspectRatio="none" aria-hidden="true" focusable="false">
        <g class="orbit-tracks">
          <ellipse cx="400" cy="230" rx="282" ry="171" />
          <ellipse cx="400" cy="230" rx="305" ry="190" stroke-dasharray="2 9" />
          <path d="M400 22v25m0 366v30M60 230h28m624 0h28" />
        </g>
        <g v-for="node in nodes" :key="node.key" :style="{ '--domain-color': node.color }" class="orbit-link" :class="{ highlighted: focused === node.key }">
          <path :d="node.path" />
          <path v-if="animate" :d="node.path" class="orbit-signal" :style="{ animationDelay: `${node.index * -1.4}s`, animationDuration: `${7 + node.index}s` }" />
          <circle :cx="node.x" :cy="node.y" r="4" />
        </g>
      </svg>

      <div class="orbit-pods">
        <div class="pod-matrix" aria-hidden="true"><i v-for="dot in podDots" :key="dot" :style="{ '--dot-index': dot }" /></div>
        <span><b>{{ cluster.counts?.pods ?? '—' }}</b> POD INSTANCES</span>
      </div>

      <div class="orbit-core">
        <div class="core-rings" aria-hidden="true"><i /><i /></div>
        <svg class="core-emblem" viewBox="0 0 48 48" fill="none" aria-hidden="true" focusable="false">
          <path d="m24 3 18 10.5v21L24 45 6 34.5v-21Z" stroke="currentColor" />
          <path d="m24 14 9 5v10l-9 5-9-5V19Zm0 0V8m9 11 5-3m-5 13 5 3m-14 2v6m-9-11-5 3m5-13-5-3m5 3 9 5 9-5m-9 5v10" stroke="currentColor" stroke-width="1.5" />
        </svg>
        <span>KUBERNETES</span>
        <strong>{{ cluster.version || 'API' }}</strong>
        <small :title="cluster.name">{{ cluster.name }}</small>
      </div>

      <button
        v-for="node in nodes"
        :key="node.key"
        type="button"
        class="orbit-node"
        :style="{ '--node-x': `${node.x / 8}%`, '--node-y': `${node.y / 5}%`, '--domain-color': node.color }"
        :aria-label="`${node.label} ${node.value}，进入资源列表`"
        @mouseenter="focused = node.key"
        @mouseleave="focused = null"
        @focus="focused = node.key"
        @blur="focused = null"
        @click="$emit('open-route', node.route)"
      >
        <span class="node-heading"><span class="node-icon"><el-icon><component :is="node.icon" /></el-icon></span><span class="node-code">{{ node.code }}</span><el-icon class="node-arrow"><TopRight /></el-icon></span>
        <strong>{{ node.value }}</strong>
        <span class="node-label">{{ node.label }}</span>
        <span class="node-underline" aria-hidden="true" />
      </button>
    </div>
    <footer class="orbit-caption"><span>资源域关联</span><p>光流为逻辑关联示意；点击资源域进入当前集群实时列表。</p></footer>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { TopRight, VideoPause, VideoPlay } from '@element-plus/icons-vue'
import { useUiPreferences } from '@/composables/useUiPreferences'

type ResourceTile = { key: string; code: string; label: string; value: number | string; icon: any; route: string }
const props = defineProps<{ cluster: { name: string; version?: string; health: string; counts?: { pods?: number } }; tiles: ResourceTile[] }>()
defineEmits<{ 'open-route': [route: string] }>()
const { motionEnabled, decorativeMotion } = useUiPreferences()
const paused = ref(false)
const focused = ref<string | null>(null)
const online = computed(() => props.cluster.health === 'healthy')
const animate = computed(() => online.value && motionEnabled.value && !paused.value)
const podDots = computed(() => Math.min(Math.max(Number(props.cluster.counts?.pods || 0), 0), 24))
const spots = [
  { x: 136, y: 120, color: 'var(--chart-blue)' },
  { x: 664, y: 120, color: 'var(--chart-violet)' },
  { x: 136, y: 350, color: 'var(--chart-rose)' },
  { x: 664, y: 350, color: 'var(--chart-green)' },
  { x: 400, y: 423, color: 'var(--chart-amber)' },
]
const nodes = computed(() => props.tiles.map((tile, index) => {
  const spot = spots[index % spots.length]
  return { ...tile, ...spot, index, path: `M 400 230 Q ${spot.x} 230 ${spot.x} ${spot.y}` }
}))
</script>

<style scoped>
.cluster-orbit {
  --orbit-accent: var(--color-primary-light);
  background: radial-gradient(ellipse at 50% 45%, color-mix(in srgb, var(--color-primary) 9%, transparent), transparent 64%), var(--bg-page);
}
.orbit-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 18px 0; }
.orbit-toolbar > span { display: inline-flex; align-items: center; gap: 7px; color: var(--text-tertiary); font: 10px var(--font-mono); letter-spacing: .13em; }
.orbit-toolbar > span i { width: 5px; height: 5px; border-radius: 50%; background: var(--orbit-accent); }
.orbit-toolbar button { display: inline-flex; align-items: center; gap: 5px; padding: 5px 8px; border: 1px solid var(--divider); border-radius: 4px; color: var(--text-secondary); background: var(--surface-hover); font-size: 11px; cursor: pointer; }
.orbit-toolbar button:disabled { cursor: default; color: var(--text-tertiary); }
.orbit-toolbar button:not(:disabled):hover { border-color: var(--orbit-accent); color: var(--orbit-accent); }
.orbit-scene { position: relative; height: 480px; overflow: hidden; background-image: radial-gradient(color-mix(in srgb, var(--color-primary) 16%, transparent) .7px, transparent .8px); background-size: 22px 22px; }
.orbit-map { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
.orbit-tracks { fill: none; stroke: var(--orbit-accent); stroke-width: .8; opacity: .15; }
.orbit-link { color: var(--domain-color); transition: opacity 180ms; }
.orbit-link > path { fill: none; stroke: currentColor; stroke-width: 1; stroke-opacity: .3; vector-effect: non-scaling-stroke; }
.orbit-link > circle { fill: currentColor; opacity: .6; }
.orbit-link.highlighted > path { stroke-opacity: .8; stroke-width: 1.6; }
.orbit-link > .orbit-signal { stroke-width: 2.5; stroke-opacity: .9; stroke-dasharray: 4 70; animation: cluster-signal 8s linear infinite; }
.orbit-pods { position: absolute; left: 50%; top: 7%; display: grid; justify-items: center; gap: 8px; transform: translateX(-50%); }
.pod-matrix { display: grid; grid-template-columns: repeat(8, 4px); gap: 4px; min-height: 4px; }
.pod-matrix i { width: 4px; height: 4px; border-radius: 1px; background: var(--chart-green); opacity: .5; }
.orbit-pods > span { color: var(--text-tertiary); font: 9px var(--font-mono); letter-spacing: .05em; white-space: nowrap; }
.orbit-pods b { color: var(--text-primary); font-weight: 600; }
.orbit-core { position: absolute; left: 50%; top: 46%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; width: 138px; height: 138px; padding: 12px; transform: translate(-50%, -50%); border: 1px solid color-mix(in srgb, var(--orbit-accent) 55%, transparent); border-radius: 50%; background: radial-gradient(circle at 50% 22%, color-mix(in srgb, var(--color-primary) 22%, var(--bg-container)), var(--bg-container)); box-shadow: 0 0 40px color-mix(in srgb, var(--color-primary) 10%, transparent), inset 0 0 22px color-mix(in srgb, var(--color-primary) 6%, transparent); }
.core-emblem { width: 36px; height: 36px; color: var(--orbit-accent); }
.orbit-core > span { color: var(--orbit-accent); font: 9px var(--font-mono); letter-spacing: .12em; }
.orbit-core strong { max-width: 100%; color: var(--text-primary); font: 600 17px var(--font-mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.orbit-core small { max-width: 106px; color: var(--text-secondary); font-size: 10px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.core-rings { position: absolute; inset: -13px; pointer-events: none; }
.core-rings i { position: absolute; inset: 0; border: 1px solid color-mix(in srgb, var(--orbit-accent) 23%, transparent); border-radius: 50%; }
.core-rings i + i { inset: -10px; border-style: dashed; border-color: color-mix(in srgb, var(--orbit-accent) 16%, transparent); }
.orbit-node { position: absolute; left: var(--node-x); top: var(--node-y); display: flex; flex-direction: column; align-items: flex-start; gap: 7px; width: clamp(110px, 22%, 160px); min-height: 112px; padding: 12px 14px; transform: translate(-50%, -50%); border: 1px solid color-mix(in srgb, var(--domain-color) 30%, var(--border-color)); border-radius: 10px; background: color-mix(in srgb, var(--bg-container) 94%, var(--domain-color)); color: var(--text-primary); text-align: left; cursor: pointer; box-shadow: 0 8px 24px #00000018; transition: border-color 180ms, background 180ms, box-shadow 180ms; }
.node-heading { display: flex; align-items: center; gap: 7px; width: 100%; color: var(--domain-color); }
.node-icon { display: grid; place-items: center; width: 26px; height: 26px; border: 1px solid color-mix(in srgb, var(--domain-color) 28%, transparent); border-radius: 50%; background: color-mix(in srgb, var(--domain-color) 8%, transparent); }
.node-icon .el-icon { font-size: 15px; }
.node-code { font: 10px var(--font-mono); letter-spacing: .07em; }
.node-arrow { margin-left: auto; color: var(--text-tertiary); font-size: 11px; }
.orbit-node > strong { max-width: 100%; font: 600 27px/1 var(--font-mono); overflow-wrap: anywhere; }
.node-label { color: var(--text-secondary); font-size: 12px; }
.node-underline { position: absolute; bottom: -1px; left: 22%; right: 22%; height: 1px; background: var(--domain-color); opacity: .55; }
.orbit-node:hover, .orbit-node:focus-visible { border-color: var(--domain-color); background: color-mix(in srgb, var(--bg-container) 89%, var(--domain-color)); box-shadow: 0 0 24px color-mix(in srgb, var(--domain-color) 12%, transparent); }
.orbit-node:focus-visible, .orbit-toolbar button:focus-visible { outline: 2px solid var(--orbit-accent); outline-offset: 4px; }
.orbit-caption { display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 12px 16px; border-top: 1px solid var(--divider); font-size: 11px; color: var(--text-tertiary); }
.orbit-caption > span { flex-shrink: 0; color: var(--color-primary); }
.orbit-caption p { margin: 0; line-height: 1.6; text-align: right; }
.is-moving .core-rings { animation: cluster-orbit-turn 60s linear infinite; }
.is-moving .pod-matrix i { animation: cluster-pod-glow 5s ease-in-out infinite; animation-delay: calc(var(--dot-index) * -.3s); }
.is-demo .core-rings i + i { animation: cluster-orbit-turn 24s linear infinite reverse; }
.is-muted { --orbit-accent: var(--text-tertiary); }
.is-muted .orbit-map, .is-muted .orbit-node, .is-muted .orbit-pods { filter: saturate(.25); }
@keyframes cluster-orbit-turn { to { transform: rotate(360deg); } }
@keyframes cluster-signal { to { stroke-dashoffset: -296; } }
@keyframes cluster-pod-glow { 50% { opacity: .95; } }
@media (max-width: 600px) {
  .orbit-scene { height: 470px; }
  .orbit-core { width: 100px; height: 100px; gap: 4px; }
  .core-emblem { width: 27px; height: 27px; }
  .orbit-core strong { font-size: 14px; }
  .orbit-core small { max-width: 86px; font-size: 9px; }
  .core-rings { inset: -8px; }
  .core-rings i + i { inset: -6px; }
  .orbit-node { width: clamp(86px, 27%, 104px); min-height: 104px; padding: 10px; gap: 6px; }
  .orbit-pods { top: 2%; }
  .node-heading { gap: 4px; }
  .node-code { font-size: 8px; }
  .node-icon { width: 21px; height: 21px; }
  .orbit-node > strong { font-size: 23px; }
  .node-label { font-size: 11px; }
  .orbit-toolbar { padding: 12px 10px 0; }
  .orbit-toolbar > span { font-size: 9px; letter-spacing: .06em; }
  .orbit-caption { align-items: flex-start; flex-direction: column; gap: 3px; padding: 10px 12px; }
  .orbit-caption p { text-align: left; }
}
@media (prefers-reduced-motion: reduce) {
  .cluster-orbit *, .cluster-orbit *::before, .cluster-orbit *::after { animation: none; transition: none; }
}
</style>
