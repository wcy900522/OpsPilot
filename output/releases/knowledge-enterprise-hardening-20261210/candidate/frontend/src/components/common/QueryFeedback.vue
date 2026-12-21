<template>
  <div class="query-feedback" :class="{ 'has-error': state.error }" :aria-busy="state.loading">
    <div v-if="state.error" class="query-feedback__error" role="alert">
      <el-icon><WarningFilled /></el-icon><span>{{ state.error }}</span>
      <el-button link type="primary" :disabled="state.loading" @click="state.retry()">重新读取</el-button>
    </div>
    <div class="query-feedback__meta" role="status">
      <span><i :class="{ busy:state.loading }" />{{ state.loading ? '正在读取' : state.error ? '数据不完整' : state.hasData ? '数据已读取' : '等待查询' }}</span>
      <time v-if="state.observedAt" :datetime="state.observedAt">{{ state.error ? '上次成功读取' : '读取' }} {{ formatTime(state.observedAt) }}</time>
    </div>
  </div>
</template>
<script setup>
import { WarningFilled } from '@element-plus/icons-vue'
import { formatTime } from '@/utils/format'
defineProps({ state: { type: Object, required: true } })
</script>
<style scoped>
.query-feedback{min-width:0;min-height:24px;color:var(--text-tertiary);font-size:12px}.query-feedback__meta{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;min-height:24px;font-variant-numeric:tabular-nums}.query-feedback__meta>span{display:flex;align-items:center;gap:7px}.query-feedback__meta i{width:5px;height:5px;border-radius:50%;background:var(--text-tertiary)}.query-feedback__meta i.busy{background:var(--color-primary)}.has-error .query-feedback__meta{color:var(--color-warning)}.query-feedback__error{display:flex;align-items:center;gap:10px;padding:12px 14px;margin-bottom:8px;border:1px solid color-mix(in srgb,var(--color-warning) 35%,var(--border-color));border-radius:var(--radius-card);background:color-mix(in srgb,var(--color-warning) 5%,var(--bg-container));color:var(--color-warning);font-size:13px;line-height:1.6}.query-feedback__error>span{flex:1;min-width:0}.query-feedback__error>.el-icon{flex-shrink:0}@media(max-width:640px){.query-feedback__error{flex-wrap:wrap}.query-feedback__meta{justify-content:flex-start}}
</style>
