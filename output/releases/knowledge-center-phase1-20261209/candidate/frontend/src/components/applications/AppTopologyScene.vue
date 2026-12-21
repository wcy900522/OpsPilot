<template>
  <section class="scene-panel" aria-label="应用三维拓扑">
    <header class="scene-header">
      <div class="scene-title">
        <strong>关系视图</strong>
        <span v-if="scene.nodes.length">{{ scene.nodes.length }} 个节点 · {{ scene.links.length }} 条关系</span>
      </div>
      <div v-if="scene.nodes.length" class="camera-controls" aria-label="视角控制">
        <el-button :icon="ArrowLeft" aria-label="向左旋转" @click="rotate(-0.12, 0)" />
        <el-button :icon="ArrowRight" aria-label="向右旋转" @click="rotate(0.12, 0)" />
        <el-button :icon="RefreshLeft" @click="resetCamera">重置视角</el-button>
      </div>
    </header>

    <el-empty v-if="!scene.nodes.length" description="当前筛选范围没有匹配节点" :image-size="78" />
    <div v-else class="scene-viewport">
      <div
        class="scene-stage"
        :class="{ 'is-dragging': drag }"
        :style="{ '--scene-width': `${projection.width}px`, height: `${projection.height}px` }"
        @pointerdown="startDrag"
        @pointermove="moveDrag"
        @pointerup="stopDrag"
        @pointercancel="stopDrag"
        @lostpointercapture="stopDrag"
      >
        <svg class="scene-geometry" :viewBox="`0 0 ${projection.width} ${projection.height}`" preserveAspectRatio="none" aria-hidden="true">
          <g v-for="plane in projection.planes" :key="plane.level" :class="`layer-${plane.level}`">
            <polygon :points="plane.points" />
            <text :x="plane.label.x" :y="plane.label.y" text-anchor="middle">{{ layerNames[plane.level] }}</text>
          </g>
          <path
            v-for="link in drawnLinks"
            :key="link.id"
            :d="link.path"
            :class="{ 'is-highlighted': link.highlighted, 'is-dimmed': selected && !link.highlighted }"
          />
        </svg>

        <button
          v-for="node in projection.nodes"
          :key="node.id"
          type="button"
          class="scene-node"
          :class="[
            `layer-${node.layer}`,
            { 'is-selected': selected?.id === node.id, 'is-dimmed': selected && !focusIds.has(node.id) },
          ]"
          :style="{ left: `${node.x / projection.width * 100}%`, top: `${node.y}px` }"
          :aria-pressed="selected?.id === node.id"
          :aria-label="`${typeLabel(node.source.node_type)}：${node.source.label}，${resourceStatusLabel(node.source.status)}`"
          :title="node.source.label"
          @click="selectedId = node.id"
        >
          <span class="node-type">
            <el-icon><component :is="layerIcons[node.layer]" /></el-icon>
            {{ typeLabel(node.source.node_type) }}
            <StatusTag :status="node.source.status || 'unknown'" />
          </span>
          <strong>{{ node.source.label }}</strong>
        </button>
      </div>
    </div>

    <footer v-if="scene.nodes.length" class="scene-footer">
      <template v-if="selected">
        <div class="selection">
          <div class="selection-title">
            <strong>{{ selected.source.label }}</strong>
            <StatusTag :status="selected.source.status || 'unknown'" />
          </div>
          <div v-if="relatedEnvironments.length" class="related-environments">
            <span>关联环境</span>
            <button
              v-for="environment in relatedEnvironments"
              :key="environment.id"
              type="button"
              @click="selectedId = environment.id"
            >{{ environment.source.label }}</button>
          </div>
          <span v-else-if="selected.layer === 2">当前范围没有环境绑定</span>
        </div>
        <div class="selection-actions">
          <el-button text @click="selectedId = null">清除选择</el-button>
          <el-button type="primary" :icon="ArrowRight" @click="$emit('open', selected.source)">节点详情</el-button>
        </div>
      </template>
      <span v-else>选择节点查看关联路径。拖动空白处旋转视角。</span>
    </footer>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ArrowLeft, ArrowRight, Box, Collection, Connection, RefreshLeft } from '@element-plus/icons-vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { resourceStatusLabel } from '@/constants'
import { buildTopologyScene, connectedNodes, projectTopology } from './topologyScene'

const props = defineProps({
  topology: { type: Object, required: true },
  environmentId: { type: [Number, String], default: null },
  matchesNode: { type: Function, required: true },
  typeLabel: { type: Function, required: true },
  zoom: { type: Number, default: 100 },
})

defineEmits(['open'])

const layerNames = ['应用', '环境', '资源']
const layerIcons = [Box, Collection, Connection]
const defaultView = { yaw: 0.97, pitch: 0.24 }
const camera = ref({ ...defaultView })
const selectedId = ref(null)
const drag = ref(null)

const scene = computed(() => buildTopologyScene(props.topology, props.environmentId, props.matchesNode))
const selected = computed(() => scene.value.nodes.find(node => node.id === selectedId.value))
const projection = computed(() => projectTopology(
  scene.value.nodes, camera.value.yaw, camera.value.pitch, props.zoom / 100,
))
const ancestors = computed(() => selected.value ? connectedNodes(selectedId.value, scene.value.parents) : new Set())
const descendants = computed(() => selected.value ? connectedNodes(selectedId.value, scene.value.children) : new Set())
const focusIds = computed(() => new Set([...ancestors.value, ...descendants.value]))
const relatedEnvironments = computed(() => scene.value.nodes.filter(node => node.layer === 1 && focusIds.value.has(node.id)))

const drawnLinks = computed(() => {
  const positions = new Map(projection.value.nodes.map(node => [node.id, node]))
  return scene.value.links.map(link => {
    const { x: x1, y: y1 } = positions.get(link.source)
    const { x: x2, y: y2 } = positions.get(link.target)
    const middle = (x1 + x2) / 2
    const highlighted = [ancestors.value, descendants.value].some(set => set.has(link.source) && set.has(link.target))
    return { id: link.id, highlighted, path: `M ${x1} ${y1} C ${middle} ${y1}, ${middle} ${y2}, ${x2} ${y2}` }
  })
})

watch(scene, () => {
  if (!selected.value) selectedId.value = null
})

function rotate(yaw, pitch) {
  camera.value = {
    yaw: Math.max(0.7, Math.min(1.34, camera.value.yaw + yaw)),
    pitch: Math.max(-0.28, Math.min(0.44, camera.value.pitch + pitch)),
  }
}

function resetCamera() {
  camera.value = { ...defaultView }
}

function startDrag(event) {
  if (event.pointerType !== 'mouse' || event.button !== 0 || event.target.closest('button')) return
  event.currentTarget.setPointerCapture(event.pointerId)
  drag.value = { id: event.pointerId, x: event.clientX, y: event.clientY }
}

function moveDrag(event) {
  if (drag.value?.id !== event.pointerId) return
  rotate((event.clientX - drag.value.x) * 0.006, (event.clientY - drag.value.y) * 0.004)
  drag.value = { id: event.pointerId, x: event.clientX, y: event.clientY }
}

function stopDrag(event) {
  if (drag.value?.id === event.pointerId) drag.value = null
}
</script>

<style scoped>
.scene-panel { min-width: 0; background: var(--bg-container); }
.scene-header, .scene-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px 18px;
  padding: 12px 16px;
  font-size: 13px;
  color: var(--text-secondary);
}
.scene-header { border-bottom: 1px solid var(--divider); }
.scene-footer { min-height: 62px; border-top: 1px solid var(--divider); }
.scene-title, .camera-controls, .selection-title, .selection-actions, .related-environments {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
}
.scene-title strong, .selection-title strong { color: var(--text-primary); }
.camera-controls, .selection-actions { gap: 8px; }
.camera-controls :deep(.el-button + .el-button),
.selection-actions :deep(.el-button + .el-button) { margin-left: 0; }
.scene-viewport { max-height: min(56vh, 520px); overflow: auto; }
.scene-stage {
  width: max(100%, var(--scene-width));
  position: relative;
  overflow: hidden;
  background: radial-gradient(ellipse at 58% 45%, var(--color-primary-soft), transparent 65%), var(--bg-input);
  cursor: grab;
  user-select: none;
}
.scene-stage.is-dragging { cursor: grabbing; }
.scene-geometry { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
.layer-0 { --layer-color: var(--chart-blue); }
.layer-1 { --layer-color: var(--chart-violet); }
.layer-2 { --layer-color: var(--chart-green); }
.scene-geometry polygon {
  fill: var(--layer-color);
  fill-opacity: 0.05;
  stroke: var(--layer-color);
  stroke-opacity: 0.24;
  stroke-dasharray: 4 5;
}
.scene-geometry text { fill: var(--layer-color); font: 600 14px var(--font-sans); }
.scene-geometry path { fill: none; stroke: var(--color-primary-light); stroke-opacity: 0.32; stroke-width: 1.2; }
.scene-geometry path.is-highlighted { stroke-opacity: 0.94; stroke-width: 2; }
.scene-geometry path.is-dimmed { stroke-opacity: 0.1; }
.scene-node {
  position: absolute;
  display: grid;
  gap: 4px;
  width: 138px;
  min-height: 52px;
  padding: 7px 9px;
  transform: translate(-50%, -50%);
  border: 1px solid color-mix(in srgb, var(--layer-color) 58%, var(--border-color));
  border-radius: var(--radius-md);
  background: var(--bg-container-strong);
  color: var(--text-primary);
  text-align: left;
  cursor: pointer;
}
.scene-node strong, .selection-title strong { overflow-wrap: anywhere; }
.scene-node strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
.node-type { display: flex; align-items: center; gap: 5px; color: var(--layer-color); font-size: 11px; }
.node-type :deep(.status-badge) {
  margin-inline-start: auto;
  height: 16px;
  gap: 3px;
  padding-inline: 4px;
  font-size: 9px;
}
.node-type :deep(.status-dot) { width: 4px; height: 4px; animation: none; }
.scene-node.is-dimmed { opacity: 0.36; }
.scene-node:hover, .scene-node:focus-visible, .scene-node.is-selected {
  opacity: 1;
  z-index: 1;
  outline: 2px solid var(--layer-color);
  outline-offset: 2px;
}
.selection { display: grid; min-width: 0; gap: 6px; }
.related-environments button {
  padding: 3px 8px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-btn);
  background: var(--surface-muted);
  color: var(--color-primary-light);
  cursor: pointer;
}
.related-environments button:hover { border-color: var(--color-primary-light); }
@media (max-width: 640px) {
  .scene-header, .scene-footer { padding-inline: 12px; }
  .scene-viewport { max-height: 390px; }
}
</style>
