<template>
  <DashboardPanel class="priority-panel" title="优先事项" description="风险、影响与下一步处置">
    <template #meta>按领域查看</template>
    <div class="priority-list">
      <button v-for="item in items" :key="item.key" type="button" @click="$emit('risk-click',item.key)">
        <span class="priority-index" :class="{risk:item.value != null && item.value > 0}">{{ item.value == null ? '—' : String(item.value).padStart(2,'0') }}</span>
        <span><strong>{{ item.title }}</strong><small>{{ item.value == null ? '数据暂不可用，请核对来源' : item.note }}</small></span><span class="next">查看 →</span>
      </button>
    </div>
    <p v-if="stale" class="priority-note">摘要不可用或已过期，当前状态未知。请刷新后再判断风险。</p>
    <p v-else class="priority-note">各领域口径独立；治理信号可能关联同一资源。</p>
  </DashboardPanel>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
import { isDashboardFresh } from '@/utils/dashboard-state'
import DashboardPanel from './DashboardPanel.vue'
import type { DashboardOperationsSummary,DashboardGovernanceSummary } from '@/types/dashboard'
const props = defineProps<{summary:DashboardOperationsSummary|null;governance:DashboardGovernanceSummary|null;stale?:boolean;kubernetesValid?:boolean}>()
const { now } = useUiPreferences()
defineEmits(['risk-click'])
const items = computed(() => {
  const d = props.stale ? null : props.summary
  const g = props.governance?.available && isDashboardFresh(props.governance.observed_at, now.value) ? props.governance : null
  return [
    {key:'alerts',title:'严重活动告警',value:d?.alerts.critical ?? null,note:'核对业务影响并认领告警'},
    {key:'executions',title:'失败执行',value:d ? d.cloud_operations.failed+d.automation.failed+d.delivery.failed : null,note:'云操作、自动化与发布 · 近 24H'},
    {key:'sync',title:'同步失败',value:d?.cloud_sync.failed ?? null,note:'检查账号凭据与同步任务日志'},
    {key:'kubernetes',title:'异常集群',value:d && props.kubernetesValid ? d.kubernetes.unhealthy : null,note:'检查集群连接与有效探测快照'},
    {key:'cost',title:'预算与费用异常',value:g?.available ? Number(g.budget_warning_count)+Number(g.cost_anomaly_count) : null,note:'查看预算预警与费用异常归因'},
  ]
})
</script>
<style scoped>
.priority-list{display:grid}.priority-list button{display:grid;grid-template-columns:40px minmax(0,1fr) auto;gap:12px;align-items:center;padding:13px 18px;border:0;border-bottom:1px solid var(--divider);background:transparent;color:var(--text-primary);cursor:pointer;text-align:left}.priority-list button:hover{background:var(--surface-hover)}.priority-index{display:grid;place-items:center;width:36px;height:36px;border:1px solid var(--border-color);font:600 18px var(--font-mono);color:var(--text-secondary)}.priority-index.risk{color:var(--color-danger);border-color:color-mix(in srgb,var(--color-danger) 38%,transparent);background:color-mix(in srgb,var(--color-danger) 8%,transparent)}.priority-list strong{font-size:14px;font-weight:600}.priority-list small{display:block;margin-top:5px;font-size:12px;color:var(--text-secondary);line-height:1.5}.next{font-size:12px;color:var(--color-primary-light);white-space:nowrap}.priority-note{padding:12px 18px;font-size:12px;color:var(--text-secondary);line-height:1.6}
</style>
