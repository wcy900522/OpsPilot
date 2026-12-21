<template>
  <div class="list-empty" role="status">
    <el-icon :class="{ 'has-error': error }"><WarningFilled v-if="error" /><Search v-else-if="filtered" /><Document v-else /></el-icon>
    <strong>{{ loading ? '正在读取数据' : error ? '查询结果暂不可用' : filtered ? '没有匹配的结果' : title }}</strong>
    <p>{{ loading ? '请稍候，正在获取当前查询结果。' : error ? '读取失败不会按零条记录展示，请重新读取。' : filtered ? '调整筛选条件后重试，或清空筛选查看全部数据。' : description }}</p>
    <el-button v-if="!loading && (error || filtered)" @click="error ? $emit('retry') : $emit('reset')">{{ error ? '重新读取' : '清空筛选' }}</el-button>
  </div>
</template>
<script setup>
import { Document, Search, WarningFilled } from '@element-plus/icons-vue'
defineProps({ error: { type: String, default: '' }, loading: Boolean, filtered: Boolean, title: { type: String, default: '暂无记录' }, description: { type: String, default: '有新的记录后会显示在这里。' } })
defineEmits(['retry', 'reset'])
</script>
<style scoped>
.list-empty{display:grid;justify-items:center;align-content:center;gap:12px;min-height:260px;padding:24px 20px;text-align:center;line-height:1.6;white-space:normal}.list-empty>.el-icon{font-size:26px;color:var(--color-primary-light)}.list-empty>.el-icon.has-error{color:var(--color-warning)}.list-empty strong{font-size:14px;font-weight:600;color:var(--text-primary)}.list-empty p{max-width:42ch;color:var(--text-secondary);font-size:13px}.list-empty .el-button{margin:0}
</style>
