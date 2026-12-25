<template>
  <div class="ui-workbench">
    <PageHeader title="业务系统" description="在业务系统下管理应用，确认资源归属后可按系统查看成本、设置预算。" icon="Management"><template #actions><el-button v-if="can('finops:governance_manage')" type="primary" @click="open()">新增业务系统</el-button></template></PageHeader>
    <QueryFeedback :state="state" />
    <SetupGuide v-if="!rows.length && !state.loading && !state.error" title="先建立业务归属" :steps="['创建业务系统并维护负责人、部门与成本中心。','应用关联业务系统，首次创建时补全未填写的归属字段。','在应用中确认资源归属，再查看系统成本或按需设置预算。']"/>
    <DataTableCard><ListFilterBar><el-input class="list-filter-search" v-model="keyword" placeholder="搜索名称或编码" clearable @keyup.enter="load" @clear="load"/><template #actions>
      <el-button @click="load">搜索</el-button>
    </template></ListFilterBar>
    <el-table class="list-data-table" :data="rows" v-loading="state.loading"><el-table-column v-bind="listColumns.name" prop="name" label="名称"/><el-table-column v-bind="listColumns.key" prop="code" label="编码"/><el-table-column prop="department" label="部门" min-width="130"/><el-table-column prop="business_line" label="业务线" min-width="130"/><el-table-column prop="cost_center_code" label="成本中心" min-width="140"/><el-table-column v-bind="listColumns.person" prop="owner_name" label="负责人"/><el-table-column prop="criticality" label="重要级别" width="100"/><el-table-column v-bind="listColumns.status" label="状态"><template #default="{row}"><StatusTag :status="row.status"/></template></el-table-column><el-table-column v-bind="listColumns.actionWide" fixed="right" label="操作"><template #default="{row}"><TableActions :max="2" :actions="[
        { label: '应用', onClick: () => router.push(systemApplications(row.id)) },
        { label: '成本', show: can('finops:cost_read'), onClick: () => router.push(systemCosts(row.id)) },
        { label: '编辑', show: can('finops:governance_manage'), onClick: () => open(row) },
        { label: '新增预算', show: can('finops:governance_manage') && can('finops:budget_manage'), onClick: () => router.push(systemBudget(row.id)) },
      ]" /></template></el-table-column><template #empty><ListEmptyState :error="state.error" :loading="state.loading" title="暂无业务系统" @retry="load"/></template></el-table></DataTableCard>
    <el-dialog v-model="visible" :title="id?'编辑业务系统':'新增业务系统'" width="min(640px,94vw)" :close-on-click-modal="!busy" :show-close="!busy">
      <el-form label-width="100px"><el-form-item label="名称" required><el-input v-model="form.name" maxlength="128"/></el-form-item><el-form-item label="编码" required><el-input v-model="form.code" :disabled="!!id" maxlength="128"/></el-form-item><el-form-item label="部门"><el-input v-model="form.department" maxlength="128"/></el-form-item><el-form-item label="业务线"><el-input v-model="form.business_line" maxlength="128"/></el-form-item><el-form-item label="成本中心"><el-input v-model="form.cost_center_code" maxlength="128"/></el-form-item><el-form-item label="负责人"><UserPicker v-model="form.owner_id" :label="ownerLabel"/></el-form-item><el-form-item label="重要级别"><el-select v-model="form.criticality"><el-option v-for="value in ['low','standard','high','critical']" :key="value" :value="value" :label="value"/></el-select></el-form-item><el-form-item v-if="id" label="状态"><el-select v-model="form.status"><el-option v-for="value in ['active','inactive','archived']" :key="value" :value="value" :label="value"/></el-select></el-form-item><el-form-item label="说明"><el-input v-model="form.description" type="textarea" maxlength="2000"/></el-form-item></el-form>
      <template #footer><el-button :disabled="!!busy" @click="visible=false">取消</el-button><el-button :loading="!!busy" type="primary" @click="save">保存</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
import { useRouter } from 'vue-router'
import { systemApplications, systemCosts, systemBudget } from '@/utils/business-links'
const router = useRouter()
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listBusinessSystems, createBusinessSystem, updateBusinessSystem } from '@/api/finops'
import { usePageQuery } from '@/composables/usePageQuery'
import { useBusyAction } from '@/composables/useBusyAction'
import { usePermission } from '@/composables/usePermission'
import PageHeader from '@/components/common/PageHeader.vue'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import SetupGuide from '@/components/common/SetupGuide.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import UserPicker from '@/components/common/UserPicker.vue'
const {can}=usePermission(),state=usePageQuery(),actions=useBusyAction(),{busy}=actions
const keyword=ref(''),rows=ref([]),visible=ref(false),id=ref(null),ownerLabel=ref('')
const defaults=()=>({name:'',code:'',department:'',business_line:'',cost_center_code:'',owner_id:null,criticality:'standard',description:'',status:'active'})
const form=reactive(defaults())
function open(row){id.value=row?.id||null;ownerLabel.value=row?.owner_name||'';Object.assign(form,defaults(),Object.fromEntries(Object.keys(defaults()).map(key=>[key,row?.[key]??defaults()[key]])));visible.value=true}
async function load(){return state.run('load',async current=>{const data=await listBusinessSystems({keyword:keyword.value||undefined});if(current())rows.value=data||[]})}
async function save(){if(!form.name.trim()||!form.code.trim())return ElMessage.warning('请填写名称和编码');if(!/^[A-Za-z0-9_.-]+$/.test(form.code))return ElMessage.warning('编码只能包含字母、数字、下划线、点或短横线');return actions.run('save',async()=>{const {code,status,...data}=form;const payload={...data,name:data.name.trim()};if(id.value)await updateBusinessSystem(id.value,{...payload,status});else await createBusinessSystem({...payload,code:code.trim()});visible.value=false;ElMessage.success('业务系统已保存');load()})}
onMounted(load)
</script>
<style scoped></style>
