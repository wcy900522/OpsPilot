<template>
  <DashboardPanel title="任务完成情况" description="与运行活动使用同一结束时间窗口">
    <div class="task-outcomes" v-if="activity && !failed && Date.parse(activity.expires_at) > now">
      <p v-if="activity.completeness !== 'complete'" class="outcome-notice" role="status">数据不完整，以下仅展示已分类的任务。</p>
      <p v-else-if="activity.success + activity.failed === 0" role="status">当前窗口暂无已完成任务</p>
      <div v-for="item in outcomes" :key="item.label" class="outcome" :style="{'--bar-color':item.color}">
        <div><span>{{ item.label }}</span><strong>{{ item.value }}</strong></div><div class="bar-track"><span :style="{width:`${max ? item.value / max * 100 : 0}%`}" /></div>
      </div>
      <p>相同数量刻度 · {{ activity.unclassified }} 项未分类<br>不包含取消与进行中的任务</p>
    </div>
    <div v-else class="outcome-empty" role="status">任务活动数据暂不可用或已过期</div>
  </DashboardPanel>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { useUiPreferences } from '@/composables/useUiPreferences'
const {now} = useUiPreferences()
import DashboardPanel from './DashboardPanel.vue'
import type { DashboardTaskActivity } from '@/types/dashboard'
const props = defineProps<{activity:DashboardTaskActivity|null;failed?:boolean}>()
const outcomes = computed(() => (props.activity?.series || []).map(item => ({label:item.label,value:item.points.reduce((sum,p) => sum+p.value,0),color:{success:'var(--chart-green)',info:'var(--chart-blue)',danger:'var(--chart-rose)'}[item.tone]})))
const max = computed(() => Math.max(...outcomes.value.map(item => item.value),0))
</script>
<style scoped>
.task-outcomes{display:grid;gap:22px;padding:24px 20px}.outcome>div:first-child{display:flex;justify-content:space-between;font-size:13px;color:var(--text-secondary);margin-bottom:9px}.outcome strong{font:600 18px var(--font-mono);color:var(--text-primary)}.bar-track{height:10px;background:var(--surface-hover);border-radius:2px}.bar-track span{display:block;height:100%;border-radius:2px;background:linear-gradient(90deg,color-mix(in srgb,var(--bar-color) 60%,transparent),var(--bar-color));transition:width 260ms ease}.task-outcomes p,.outcome-empty{font-size:12px;line-height:1.8;color:var(--text-secondary)}.outcome-empty{padding:60px 20px;text-align:center}
.task-outcomes .outcome-notice{color:var(--color-warning)}
</style>
