<template>
  <el-drawer :model-value="modelValue" title="资源类型与采集范围" size="min(1040px, 100vw)" @update:model-value="$emit('update:modelValue', $event)">
    <DataTableCard class="catalog-workbench">
      <p class="catalog-help">默认展示当前可见库存中有资源的类型，可切换全部类型查看采集范围和状态。</p>
      <ListFilterBar>
        <el-input class="list-filter-search" v-model="keyword" clearable placeholder="搜索服务 / 资源类型" aria-label="搜索资源类型目录" @keyup.enter="search" />
        <el-select v-model="cloud" clearable placeholder="全部云厂商" aria-label="目录云厂商" @change="search"><el-option v-for="item in cloudTypes" :key="item.value" :label="item.label" :value="item.value" /></el-select>
        <el-select v-model="status" clearable placeholder="全部采集状态" aria-label="目录采集状态" @change="search"><el-option v-for="(name,key) in statuses" :key="key" :label="name" :value="key" /></el-select>
        <el-select v-model="onlyWithResources" aria-label="类型资源范围" @change="search">
          <el-option label="仅有资源的类型" :value="true" />
          <el-option label="全部类型" :value="false" />
        </el-select>
        <template #actions>
          <el-button type="primary" :loading="loading" @click="search">查询</el-button>
        </template>
      </ListFilterBar>
      <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
      <el-table class="list-data-table" v-loading="loading" :data="rows" max-height="560" :row-key="row => `${row.account_id}:${row.native_type}`" :empty-text="onlyWithResources ? '暂无有资源的类型，请同步账号或切换全部类型' : '尚无类型扫描结果，请先完成云账号同步'">
        <el-table-column v-bind="listColumns.name" prop="label" label="服务 / 资源类型" />
        <el-table-column prop="native_type" label="厂商原始类型" min-width="210" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.location" prop="account_name" label="云账号" />
        <el-table-column v-bind="listColumns.status" label="采集状态"><template #default="{row}"><el-tag effect="plain" :type="stateTone(row.status)">{{ statuses[row.status] || row.status }}</el-tag></template></el-table-column>
        <el-table-column label="当前库存" width="95"><template #default="{row}">{{ row.inventory_count ?? '—' }}</template></el-table-column>
        <el-table-column label="说明" min-width="250" show-overflow-tooltip><template #default="{row}">{{ row.message }}</template></el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{row}"><TableActions v-if="row.source !== 'official_sdk_service_catalog'"><el-button link type="primary" @click="$emit('select',row)">查看资源</el-button></TableActions><span v-else class="catalog-muted">服务目录</span></template></el-table-column>
      </el-table>
      <template #footer>
        <span>共 {{ total }} 项类型与服务</span>
        <ListPagination v-model:page="page" :page-size="50" :total="total" @page-change="load" :show-sizes="false" />
      </template>
    </DataTableCard>
  </el-drawer>
</template>
<script setup>
import TableActions from '@/components/common/TableActions.vue'
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListPagination from '@/components/common/ListPagination.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ref,watch } from 'vue'
import { fetchTypeCatalog } from '@/api/resources'
const props=defineProps({modelValue:Boolean,cloudTypes:{type:Array,default:()=>[]},initialCloud:{type:String,default:''}})
defineEmits(['update:modelValue','select'])
const onlyWithResources = ref(true)
const rows=ref([]),total=ref(0),page=ref(1),keyword=ref(''),cloud=ref(''),status=ref(''),loading=ref(false),error=ref('')
const statuses={observed:'已发现资源',empty:'已查询·无资源',not_observed:'本次未发现',catalog_only:'仅类型目录',not_enabled:'服务未开通',access_denied:'权限不足',unavailable:'接口不可用',partial:'部分范围已采集',not_scanned:'范围未扫描',not_integrated:'尚未接入'}
const stateTone=s=>s==='observed'?'success':['access_denied','unavailable'].includes(s)?'danger':['partial','not_enabled'].includes(s)?'warning':'info'
let version=0
async function load(){const current=++version;loading.value=true;error.value='';rows.value=[];try{const result=await fetchTypeCatalog({only_with_resources:onlyWithResources.value,page:page.value,page_size:50,keyword:keyword.value||undefined,cloud_type:cloud.value||undefined,status:status.value||undefined});if(current===version){rows.value=result.items||[];total.value=result.total||0}}catch{if(current===version){total.value=0;error.value='资源类型目录读取失败，请重试。'}}finally{if(current===version)loading.value=false}}
function search(){page.value=1;void load()}
watch(()=>props.modelValue,visible=>{if(visible){cloud.value=props.initialCloud;search()}else{version++;loading.value=false}})
</script>
<style scoped>
.catalog-workbench{display:grid;gap:16px;min-width:0}.catalog-help{font-size:13px;line-height:1.8;color:var(--text-secondary);margin:0}.catalog-muted{font-size:12px;color:var(--text-tertiary)}
</style>
