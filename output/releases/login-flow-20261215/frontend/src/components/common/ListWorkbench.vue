<template>
  <section class="page-container list-workbench">
    <PageHeader :title="title" :description="description" :icon="icon" accent="var(--color-primary)">
      <template #actions>
        <slot name="actions" />
        <el-button :icon="Refresh" :loading="loading" @click="$emit('refresh')">刷新</el-button>
      </template>
    </PageHeader>
    <slot name="summary" />
    <div v-if="error" class="query-error" role="alert">
      <el-icon><WarningFilled /></el-icon><span>{{ error }}</span>
      <el-button link type="primary" :disabled="loading" @click="$emit('refresh')">重新读取</el-button>
    </div>
    <DataTableCard class="list-workbench-table" :aria-label="`${title}查询工作台`" :aria-busy="loading">
      <template v-if="$slots.filters" #filters>
        <ListFilterBar :label="`${title}筛选`"><slot name="filters" /></ListFilterBar>
      </template>
      <div class="list-context" role="status">
        <div class="list-count"><span>查询结果</span><strong>{{ error || total == null ? '—' : total.toLocaleString('zh-CN') }}</strong><span>{{ unit }}</span><span v-if="count != null && total != null && !error" class="page-count">当前页 {{ count }} {{ unit }}</span></div>
        <time :datetime="observedAt || undefined">{{ observedAt ? `${error ? '上次成功读取' : '读取'} ${formatTime(observedAt)}` : loading ? '正在读取数据' : '等待查询结果' }}</time>
      </div>
      <slot />
      <template v-if="$slots.footer" #footer><slot name="footer" /></template>
    </DataTableCard>
    <p v-if="note" class="list-note">{{ note }}</p>
    <slot name="overlays" />
  </section>
</template>
<script setup>
import { Refresh, WarningFilled } from '@element-plus/icons-vue'
import PageHeader from './PageHeader.vue'
import DataTableCard from './DataTableCard.vue'
import ListFilterBar from './ListFilterBar.vue'
import { formatTime } from '@/utils/format'
defineProps({
  title: { type: String, required: true }, description: { type: String, default: '' },
  icon: { type: String, default: 'Document' }, unit: { type: String, default: '条' },
  total: { type: Number, default: null }, count: { type: Number, default: null },
  loading: Boolean, error: { type: String, default: '' }, observedAt: { type: String, default: null },
  note: { type: String, default: '' },
})
defineEmits(['refresh'])
</script>
<style scoped>
.list-workbench{display:flex;flex-direction:column;gap:16px;min-width:0;color:var(--text-secondary)}
.list-context{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-inline:calc(-1 * var(--list-inset));padding:10px var(--list-inset);border-bottom:1px solid var(--divider);font-size:13px}
.list-count{display:flex;align-items:baseline;flex-wrap:wrap;gap:7px}.list-count strong{color:var(--text-primary);font:600 20px var(--font-mono);font-variant-numeric:tabular-nums}.page-count{padding-left:12px;margin-left:6px;border-left:1px solid var(--border-color);color:var(--text-tertiary)}
.list-context time{font-size:12px;color:var(--text-tertiary);font-variant-numeric:tabular-nums}
.list-workbench-table :deep(.el-table__empty-block){min-height:160px}
.list-note{font-size:12px;line-height:1.7;color:var(--text-tertiary)}
.query-error{display:flex;align-items:center;gap:10px;padding:12px 16px;border:1px solid color-mix(in srgb,var(--color-warning) 40%,transparent);border-radius:var(--radius-card);background:color-mix(in srgb,var(--color-warning) 5%,var(--bg-container));color:var(--color-warning);font-size:13px;line-height:1.6}.query-error>span{flex:1;min-width:0}.query-error>.el-icon{flex-shrink:0}
@media(max-width:640px){.page-count{margin-left:0;padding-left:8px}.query-error{flex-wrap:wrap;padding:12px}}
</style>
