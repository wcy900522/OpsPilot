<template>
  <p v-if="!identified" role="status">缺少对象 UID、集群或命名空间，无法确认关联事件。</p>
  <template v-else>
    <p>{{ kind }} / {{ resource.name }} · {{ resource.namespace || '集群级资源' }}</p>
    <el-alert v-if="error" :title="error" type="warning" :closable="false"><el-button @click="load">重新读取</el-button></el-alert>
    <el-table :data="rows" v-loading="loading" max-height="520" :empty-text="error ? '事件读取未完成' : loading ? '正在读取事件' : '未找到该对象的事件'">
      <el-table-column prop="type" label="类型" width="90" />
      <el-table-column prop="reason" label="原因" width="160" />
      <el-table-column prop="message" label="消息" min-width="300" show-overflow-tooltip />
      <el-table-column prop="event_time" label="时间" width="190" />
    </el-table>
    <el-button v-if="cursor && !error" :disabled="loading" @click="load">读取更多事件</el-button>
  </template>
</template>
<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { listResources } from '@/api/kubernetes'
const props=defineProps({clusterId:Number,kind:String,resource:Object,namespaced:Boolean})
const identified=computed(()=>!!(props.clusterId && props.kind && props.resource?.name && props.resource.uid && (!props.namespaced || props.resource.namespace)))
const rows=ref([]),cursor=ref(''),loading=ref(false),error=ref('')
let version=0
async function load(){
  if(!identified.value || loading.value)return
  const current=version, {uid,namespace}=props.resource
  loading.value=true;error.value=''
  try {
    const data=await listResources(props.clusterId,'events',{namespace:namespace || undefined,field_selector:`involvedObject.uid=${uid}`,limit:200,continue_token:cursor.value || undefined})
    if(current!==version)return
    if(!Array.isArray(data?.items))throw Error('Invalid event list')
    rows.value.push(...data.items.filter(item=>item.regarding_uid===uid && item.regarding_kind===props.kind && item.regarding_name===props.resource.name && (!props.namespaced || item.namespace===namespace)))
    cursor.value=data.continue_token || ''
  } catch(cause){
    if(current!==version)return
    if(cause?.response?.status===403){rows.value=[];cursor.value='';error.value='当前账号无权读取此对象的事件。'}
    else if(cause?.response?.status===410){rows.value=[];cursor.value='';error.value='事件分页已过期，请从头读取。'}
    else error.value='事件读取失败，当前结果可能不完整。'
  } finally {if(current===version)loading.value=false}
}
watch(()=>[props.clusterId,props.namespaced,props.kind,props.resource?.namespace,props.resource?.name,props.resource?.uid],()=>{
  version++;rows.value=[];cursor.value='';error.value='';loading.value=false;void load()
},{immediate:true,flush:'sync'})
onBeforeUnmount(()=>{version++})
</script>
