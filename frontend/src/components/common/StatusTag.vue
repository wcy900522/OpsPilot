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
  // sync statuses
  success:   { type: 'success', label: '成功' },
  failed:    { type: 'danger',  label: '失败' },
  partial:   { type: 'warning', label: '部分成功' },
  // account statuses
  active:    { type: 'success', label: '正常' },
  invalid:   { type: 'danger',  label: '凭据失效' },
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
const isActive = computed(() => ['running', 'available', 'active', 'success'].includes(statusKey.value))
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
