<template>
  <header class="digital-header">
    <div class="header-copy"><span class="kicker">InfraControlHub · 运营工作台</span><h1>{{ DASHBOARD_TITLE }}</h1></div>
    <div class="header-actions">
      <span class="observed" :class="{stale}">{{ stale ? '数据延迟 · ' : '' }}{{ observedAt ? `观测 ${formatTime(observedAt)}` : '等待观测' }}</span>
      <el-button :aria-pressed="paused" @click="$emit('toggle-pause')">{{ paused ? '恢复自动刷新' : '暂停自动刷新' }}</el-button>
      <el-button :loading="loading" :icon="Refresh" @click="$emit('refresh')">刷新<span v-if="!paused" class="countdown"> {{ countdown }}s</span></el-button>
      <el-button circle :icon="fullscreen ? CloseBold : FullScreen" :aria-label="fullscreen ? '退出沉浸模式' : '进入沉浸模式'" @click="$emit('toggle-fullscreen')" />
    </div>
  </header>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
const {now} = useUiPreferences()
import { CloseBold,FullScreen,Refresh } from '@element-plus/icons-vue'
import { formatTime } from '@/utils/format'
import { DASHBOARD_TITLE } from '@/constants'
const props = defineProps<{observedAt?:string|null;countdown:number;loading?:boolean;fullscreen?:boolean;paused?:boolean}>()
defineEmits(['refresh','toggle-pause','toggle-fullscreen'])
const stale = computed(() => !!props.observedAt && (now.value-Date.parse(props.observedAt)>180000 || !Number.isFinite(Date.parse(props.observedAt))))
</script>
<style scoped>
.digital-header{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 0 14px;border-bottom:1px solid var(--border-color)}.header-copy{flex-shrink:0}.kicker{font-size:12px;color:var(--text-tertiary)}h1{margin:5px 0 0;font-size:24px;line-height:1.3;font-weight:650;color:var(--text-primary);letter-spacing:0}.header-actions{display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap}.header-actions :deep(.el-button+.el-button){margin-left:0}.observed{color:var(--text-secondary);font-size:12px}.observed.stale{color:var(--color-warning)}.countdown{margin-left:6px;color:var(--text-secondary);font-variant-numeric:tabular-nums}
@media(max-width:1450px){.observed{flex-basis:100%;text-align:right}}
@media(max-width:700px){.digital-header{align-items:flex-start;flex-direction:column}.header-actions{justify-content:flex-start}.observed{flex-basis:100%;text-align:left}.countdown{display:none}.header-actions :deep(.el-button){padding:8px}}
</style>
