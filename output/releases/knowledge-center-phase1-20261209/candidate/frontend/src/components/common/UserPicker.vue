<template>
  <el-select :model-value="modelValue" clearable filterable remote :remote-method="search" :loading="loading" placeholder="搜索负责人姓名或账号" style="width:100%" @update:model-value="$emit('update:modelValue', $event || null)" @visible-change="value => value && search('')">
    <el-option v-for="row in options" :key="`${row.id}:${row.name}`" :value="row.id" :label="row.name" />
  </el-select>
  <span v-if="error" role="alert">负责人加载失败，请重试</span>
</template>
<script setup>
import { computed, ref } from 'vue'
import request from '@/api/request'
const props = defineProps({ modelValue: Number, label: String })
defineEmits(['update:modelValue'])
const rows = ref([]), selected = ref({}), loading = ref(false), error = ref(false)
let generation = 0
const options = computed(() => {
  const items = new Map(rows.value.map(row => [row.id, row]))
  if (props.modelValue && !items.has(props.modelValue)) items.set(props.modelValue, selected.value[props.modelValue] || { id: props.modelValue, name: props.label || `用户 #${props.modelValue}` })
  return [...items.values()]
})
async function search(keyword) {
  const current = ++generation; loading.value = true; error.value = false
  try { const data = await request.get('/system/assignees', { params: { keyword: keyword || undefined } }); if (current !== generation) return; rows.value = data || []; rows.value.forEach(row => { selected.value[row.id] = row }) }
  catch { if (current === generation) error.value = true }
  finally { if (current === generation) loading.value = false }
}
</script>
