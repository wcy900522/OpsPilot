<template>
  <el-drawer :model-value="modelValue" :title="title" size="min(720px, 100vw)" @update:model-value="$emit('update:modelValue', $event)">
    <el-skeleton v-if="resource.loading" :rows="8" animated />
    <QueryFeedback v-else-if="resource.error" :state="resource" />
    <template v-else-if="resource.data">
      <div class="release-heading"><strong>{{ resource.data.version || resource.data.build_number || `#${releaseId}` }}</strong><StatusTag :status="resource.data.status || 'unknown'" /></div>
      <dl class="release-fields">
        <div v-for="field in fields" :key="field.label"><dt>{{ field.label }}</dt><dd>{{ field.value ?? '—' }}</dd></div>
        <div><dt>审批状态</dt><dd><StatusTag :status="resource.data.approval_status || 'unknown'" /></dd></div>
      </dl>
      <section v-if="resource.data.release_notes" class="release-section"><h3>发布说明</h3><p>{{ resource.data.release_notes }}</p></section>
      <section v-if="resource.data.error_message" class="release-section"><h3>失败原因</h3><p>{{ resource.data.error_message }}</p></section>
      <section class="release-section"><h3>关联构建</h3>
        <template v-if="resource.data.build_id && resource.data.pipeline_id">
          <el-button v-if="!logs.loading && !logs.hasData && !logs.error" @click="logs.load(resource.data.pipeline_id, resource.data.build_id)">读取构建 #{{ resource.data.build_number }} 日志</el-button>
          <el-skeleton v-if="logs.loading" :rows="3" /><QueryFeedback v-else-if="logs.error" :state="logs" /><BuildLogReader v-else-if="logs.hasData" :text="logs.data?.log || ''" />
        </template><p v-else>没有匹配的本地构建记录</p>
      </section>
      <section class="release-section"><h3>审批流</h3>
        <el-timeline v-if="resource.data.approval_flow?.steps?.length">
          <el-timeline-item v-for="step in resource.data.approval_flow.steps" :key="step.index" :timestamp="step.decided_at ? formatTime(step.decided_at) : '尚未决策'">
            <div class="step-heading"><strong>{{ step.index }}. {{ step.name }}</strong><StatusTag :status="step.status || 'unknown'" /></div>
            <p>{{ step.role || '—' }} / {{ step.approver || '—' }}</p><p v-if="step.comment">{{ step.comment }}</p>
          </el-timeline-item>
        </el-timeline><p v-else>暂无审批步骤配置</p>
      </section>
      <section class="release-section"><h3>操作历史</h3>
        <el-timeline v-if="resource.data.history?.length">
          <el-timeline-item v-for="item in resource.data.history" :key="item.id" :timestamp="formatTime(item.created_at)">
            <div class="step-heading"><strong>{{ actionLabel(item.action) }}</strong><StatusTag v-if="item.status" :status="item.status" /></div><p>{{ item.message || '无附加说明' }}</p>
          </el-timeline-item>
        </el-timeline><p v-else>暂无操作历史</p>
      </section>
    </template>
    <template #footer><el-button @click="$emit('update:modelValue', false)">关闭详情</el-button></template>
  </el-drawer>
</template>
<script setup>
import { computed, watch } from 'vue'
import StatusTag from '@/components/common/StatusTag.vue'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import { useAsyncResource } from '@/composables/useAsyncResource'
import { getRelease, getBuildLogs } from '@/api/cicd'
import BuildLogReader from './BuildLogReader.vue'
import { formatTime } from '@/utils/format'
const props = defineProps({ modelValue: Boolean, releaseId: { type: Number, default: null }, title: { type: String, default: '发布详情' } })
defineEmits(['update:modelValue'])
const resource = useAsyncResource(getRelease)
const logs = useAsyncResource(getBuildLogs)
watch(() => [props.modelValue, props.releaseId], ([open, id]) => { logs.clear(); if (open && id != null) void resource.load(id); else resource.clear() }, { immediate: true })
const fields = computed(() => {
  const d = resource.data || {}
  return [
    { label: '应用', value: d.application_name || d.application_id }, { label: '环境', value: d.environment_name || d.environment_id },
    { label: '流水线', value: d.pipeline_name }, { label: '分支', value: d.branch }, { label: '构建号', value: d.build_number },
    { label: '耗时', value: d.duration_seconds == null ? '—' : `${d.duration_seconds} s` }, { label: '发布人', value: d.creator_name },
    { label: '创建时间', value: d.created_at ? formatTime(d.created_at) : '—' },
    ...(d.config?.source_release_id ? [{ label: '回滚来源', value: d.config.source_release_id }, { label: '回滚目标', value: d.config.target_release_id }] : []),
  ].map(f => ({ ...f, value: f.value === '' ? '—' : f.value }))
})
const actionLabel = action => ({ create: '创建发布', approve: '批准', reject: '拒绝', execute: '执行发布', rollback: '提交回滚', update: '更新发布' }[action] || action)
</script>
<style scoped>
.release-heading,.step-heading{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}.release-heading{padding-bottom:18px;border-bottom:1px solid var(--border-color)}.release-heading>strong{font:600 20px var(--font-mono);color:var(--text-primary);overflow-wrap:anywhere}.release-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));margin:0}.release-fields>div{padding:14px 12px 14px 0;border-bottom:1px solid var(--divider);min-width:0}.release-fields dt{color:var(--text-tertiary);font-size:12px;margin-bottom:8px}.release-fields dd{margin:0;color:var(--text-primary);font-size:14px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}.release-section{margin-top:24px}.release-section h3{margin:0 0 16px;color:var(--text-primary);font-size:14px}.release-section p{color:var(--text-secondary);font-size:13px;line-height:1.8;white-space:pre-wrap;overflow-wrap:anywhere}.step-heading{justify-content:flex-start;font-size:13px}@media(max-width:480px){.release-fields{grid-template-columns:minmax(0,1fr)}}
</style>
