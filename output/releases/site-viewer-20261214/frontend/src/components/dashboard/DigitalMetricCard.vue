<template>
  <button type="button" class="metric-card" :class="[`tone-${tone}`, {updated}]" :title="context" @click="$emit('select')">
    <span class="metric-icon"><el-icon><component :is="icon" /></el-icon></span>
    <span class="metric-copy"><small>{{ label }}</small><strong>{{ display || (value == null ? '—' : value.toLocaleString('zh-CN')) }}</strong></span>
    <span class="metric-context">{{ context }}</span>
    <span class="metric-corner" aria-hidden="true" />
  </button>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import type { DashboardTone } from '@/types/dashboard'

const props = withDefaults(defineProps<{
  label: string
  value: number | null
  display?: string
  context?: string
  tone?: DashboardTone
  icon: unknown
}>(), { display: '', context: '', tone: 'neutral' })

defineEmits<{ select: [] }>()

const updated = ref(false)
let timer: ReturnType<typeof setTimeout>
watch(() => props.value, (next, previous) => {
  if (next === previous || previous == null) return
  updated.value = true
  clearTimeout(timer)
  timer = setTimeout(() => {updated.value = false}, 800)
})
onBeforeUnmount(() => clearTimeout(timer))
</script>

<style scoped>
.metric-card{--metric-color:var(--text-tertiary);position:relative;display:grid;grid-template-columns:48px 1fr;grid-template-rows:1fr auto;align-items:center;gap:8px 14px;min-width:0;min-height:132px;padding:18px 18px 17px 20px;border:1px solid var(--border-color);background:radial-gradient(circle at 94% 0,color-mix(in srgb,var(--metric-color) 9%,transparent),transparent 43%),repeating-linear-gradient(90deg,color-mix(in srgb,var(--metric-color) 15%,transparent) 0 5px,transparent 5px 11px) left bottom/94px 1px no-repeat,linear-gradient(145deg,rgba(255,255,255,.018),transparent 56%),var(--bg-container);color:inherit;text-align:left;cursor:pointer;overflow:hidden;box-shadow:var(--shadow-panel),inset 0 1px 0 rgba(255,255,255,.025);transition:border-color var(--motion-slow),transform var(--motion-slow),box-shadow var(--motion-slow)}.metric-card::before{position:absolute;inset:0 auto 0 0;width:3px;background:linear-gradient(180deg,var(--metric-color),color-mix(in srgb,var(--metric-color) 26%,transparent));box-shadow:0 0 16px color-mix(in srgb,var(--metric-color) 56%,transparent);content:''}.metric-card::after{position:absolute;top:-40px;right:-30px;width:112px;height:112px;border:1px solid color-mix(in srgb,var(--metric-color) 12%,transparent);border-radius:50%;box-shadow:0 0 0 19px color-mix(in srgb,var(--metric-color) 2%,transparent),0 0 0 38px color-mix(in srgb,var(--metric-color) 1%,transparent);content:'';pointer-events:none}.metric-card:hover{border-color:color-mix(in srgb,var(--metric-color) 45%,var(--border-color));transform:translateY(-3px);box-shadow:0 14px 30px rgba(2,8,18,.24),0 0 22px color-mix(in srgb,var(--metric-color) 5%,transparent),inset 0 1px 0 rgba(255,255,255,.04)}.metric-card:active{transform:translateY(-1px) scale(.995)}.metric-card:focus-visible{outline:2px solid var(--color-primary);outline-offset:2px}
.metric-icon{position:relative;z-index:1;display:grid;grid-row:1/-1;place-items:center;width:46px;height:46px;border:1px solid color-mix(in srgb,var(--metric-color) 24%,var(--divider));background:color-mix(in srgb,var(--metric-color) 6%,var(--surface-muted));color:var(--metric-color);box-shadow:inset 0 0 16px color-mix(in srgb,var(--metric-color) 5%,transparent)}.metric-icon :deep(.el-icon){font-size:19px}.metric-copy{position:relative;z-index:1;display:flex;align-items:baseline;justify-content:space-between;gap:10px;min-width:0}.metric-copy small{color:var(--text-secondary);font-size:var(--font-size-body);font-weight:650}.metric-copy strong{color:var(--text-primary);font:680 var(--font-size-metric) var(--font-mono);font-variant-numeric:tabular-nums;letter-spacing:-.045em;text-shadow:0 0 20px color-mix(in srgb,var(--metric-color) 10%,transparent)}.metric-context{position:relative;z-index:1;grid-column:2;overflow:hidden;color:var(--text-tertiary);font-size:var(--font-size-caption);line-height:var(--line-height-body);text-overflow:ellipsis;white-space:nowrap}.metric-corner{position:absolute;z-index:1;right:5px;bottom:5px;width:18px;height:18px;border-right:1px solid color-mix(in srgb,var(--metric-color) 55%,transparent);border-bottom:1px solid color-mix(in srgb,var(--metric-color) 55%,transparent)}
.tone-danger{--metric-color:var(--color-danger)}.tone-warning{--metric-color:var(--color-warning)}.tone-success{--metric-color:var(--color-success)}.tone-info{--metric-color:var(--color-primary)}.tone-danger .metric-icon,.tone-danger strong{color:var(--color-danger)}.tone-warning .metric-icon,.tone-warning strong{color:var(--color-warning)}.tone-success .metric-icon{color:var(--color-success)}.tone-info .metric-icon{color:var(--color-primary)}
@media(prefers-reduced-motion:reduce){.metric-card{transition:none}.metric-card:hover,.metric-card:active{transform:none}}

.metric-card{grid-template-columns:1fr auto;grid-template-rows:auto auto;gap:7px;min-height:106px;padding:13px 14px;border-radius:3px}.metric-icon{grid-column:2;grid-row:1;width:28px;height:28px}.metric-icon :deep(.el-icon){font-size:15px}.metric-copy{grid-column:1;grid-row:1;align-items:flex-start;flex-direction:column;gap:6px}.metric-copy small{font-size:13px;white-space:nowrap}.metric-copy strong{font-size:28px;line-height:1.1}.metric-context{grid-column:1/-1;font-size:12px}.metric-card:hover{transform:none}.metric-card.updated{background-color:var(--bg-elevated);border-color:var(--metric-color)}
@media(min-width:1651px){.metric-card{padding:12px}.metric-icon{display:none}.metric-copy{grid-column:1/-1}.metric-context{font-size:12px}}
@media(max-width:600px){.metric-card{min-height:110px;padding:12px}.metric-copy strong{font-size:26px}}
</style>
