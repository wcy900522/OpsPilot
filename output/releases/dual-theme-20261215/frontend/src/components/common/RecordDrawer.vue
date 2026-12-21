<template>
  <el-drawer :model-value="modelValue" :title="title" size="min(760px, 100vw)" destroy-on-close @update:model-value="$emit('update:modelValue',$event)">
    <template v-if="record">
      <div class="record-heading"><strong>{{ record[identity] || record.id || title }}</strong><StatusTag v-if="record.status" :status="record.status" /></div>
      <dl class="record-fields"><div v-for="field in fields" :key="field.key"><dt>{{ field.label }}</dt><dd>{{ display(field) }}</dd></div></dl>
      <section v-if="record.error_message" class="record-error"><h3>失败原因</h3><p>{{ record.error_message }}</p></section>
      <slot :record="record" />
      <details class="record-json"><summary>查看原始记录</summary><pre>{{ JSON.stringify(record,null,2) }}</pre></details>
    </template>
    <template #footer><el-button @click="$emit('update:modelValue',false)">关闭详情</el-button></template>
  </el-drawer>
</template>
<script setup>
import StatusTag from './StatusTag.vue'
import { formatTime } from '@/utils/format'
const props = defineProps({ modelValue: Boolean, title: { type: String, required: true }, record: { type: Object, default: null }, identity: { type: String, default: 'id' }, fields: { type: Array, default: () => [] } })
defineEmits(['update:modelValue'])
function display(field) {
  const value = props.record?.[field.key]
  if (value == null || value === '') return '—'
  return field.time ? formatTime(value) : typeof value === 'object' ? JSON.stringify(value) : value
}
</script>
<style scoped>
.record-heading{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;padding-bottom:20px;border-bottom:1px solid var(--border-color)}.record-heading>strong{font:600 16px var(--font-mono);color:var(--text-primary);overflow-wrap:anywhere}.record-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));margin-top:8px}.record-fields>div{display:grid;gap:8px;padding:16px 12px 16px 0;border-bottom:1px solid var(--divider);min-width:0}.record-fields dt{font-size:12px;color:var(--text-tertiary)}.record-fields dd{font-size:14px;line-height:1.6;color:var(--text-primary);overflow-wrap:anywhere;font-variant-numeric:tabular-nums}.record-json{margin-top:20px}.record-json summary{cursor:pointer;font-size:13px;color:var(--color-primary-light);padding:10px 0}.record-json pre{max-height:55dvh;overflow:auto;max-width:100%;padding:14px;border:1px solid var(--border-color);border-radius:var(--radius-sm);background:var(--bg-input);color:var(--text-secondary);font:12px/1.7 var(--font-mono);white-space:pre-wrap;overflow-wrap:anywhere}.record-error{margin-top:20px;padding:14px;border-left:2px solid var(--color-danger);background:color-mix(in srgb,var(--color-danger) 6%,var(--bg-container))}.record-error h3{font-size:13px;color:var(--color-danger);margin:0 0 8px}.record-error p{font-size:13px;line-height:1.7;white-space:pre-wrap;overflow-wrap:anywhere}@media(max-width:480px){.record-fields{grid-template-columns:minmax(0,1fr)}}
</style>
