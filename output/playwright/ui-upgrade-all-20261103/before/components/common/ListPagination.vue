<template>
  <div class="list-pagination">
    <el-pagination :current-page="page" :page-size="pageSize" :page-sizes="[20,50,100,200]" :total="total || 0" :disabled="disabled" :pager-count="compact ? 5 : 7" :small="compact" :layout="compact ? 'prev, pager, next' : 'sizes, prev, pager, next'" background @current-change="$emit('page-change',$event)" @size-change="$emit('size-change',$event)" />
  </div>
</template>
<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
defineProps({ page: { type: Number, default: 1 }, pageSize: { type: Number, default: 20 }, total: { type: Number, default: 0 }, disabled: Boolean })
defineEmits(['page-change', 'size-change'])
const media = window.matchMedia('(max-width: 760px)')
const compact = ref(media.matches)
const onChange = event => { compact.value = event.matches }
onMounted(() => media.addEventListener('change',onChange))
onBeforeUnmount(() => media.removeEventListener('change',onChange))
</script>
<style scoped>
.list-pagination{display:flex;justify-content:flex-end;flex:1;min-width:0}.list-pagination :deep(.el-pagination){margin:0;padding:0;max-width:100%}@media(max-width:760px){.list-pagination{justify-content:center;width:100%}.list-pagination :deep(.el-pagination){gap:4px}}
</style>
