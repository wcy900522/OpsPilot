<template>
  <section class="pod-diagnosis" aria-label="Pod 诊断摘要">
    <h4>Pod 诊断摘要</h4>
    <p>阶段：{{ status.phase || '未知' }} · Ready：{{ ready?.status ?? '未知' }}</p>
    <p v-if="status.reason || ready?.reason">{{ status.reason || ready.reason }}</p>
    <ul v-if="containers.length">
      <li v-for="item in containers" :key="item.name">
        <strong>{{ item.name }}</strong> · {{ stateLabel(item) }} · 重启 {{ item.restartCount ?? '未知' }}
      </li>
    </ul>
    <p v-else>尚无容器状态样本。</p>
    <div class="pod-actions">
      <el-button link @click="$emit('inspect','conditions')">就绪条件</el-button>
      <el-button link @click="$emit('inspect','events')">关联事件</el-button>
      <el-button v-if="canLogs" link @click="$emit('inspect','logs')">容器日志</el-button>
      <span v-else>当前角色无日志读取权限</span>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ manifest: { type: Object, required: true }, canLogs: Boolean })
defineEmits(['inspect'])
const status = computed(() => props.manifest.status || {})
const ready = computed(() => status.value.conditions?.find(condition => condition.type === 'Ready'))
const containers = computed(() => [
  ...(status.value.initContainerStatuses || []), ...(status.value.containerStatuses || []),
  ...(status.value.ephemeralContainerStatuses || []),
])
function stateLabel(item) {
  const state = item.state || {}
  if (state.waiting) return state.waiting.reason || '等待中'
  if (state.terminated) return state.terminated.reason || '已终止'
  return state.running ? '运行中' : '状态未知'
}
</script>

<style scoped>
.pod-diagnosis{padding-block:0 12px;overflow-wrap:anywhere}.pod-diagnosis h4{margin:0}.pod-diagnosis p,.pod-diagnosis ul{margin-block:8px}.pod-diagnosis ul{padding-inline-start:20px}.pod-actions{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center}.pod-actions .el-button{margin:0}
</style>
