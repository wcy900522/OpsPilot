<template>
  <div class="list-empty" role="status" :aria-busy="loading">
    <el-icon aria-hidden="true" :class="{ 'has-error': !loading && error }">
      <Loading v-if="loading" class="is-loading" />
      <WarningFilled v-else-if="error" /><Search v-else-if="filtered" /><Document v-else />
    </el-icon>
    <strong>{{ loading ? '正在读取数据' : error ? '查询结果暂不可用' : filtered ? '没有匹配的结果' : title }}</strong>
    <p v-if="!loading && (error || filtered || description)">{{ error ? '数据读取失败，请稍后重试。' : filtered ? '请更改筛选条件，或清空筛选查看全部记录。' : description }}</p>
    <el-button v-if="!loading && (error || filtered)" type="primary" plain :icon="error ? Refresh : RefreshLeft" @click="error ? $emit('retry') : $emit('reset')">{{ error ? '重新读取' : '清空筛选' }}</el-button>
  </div>
</template>
<script setup>
import { Document, Loading, Refresh, RefreshLeft, Search, WarningFilled } from '@element-plus/icons-vue'
defineProps({ error: { type: String, default: '' }, loading: Boolean, filtered: Boolean, title: { type: String, default: '暂无记录' }, description: { type: String, default: '有新的记录后会显示在这里。' } })
defineEmits(['retry', 'reset'])
</script>
<style scoped>
.list-empty {
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 6px;
  min-height: 144px;
  padding: 20px 12px;
  text-align: center;
  line-height: 1.55;
  white-space: normal;
  overflow-wrap: anywhere;
}
.list-empty > .el-icon.has-error { color: var(--color-warning); }
.list-empty strong { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.list-empty p { margin: 0; max-width: 42ch; color: var(--text-tertiary); font-size: 13px; }
.list-empty .el-button { margin: 6px 0 0; }
</style>
