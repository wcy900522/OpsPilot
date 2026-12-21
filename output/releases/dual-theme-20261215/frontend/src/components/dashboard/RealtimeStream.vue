<template>
  <DashboardPanel class="stream-panel" title="运营事件流" kicker="REALTIME STREAM" description="聚合告警、同步、变更、交付与成本治理事件">
    <template #meta><span>最近 {{ displayed.length }} 条</span><button v-if="pending" type="button" class="accept-events" @click="accept">{{ addedCount ? `新增 ${addedCount} 条` : '事件状态有更新' }} · 点击载入</button></template>
    <p v-if="failed || stale" class="stream-notice" role="status">{{ failed ? '事件读取失败' : '事件数据已过期' }}{{ displayed.length ? '，以下为上次结果，供参考。' : '，当前事件状态未知。' }}</p>
    <div v-if="displayed.length" class="stream-list">
      <button v-for="item in displayed" :key="`${item.source_type}-${item.source_id}`" type="button" @click="$emit('event-click', item)">
        <span class="stream-mark" :class="tone(item)"><i /></span>
        <span class="stream-source">{{ sourceLabel(item.source_type) }}</span>
        <span class="stream-copy"><strong :title="item.title">{{ item.title }}</strong><small :title="item.summary || '没有附加说明'">{{ item.summary || '没有附加说明' }}</small></span>
        <em>{{ statusLabel(item.status) }}</em>
        <time>{{ formatTime(item.occurred_at) }}</time>
      </button>
    </div>
    <div v-else class="empty-stream">{{ loading ? '正在读取运营事件' : failed || stale ? '请刷新后查看运营事件' : '当前没有运营事件' }}</div>
  </DashboardPanel>
</template>

<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { formatTime } from '@/utils/format'
import DashboardPanel from '@/components/dashboard/DashboardPanel.vue'
import type { DashboardEvent } from '@/types/dashboard'

const props = defineProps<{ events: DashboardEvent[]; failed?: boolean; stale?: boolean; loading?: boolean }>()
const displayed = ref<DashboardEvent[]>([])
const pending = ref(false)
watch(() => props.events, (next) => {
  if (!displayed.value.length) { displayed.value = next; pending.value = false }
  else pending.value = JSON.stringify(next) !== JSON.stringify(displayed.value)
}, {immediate:true})
const addedCount = computed(() => {const ids=new Set(displayed.value.map(item=>`${item.source_type}-${item.source_id}`));return props.events.filter(item=>!ids.has(`${item.source_type}-${item.source_id}`)).length})
function accept(){displayed.value=props.events;pending.value=false}
defineEmits<{ 'event-click': [event: DashboardEvent] }>()

const sourceLabel = (source: string) => ({ alert: '告警', cloud_sync: '同步', cloud_operation: '云变更', automation: '自动化', delivery: '交付', kubernetes: '容器', finops: '成本' } as Record<string,string>)[source] || source
const statusLabel = (status: string) => ({ failed: '失败', success: '成功', firing: '触发', active: '活动', pending: '等待', resolved: '恢复' } as Record<string,string>)[status] || status
function tone(item: DashboardEvent) {
  if (['critical', 'fatal', 'danger'].includes(item.severity || '') || item.status === 'failed') return 'danger'
  if (item.severity === 'warning' || item.status === 'pending') return 'warning'
  if (['success', 'resolved'].includes(item.status)) return 'success'
  return 'info'
}
</script>

<style scoped>
.stream-list{max-height:318px;overflow:auto}.stream-list button{display:grid;grid-template-columns:18px 64px minmax(0,1fr) auto 126px;align-items:center;gap:11px;width:100%;min-height:56px;padding:9px 16px;border:0;border-bottom:1px solid var(--divider);background:transparent;color:inherit;text-align:left;cursor:pointer;transition:background var(--motion-fast),transform var(--motion-fast)}.stream-list button:hover{background:var(--surface-hover);transform:translateX(2px)}.stream-list button:focus-visible{outline:2px solid var(--color-primary);outline-offset:-2px}.stream-mark{position:relative;align-self:stretch}.stream-mark::after{position:absolute;top:23px;bottom:-20px;left:5px;width:1px;background:linear-gradient(var(--divider),rgba(77,203,255,.13));content:''}.stream-list button:last-child .stream-mark::after{display:none}.stream-mark i{position:absolute;top:13px;left:1px;width:8px;height:8px;border-radius:50%;background:var(--color-primary);box-shadow:0 0 8px rgba(77,203,255,.48)}.stream-mark.danger i{background:var(--color-danger);box-shadow:0 0 9px rgba(255,102,122,.68)}.stream-mark.warning i{background:var(--color-warning);box-shadow:0 0 8px rgba(240,180,90,.5)}.stream-mark.success i{background:var(--color-success);box-shadow:0 0 8px rgba(57,201,145,.5)}.stream-source{color:var(--text-secondary);font:700 var(--font-size-caption) var(--font-mono)}.stream-copy{display:grid;min-width:0;gap:3px}.stream-copy strong,.stream-copy small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.stream-copy strong{font-size:var(--font-size-body);font-weight:620}.stream-copy small{color:var(--text-tertiary);font-size:var(--font-size-caption)}.stream-list em{padding:4px 6px;border:1px solid var(--divider);font-style:normal;color:var(--text-secondary);font-size:var(--font-size-caption)}.stream-list time{color:var(--text-tertiary);font:var(--font-size-caption) var(--font-mono);text-align:right}.empty-stream{display:grid;place-items:center;min-height:230px;color:var(--text-tertiary);font-size:var(--font-size-body)}
@media(max-width:720px){.stream-list button{grid-template-columns:16px minmax(0,1fr) auto}.stream-source,.stream-list time{display:none}}
.accept-events{padding:6px 8px;border:1px solid var(--color-primary);border-radius:3px;background:var(--bg-elevated);color:var(--color-primary-light);cursor:pointer;font-size:12px}.stream-panel :deep(.dashboard-panel__meta){flex-wrap:wrap;white-space:normal}
.stream-notice{padding:12px 16px;border-bottom:1px solid var(--divider);color:var(--color-warning);font-size:13px;line-height:1.6}
</style>
