<template>
  <el-select :model-value="modelValue" multiple filterable remote :remote-method="search" :loading="loading" style="width:100%" placeholder="搜索已授权主机名称或实例 ID" @update:model-value="$emit('update:modelValue', $event)" @visible-change="value => value && search('')">
    <el-option v-for="row in options" :key="`${row.id}:${row.name || ''}`" :value="row.id" :label="row.name ? `${row.name} · ${row.instance_id}` : `资源 #${row.id}（待核对访问权限）`" />
  </el-select>
  <p v-if="error" role="alert" class="picker-note">主机加载失败，可重新展开或搜索重试。</p>
  <p v-else class="picker-note">仅列出有查看权限的主机；执行时会再次校验执行授权。</p>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { listTargets } from '@/api/automation'
const props = defineProps({ modelValue: { type: Array, default: () => [] } })
defineEmits(['update:modelValue'])
const rows = ref([]), cache = ref({}), loading = ref(false), error = ref(false)
let generation = 0
const options = computed(() => [...new Set([...props.modelValue, ...rows.value.map(row => row.id)])].map(id => cache.value[id] || { id }))
async function search(keyword) {
  const current = ++generation; loading.value = true; error.value = false
  try { const data = await listTargets({ keyword: keyword || undefined, page_size: 50 }); if (current !== generation) return; rows.value = data?.items || []; rows.value.forEach(row => { cache.value[row.id] = row }) }
  catch { if (current === generation) error.value = true }
  finally { if (current === generation) loading.value = false }
}
watch(() => [...props.modelValue], async ids => {
  const missing = ids.filter(id => !cache.value[id])
  try { for (let start = 0; start < missing.length; start += 200) { const data = await listTargets({ selected_ids: missing.slice(start, start + 200).join(','), page_size: 200 }); (data?.items || []).forEach(row => { cache.value[row.id] = row }) } }
  catch { error.value = true }
}, { immediate: true })
</script>
<style scoped>.picker-note{font-size:12px;color:var(--text-tertiary);line-height:1.6;margin:6px 0 0}</style>
