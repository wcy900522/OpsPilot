<template>
  <DashboardPanel class="health-panel" title="接入服务状态" description="连接健康与业务任务结果分别判断">
    <template #meta>{{ healthyCount }} / {{ services.length }} 有效健康</template>
    <div v-if="failed" class="health-notice" role="status">服务快照读取失败，以下保留上次结果供参考。</div>
    <div v-if="!services.length" class="health-notice">暂无服务快照，请刷新或检查服务接入配置。</div>
    <details v-for="service in services" :key="service.key" class="service-row">
      <summary><i :class="status(service)" /><strong>{{ service.name }}</strong><span>{{ label(status(service)) }}</span></summary>
      <div class="service-detail">
        <p>{{ service.detail }}</p>
        <p v-if="service.error" class="check-warning">{{ service.error }}</p>
        <div v-for="check in service.checks || []" :key="check.key" class="service-check">
          <strong>{{ check.label }} · {{ checkLabel(check.status) }}</strong>
          <p>{{ check.detail }}</p><small v-if="check.observed_at">最近触发：{{ formatTime(check.observed_at) }}</small>
        </div>
        <p>观测：{{ formatTime(service.observed_at) }}<br>有效至：{{ formatTime(service.expires_at) }}<br>来源：{{ service.source || '未知' }}<template v-if="service.latency_ms != null"> · {{ service.latency_ms }}ms</template></p><p>{{ boundaries[service.key] || '仅表示接入服务的连接状态。' }}</p><el-button link type="primary" @click="$emit('service-click',service)">进入相关工作台 →</el-button>
      </div>
    </details>
    <p class="health-footnote">展开查看检查时间与含义。过期快照不计为健康。</p>
  </DashboardPanel>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { serviceSnapshotStatus } from '@/utils/dashboard-state'
import { useUiPreferences } from '@/composables/useUiPreferences'
const {now} = useUiPreferences()
import DashboardPanel from './DashboardPanel.vue'
import { formatTime } from '@/utils/format'
import type { DashboardService } from '@/types/dashboard'
const props = defineProps<{services:DashboardService[];failed?:boolean}>()
defineEmits(['service-click'])
const status = (item: DashboardService) => serviceSnapshotStatus(item, now.value, props.failed)
const healthyCount = computed(() => props.services.filter(item => status(item) === 'healthy').length)
const label = (key:string) => ({healthy:'健康',degraded:'降级',unavailable:'不可用',unconfigured:'未配置',unknown:'未知',stale:'已过期'}[key] || key)
const checkLabel = (key:string) => ({healthy:'已就绪',degraded:'不完整',unavailable:'失败',unconfigured:'待配置',blocked:'已跳过',unknown:'待核对'}[key] || key)
const boundaries = {cloud_sync:'连接检查不代表所有同步任务均成功。',monitoring:'数据源健康不代表业务没有告警。',kubernetes:'集群 API 可访问不代表所有工作负载健康。',delivery:'交付平台连接健康可以与发布任务失败同时出现。',automation:'调度服务健康不代表每次执行均成功。',finops:'配置、计划触发和任务执行结果分别核对；已入队不代表执行成功。'}
</script>
<style scoped>
.service-check{padding:10px 12px;border-left:2px solid var(--divider);background:var(--surface-hover)}.service-check strong{font-weight:550}.service-check p{margin-top:5px}.service-check small{color:var(--text-tertiary)}.check-warning{color:var(--color-warning);overflow-wrap:anywhere}
.service-row{border-bottom:1px solid var(--divider)}.service-row summary{display:flex;align-items:center;gap:12px;padding:18px;cursor:pointer;list-style:none;font-size:14px}.service-row summary::-webkit-details-marker{display:none}.service-row summary:hover{background:var(--surface-hover)}summary strong{font-weight:550}summary>span{margin-left:auto;color:var(--text-secondary);font-size:13px}summary::after{content:'＋';color:var(--text-secondary)}details[open] summary::after{content:'−'}summary>i{width:8px;height:8px;border-radius:50%;background:var(--text-tertiary)}summary>i.healthy{background:var(--color-success);box-shadow:0 0 9px #45dfb144}summary>i.degraded,summary>i.stale{background:var(--color-warning)}summary>i.unavailable{background:var(--color-danger)}.service-detail{padding:0 18px 16px 38px;display:grid;gap:10px;font-size:13px;color:var(--text-secondary);line-height:1.7}.service-detail .el-button{justify-self:start}.health-notice,.health-footnote{padding:14px 18px;font-size:12px;color:var(--text-secondary);line-height:1.6}.health-notice{color:var(--color-warning)}
</style>
