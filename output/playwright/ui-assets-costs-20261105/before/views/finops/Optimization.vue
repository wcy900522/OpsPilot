<template>
  <div class="page-container optimization-page">
    <PageHeader title="优化闭环" icon="CircleCheck" accent="#37d39a">
      <template #subtitle>按负责人、截止时间和变更证据推进审批、执行与账单收益验证</template>
      <template #actions><el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button><el-button type="primary" :icon="MagicStick" :loading="generating" @click="generate">生成建议</el-button></template>
    </PageHeader>
    <section class="workflow-strip">
      <button v-for="item in statusSummary" :key="item.status" type="button" :class="{active:filter===item.status}" @click="filter=item.status"><span>{{item.label}}</span><strong>{{item.count}}</strong></button>
    </section>
    <el-table v-loading="loading" :data="visibleRows" stripe height="560">
      <el-table-column prop="title" label="建议" min-width="260" />
      <el-table-column prop="risk_level" label="风险" width="90" />
      <el-table-column label="预估月节省" width="140" align="right"><template #default="{row}">{{money(row.estimated_monthly_saving,row.currency)}}</template></el-table-column>
      <el-table-column label="实际节省" width="130" align="right"><template #default="{row}">{{row.verified_saving==null?'—':money(row.verified_saving,row.currency)}}</template></el-table-column>
      <el-table-column prop="assignee_id" label="负责人" width="100"><template #default="{row}">{{row.assignee_id?`用户 ${row.assignee_id}`:'待分配'}}</template></el-table-column>
      <el-table-column label="截止时间" width="170"><template #default="{row}"><span :class="{overdue:isOverdue(row)}">{{formatTime(row.due_at)}}</span></template></el-table-column>
      <el-table-column label="状态" width="110"><template #default="{row}"><el-tag :type="statusType(row.status)">{{statusLabel(row.status)}}</el-tag></template></el-table-column>
      <el-table-column label="操作" width="270" fixed="right"><template #default="{row}"><el-button v-if="row.status==='open'" text type="primary" @click="openApprove(row)">审批</el-button><template v-if="row.status==='approved'"><el-button text type="warning" @click="openExecute(row)">登记执行</el-button><el-button v-if="canAutoExecute(row)" text type="success" :loading="acting" @click="autoExecute(row)">自动执行</el-button></template><template v-if="row.status==='executed'"><el-button text type="success" @click="openVerify(row)">验证收益</el-button><el-button v-if="isAutoExecuted(row)" text type="danger" :loading="acting" @click="rollback(row)">回滚</el-button></template></template></el-table-column>
      <template #empty><el-empty description="当前状态下没有优化建议" /></template>
    </el-table>

    <el-dialog v-model="actionDialog" :title="dialogTitle" width="540px" destroy-on-close>
      <el-form :model="actionForm" label-width="100px">
        <template v-if="action==='approve'"><el-form-item label="负责人"><el-input-number v-model="actionForm.assignee_id" :min="1" /></el-form-item><el-form-item label="截止时间"><el-date-picker v-model="actionForm.due_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" /></el-form-item></template>
        <template v-if="action==='execute'"><el-form-item label="变更单号" required><el-input v-model="actionForm.execution_reference" maxlength="255" /></el-form-item><el-form-item label="回滚计划" required><el-input v-model="actionForm.rollback_plan" type="textarea" :rows="4" maxlength="4000" /></el-form-item></template>
        <template v-if="action==='verify'"><el-form-item label="实际月节省"><el-input-number v-model="actionForm.verified_saving" :min="0" :precision="2" /><div class="field-note">留空时使用执行前后账单自动计算</div></el-form-item></template>
        <el-form-item label="说明"><el-input v-model="actionForm.note" type="textarea" :rows="3" maxlength="2000" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="actionDialog=false">取消</el-button><el-button type="primary" :loading="acting" @click="submitAction">确认</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { MagicStick, Refresh } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import { approveRecommendation, autoExecuteRecommendation, executeRecommendation, generateRecommendations, listRecommendations, rollbackRecommendation, verifyRecommendationSavings } from '@/api/finops'
import { formatTime } from '@/utils/format'
const loading=ref(false),generating=ref(false),acting=ref(false),rows=ref([]),filter=ref('all'),actionDialog=ref(false),action=ref(''),current=ref(null)
const actionForm=reactive({assignee_id:null,due_at:null,execution_reference:'',rollback_plan:'',verified_saving:null,note:''})
const labels={open:'待审批',approved:'已审批',executed:'已执行',verified:'已验证',rolled_back:'已回滚'}
const statusSummary=computed(()=>[{status:'all',label:'全部',count:rows.value.length},...Object.entries(labels).map(([status,label])=>({status,label,count:rows.value.filter(row=>row.status===status).length}))])
const visibleRows=computed(()=>filter.value==='all'?rows.value:rows.value.filter(row=>row.status===filter.value))
const dialogTitle=computed(()=>({approve:'审批优化建议',execute:'登记变更执行',verify:'验证账单收益'}[action.value]||''))
const money=(v,c='CNY')=>`${c==='CNY'?'¥':`${c} `}${Number(v||0).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})}`
const statusLabel=value=>labels[value]||value,statusType=value=>({open:'warning',approved:'primary',executed:'success',verified:'success',rolled_back:'info'}[value]||'info')
const isOverdue=row=>row.due_at&&new Date(row.due_at)<new Date()&&!['verified'].includes(row.status)
async function load(){loading.value=true;try{rows.value=await listRecommendations()}finally{loading.value=false}}
async function generate(){generating.value=true;try{const result=await generateRecommendations();ElMessage.success(result.created?'建议生成任务已入队':'建议生成任务正在执行')}finally{generating.value=false}}
const canAutoExecute=row=>row.risk_level==='low'&&row.recommendation_type==='nonprod_night_running'
const isAutoExecuted=row=>String(row.execution_reference||'').startsWith('AUTO:CLOUD-TASK:')
async function autoExecute(row){await ElMessageBox.confirm('将通过云厂商 API 停止该非生产实例，确认继续？','自动执行低风险优化',{type:'warning'});acting.value=true;try{await autoExecuteRecommendation(row.id);await load();ElMessage.success('低风险优化已自动执行')}finally{acting.value=false}}
async function rollback(row){await ElMessageBox.confirm('将通过云厂商 API 重新启动该实例，确认回滚？','回滚自动优化',{type:'warning'});acting.value=true;try{await rollbackRecommendation(row.id);await load();ElMessage.success('自动优化已回滚')}finally{acting.value=false}}
function open(row,type){current.value=row;action.value=type;Object.assign(actionForm,{assignee_id:row.assignee_id,due_at:row.due_at,execution_reference:'',rollback_plan:'',verified_saving:null,note:''});actionDialog.value=true}
const openApprove=row=>open(row,'approve'),openExecute=row=>open(row,'execute'),openVerify=row=>open(row,'verify')
async function submitAction(){if(action.value==='execute'&&(!actionForm.execution_reference||!actionForm.rollback_plan))return ElMessage.warning('请填写变更单号和回滚计划');acting.value=true;try{const payload=Object.fromEntries(Object.entries(actionForm).filter(([,value])=>value!==null&&value!==''));if(action.value==='approve')await approveRecommendation(current.value.id,payload);if(action.value==='execute')await executeRecommendation(current.value.id,payload);if(action.value==='verify')await verifyRecommendationSavings(current.value.id,payload);actionDialog.value=false;await load();ElMessage.success('建议状态已更新')}finally{acting.value=false}}
onMounted(load)
</script>

<style scoped>
.optimization-page{display:flex;flex-direction:column;gap:14px}.workflow-strip{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));border-bottom:1px solid var(--border-color);background:var(--bg-card)}.workflow-strip button{min-height:76px;border:0;border-right:1px solid var(--border-color);background:transparent;color:var(--text-secondary);text-align:left;padding:13px 16px;cursor:pointer}.workflow-strip button:last-child{border-right:0}.workflow-strip button.active{box-shadow:inset 0 -2px var(--color-primary);color:var(--text-primary)}.workflow-strip span,.workflow-strip strong{display:block}.workflow-strip strong{margin-top:5px;font-size:22px;font-variant-numeric:tabular-nums}.overdue{color:var(--color-danger);font-weight:600}.field-note{width:100%;margin-top:4px;color:var(--text-tertiary);font-size:12px}@media(max-width:760px){.workflow-strip{grid-template-columns:repeat(2,1fr)}}
</style>
