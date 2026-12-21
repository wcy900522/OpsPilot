<template>
  <header class="finops-page-header">
    <div class="header-copy">
      <h1>{{ title }}</h1>
      <p>{{ subtitle }}</p>
    </div>
    <div class="header-context">
      <span class="live-state" :class="{missing:!observedAt}"><i />{{ observedAt ? '成本事实已读取' : '等待成本数据' }}</span>
      <span>观测 {{ observedTime(observedAt) }}</span>
    </div>
    <div class="header-actions"><slot name="actions" /></div>
    <div v-if="$slots.filters" class="header-filters"><slot name="filters" /></div>
  </header>
</template>

<script setup lang="ts">
import { observedTime } from '@/utils/finops-format'

defineProps<{ title: string; subtitle: string; observedAt?: string | null }>()
</script>

<style scoped>
.finops-page-header { display:flex; flex-wrap:wrap; align-items:center; gap:12px 20px; padding-bottom:16px; border-bottom:1px solid var(--border-color); }
.header-copy { flex:1 1 320px; min-width:0; }
.header-copy h1 { margin:0; font-size:var(--font-size-page-title); line-height:var(--line-height-compact); }
.header-copy p { margin:5px 0 0; color:var(--text-secondary); line-height:var(--line-height-body); }
.header-context { display:grid; gap:5px; color:var(--text-tertiary); font-size:var(--font-size-caption); font-variant-numeric:tabular-nums; }
.live-state { color:var(--color-success); }
.live-state.missing { color:var(--text-tertiary); }
.live-state i { display:inline-block; width:7px; height:7px; margin-right:8px; border-radius:50%; background:currentColor; }
.header-actions { display:flex; flex-wrap:wrap; align-items:center; gap:8px; max-width:100%; }
.header-actions:empty { display:none; }
.header-actions :deep(.el-date-editor) { max-width:100%; }
.header-filters { flex:1 0 100%; min-width:0; padding-top:12px; border-top:1px solid var(--divider); }
@media(max-width:720px){ .header-copy p { font-size:13px; } .header-actions :deep(.el-date-editor) { width:170px; } }
</style>
