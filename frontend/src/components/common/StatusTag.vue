<template>
  <el-tag
    :type="tagType"
    effect="plain"
    :size="size"
    class="status-tag"
    :class="`status-${statusKey}`"
  >
    <span class="status-dot" :class="{ pulse: isActive }"></span>
    {{ displayLabel }}
  </el-tag>
</template>

<script setup>
import { computed } from 'vue'

const STATUS_MAP = {
  running:   { type: 'success', label: '运行中' },
  available: { type: 'success', label: '可用' },
  stopped:   { type: 'info',    label: '已停止' },
  error:     { type: 'danger',  label: '异常' },
  expired:   { type: 'warning', label: '已过期' },
  unknown:   { type: 'info',    label: '未知' },
  no_data:   { type: 'info',    label: '无数据' },
  // sync statuses
  success:   { type: 'success', label: '成功' },
  failed:    { type: 'danger',  label: '失败' },
  failure:   { type: 'danger',  label: '失败' },
  building:  { type: 'warning', label: '构建中' },
  partial:   { type: 'warning', label: '部分成功' },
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
  healthy:   { type: 'success', label: '健康' },
  warning:   { type: 'warning', label: '告警' },
  unhealthy: { type: 'danger',  label: '异常' },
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
const isActive = computed(() => ['running', 'available', 'active', 'success', 'executing'].includes(statusKey.value))
</script>

<style scoped>
.status-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
  background: currentColor;
  opacity: 0.85;
}
.status-dot.pulse {
  animation: dot-pulse 2.2s ease-in-out infinite;
}
@keyframes dot-pulse {
  0%, 100% { opacity: 0.85; transform: scale(1); }
  50%       { opacity: 1;    transform: scale(1.3); }
}
</style>
