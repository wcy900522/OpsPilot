<template>
  <span :title="statusKey === 'unreported' ? '采集接口未提供该资源的运行状态' : undefined" class="status-badge" :class="`is-${tagType}`">
    <span class="status-dot" :class="{ pulse: isActive }" aria-hidden="true"></span>
    {{ displayLabel }}
  </span>
</template>

<script setup>
import { computed } from 'vue'

const STATUS_MAP = {
  running:   { type: 'success', label: '运行中' },
  available: { type: 'success', label: '可用' },
  stopped:   { type: 'info',    label: '已停止' },
  error:     { type: 'danger',  label: '异常' },
  expired:   { type: 'warning', label: '已过期' },
  unreported: { type: 'info', label: '未提供状态' },
  normal: { type: 'success', label: '正常' },
  renewaldue: { type: 'warning', label: '急需续费' },
  redemptiondue: { type: 'danger', label: '急需赎回' },
  unknown:   { type: 'info',    label: '未知' },
  no_data:   { type: 'info',    label: '无数据' },
  // sync statuses
  success:   { type: 'success', label: '成功' },
  failed:    { type: 'danger',  label: '失败' },
  failure:   { type: 'danger',  label: '失败' },
  building:  { type: 'warning', label: '构建中' },
  partial:   { type: 'warning', label: '部分成功' },
  queued:    { type: 'info',    label: '排队中' },
  pending:   { type: 'warning', label: '待处理' },
  executing: { type: 'warning', label: '执行中' },
  cancelled: { type: 'info',    label: '已取消' },
  rolled_back: { type: 'info',  label: '已回滚' },
  none:      { type: 'info',    label: '无' },
  requested: { type: 'warning', label: '已请求' },
  succeeded: { type: 'success', label: '已完成' },
  approved:  { type: 'success', label: '已批准' },
  rejected:  { type: 'danger',  label: '已拒绝' },
  disabled:  { type: 'info',    label: '已禁用' },
  inactive:  { type: 'info',    label: '未启用' },
  // account statuses
  active:    { type: 'success', label: '正常' },
  invalid:   { type: 'danger',  label: '凭据失效' },
  degraded: { type:'warning',label:'降级' },
  stale: { type:'warning',label:'已过期' },
  unavailable: { type:'danger',label:'不可用' },
  unconfigured: { type:'info',label:'未配置' },
  healthy:   { type: 'success', label: '健康' },
  warning:   { type: 'warning', label: '告警' },
  unhealthy: { type: 'danger',  label: '异常' },
  missing:   { type: 'danger',  label: '云端缺失' },
}

const props = defineProps({
  status: { type: String, default: 'unknown' },
  label: { type: String, default: '' },
  size: { type: String, default: 'small' },
})

const statusKey = computed(() => (props.status || 'unknown').toLowerCase())
const entry = computed(() => STATUS_MAP[statusKey.value] || { type: 'info', label: props.status || '未知' })
const tagType = computed(() => entry.value.type)
const displayLabel = computed(() => props.label || entry.value.label)
const isActive = computed(() => ['running', 'executing'].includes(statusKey.value))
</script>

<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 24px;
  padding: 0 10px;
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
  color: var(--status-tone);
  background: color-mix(in srgb, var(--status-tone) 12%, transparent);
  border: 1px solid color-mix(in srgb, var(--status-tone) 24%, transparent);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.035);
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
  background: currentColor;
}

@media (prefers-reduced-motion: no-preference) {
  html[data-decorative-motion="true"] .status-dot.pulse {
    box-shadow: 0 0 0 0 currentColor;
    animation: dot-pulse 2s ease-in-out infinite;
    filter: drop-shadow(0 0 4px currentColor);
  }
}

.is-success {
  --status-tone: var(--color-success);
}

.is-danger {
  --status-tone: var(--color-danger);
}

.is-warning {
  --status-tone: var(--color-warning);
}

.is-info {
  --status-tone: var(--text-tertiary);
}

@keyframes dot-pulse {
  0% { box-shadow: 0 0 0 0 color-mix(in srgb, currentColor 45%, transparent); }
  70%, 100% { box-shadow: 0 0 0 5px transparent; }
}
</style>
