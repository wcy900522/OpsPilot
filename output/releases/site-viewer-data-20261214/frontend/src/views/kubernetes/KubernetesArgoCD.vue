<template>
  <section class="argocd-page ui-workbench">
    <PageHeader title="ArgoCD" description="独立 ArgoCD Server 实时应用交付与审计" icon="Compass" accent="var(--color-primary)">
      <template #actions>
        <el-select v-if="servers.length" v-model="serverId" class="server-select" @change="loadActiveTab"><el-option v-for="item in servers" :key="item.id" :label="item.name" :value="item.id"><div class="server-option"><span>{{ item.name }}</span><small>{{ item.status }} · {{ item.version || 'unknown' }}</small></div></el-option></el-select>
        <el-button v-if="currentServer && canManage" :loading="testing" @click="testServer"><el-icon><Connection /></el-icon>连接测试</el-button>
        <el-button v-if="canManage" type="primary" @click="openServer()"><el-icon><Plus /></el-icon>新增 Server</el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <ListEmptyState v-if="pageQueryState.panel('loadServers').error && !servers.length" :error="pageQueryState.panel('loadServers').error" @retry="loadServers" />
    <div v-else-if="!servers.length && !loading" class="empty-server">
      <el-icon><Compass /></el-icon><h3>尚未配置 ArgoCD Server</h3>
      <p>配置连接地址后，查看应用健康、同步状态与部署历史。</p>
      <el-button v-if="canManage" type="primary" @click="openServer()">配置 ArgoCD Server</el-button>
    </div>

    <template v-else>
      <div v-if="currentServer" class="server-strip">
        <div><span>SERVER</span><strong>{{ currentServer.base_url }}</strong></div>
        <div><span>STATUS</span><strong :class="currentServer.status">{{ currentServer.status }}</strong></div>
        <div><span>VERSION</span><strong>{{ currentServer.version || '—' }}</strong></div>
        <div><span>CLUSTER</span><strong>{{ clusterName(currentServer.cluster_id) }}</strong></div>
        <div class="server-actions"><el-button v-if="canManage" text @click="openServer(currentServer)">编辑</el-button><el-button v-if="canManage" text type="danger" @click="removeServer">删除</el-button></div>
      </div>

      <el-tabs v-model="activeTab" class="argocd-tabs" @tab-change="loadActiveTab">
        <el-tab-pane label="Applications" name="applications">
          <ListFilterBar><el-input class="list-filter-search" v-model="keyword" clearable placeholder="搜索 Application / Project / Namespace" :prefix-icon="Search" /><el-select v-model="projectFilter" clearable placeholder="全部 Project"><el-option v-for="item in projectNames" :key="item" :label="item" :value="item" /></el-select><template #actions>
            <el-button :loading="loading" @click="loadApplications"><el-icon><Refresh /></el-icon>刷新</el-button>
          </template></ListFilterBar>
          <DataTableCard>
            <el-table class="list-data-table" :data="filteredApplications" v-loading="(loading) || pageQueryState.loading" stripe>
            <el-table-column v-bind="listColumns.name" prop="name" label="Application" fixed />
            <el-table-column prop="project" label="Project" width="140" />
            <el-table-column prop="destination_namespace" label="目标 Namespace" width="165" />
            <el-table-column prop="health_status" label="健康" width="110"><template #default="{ row }"><el-tag :type="healthTag(row.health_status)">{{ row.health_status }}</el-tag></template></el-table-column>
            <el-table-column prop="sync_status" label="同步" width="110"><template #default="{ row }"><el-tag :type="row.sync_status === 'Synced' ? 'success' : 'warning'">{{ row.sync_status }}</el-tag></template></el-table-column>
            <el-table-column prop="target_revision" label="目标版本" width="140" />
            <el-table-column prop="revision" label="当前 Revision" min-width="210" show-overflow-tooltip />
            <el-table-column prop="reconciled_at" label="最近协调" width="180"><template #default="{ row }">{{ formatTime(row.reconciled_at) }}</template></el-table-column>
            <el-table-column v-bind="listColumns.action" label="操作" fixed="right"><template #default="{ row }"><TableActions :actions="[
                { label: '详情', type: 'primary', onClick: () => openDetail(row) },
                { label: '刷新', show: canManage, onClick: () => refreshApp(row) },
                { label: '同步', type: 'success', show: canManage, onClick: () => openSync(row) },
                { label: '回滚', type: 'warning', show: canManage, onClick: () => openRollback(row) },
              ]" /></template></el-table-column>
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
          </DataTableCard>
        </el-tab-pane>

        <el-tab-pane label="Projects" name="projects"><DataTableCard>
          <el-table class="list-data-table" :data="projects" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column prop="metadata.name" label="Project" width="220" /><el-table-column prop="spec.description" label="描述" min-width="240" /><el-table-column label="源仓库" min-width="320"><template #default="{ row }">{{ (row.spec?.sourceRepos || []).join(', ') || '-' }}</template></el-table-column><el-table-column v-bind="listColumns.name" label="目标"><template #default="{ row }">{{ (row.spec?.destinations || []).map(x => `${x.namespace}@${x.server || x.name}`).join(', ') || '-' }}</template></el-table-column><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </DataTableCard></el-tab-pane>

        <el-tab-pane label="Repositories" name="repositories"><DataTableCard>
          <el-table class="list-data-table" :data="repositories" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column prop="repo" label="Repository" min-width="320" /><el-table-column v-bind="listColumns.name" prop="name" label="名称" /><el-table-column prop="type" label="类型" width="120" /><el-table-column prop="project" label="Project" width="150" /><el-table-column label="连接状态" min-width="220"><template #default="{ row }">{{ row.connectionState?.status || row.connectionState?.message || '-' }}</template></el-table-column><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </DataTableCard></el-tab-pane>

        <el-tab-pane label="操作审计" name="operations"><DataTableCard>
          <el-table class="list-data-table" :data="operations" v-loading="(loading) || pageQueryState.loading" stripe><el-table-column v-bind="listColumns.date" prop="started_at" label="开始时间"><template #default="{ row }">{{ formatTime(row.started_at) }}</template></el-table-column><el-table-column prop="application" label="Application" min-width="180" /><el-table-column prop="action" label="动作" width="100" /><el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{ row }"><el-tag :type="operationTag(row.status)">{{ row.status }}</el-tag></template></el-table-column><el-table-column prop="dry_run" label="Dry Run" width="90"><template #default="{ row }">{{ row.dry_run ? 'Yes' : 'No' }}</template></el-table-column><el-table-column v-bind="listColumns.name" prop="username" label="操作人" /><el-table-column prop="client_ip" label="来源IP" width="140" /><el-table-column prop="duration_ms" label="耗时" width="110"><template #default="{ row }">{{ row.duration_ms }} ms</template></el-table-column><el-table-column prop="error" label="错误" min-width="260" show-overflow-tooltip /><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </DataTableCard></el-tab-pane>
      </el-tabs>
    </template>

    <el-dialog v-model="serverVisible" :title="editingServerId ? '编辑 ArgoCD Server' : '新增 ArgoCD Server'" width="680px">
      <el-form :model="serverForm" label-width="105px"><el-form-item label="名称"><el-input v-model="serverForm.name" /></el-form-item><el-form-item label="Server URL"><el-input v-model="serverForm.base_url" placeholder="https://argocd.example.com" /></el-form-item><el-form-item label="API Token"><el-input v-model="serverForm.token" type="password" show-password :placeholder="editingServerId ? '留空表示不轮换' : 'ArgoCD API Token'" /></el-form-item><el-form-item label="关联集群"><el-select v-model="serverForm.cluster_id" clearable><el-option v-for="item in clusters" :key="item.id" :label="item.name" :value="item.id" /></el-select></el-form-item><el-form-item label="校验 TLS"><el-switch v-model="serverForm.verify_tls" /></el-form-item><el-form-item label="自定义 CA"><el-input v-model="serverForm.ca_cert" type="textarea" :rows="5" placeholder="可选 PEM CA" /></el-form-item></el-form>
      <template #footer><el-button @click="serverVisible = false">取消</el-button><el-button type="primary" :loading="savingServer" @click="saveServer">保存</el-button></template>
    </el-dialog>

    <el-drawer v-model="detailVisible" size="78%" :destroy-on-close="true"><QueryFeedback :state="pageQueryState.panel('openDetail')" /><template #header><div class="drawer-title"><div><span>ARGO APPLICATION</span><h3>{{ selected?.name }}</h3></div><div><el-tag :type="healthTag(detail?.summary?.health_status)">{{ detail?.summary?.health_status }}</el-tag><el-tag :type="detail?.summary?.sync_status === 'Synced' ? 'success' : 'warning'">{{ detail?.summary?.sync_status }}</el-tag></div></div></template><el-tabs><el-tab-pane label="基本信息"><pre>{{ jsonText(detail?.summary) }}</pre></el-tab-pane><el-tab-pane label="资源"><el-table :data="detail?.resources || []" stripe><el-table-column prop="kind" label="Kind" width="140" /><el-table-column prop="namespace" label="Namespace" width="150" /><el-table-column prop="name" label="Name" min-width="220" /><el-table-column prop="status" label="Status" width="120"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column><el-table-column prop="health.status" label="Health" width="120" /><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table></el-tab-pane><el-tab-pane label="History"><el-table :data="detail?.history || []" stripe><el-table-column prop="id" label="ID" width="90" /><el-table-column prop="revision" label="Revision" min-width="240" /><el-table-column prop="deployedAt" label="Deployed" width="190"><template #default="{ row }">{{ formatTime(row.deployedAt) }}</template></el-table-column><el-table-column prop="source.targetRevision" label="Target" width="150" /><template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table></el-tab-pane><el-tab-pane label="安全 JSON"><pre>{{ jsonText(detail?.application) }}</pre></el-tab-pane></el-tabs></el-drawer>

    <el-dialog v-model="syncVisible" title="同步 Application" width="520px"><el-form :model="syncForm" label-width="100px"><el-form-item label="Application"><strong>{{ selected?.name }}</strong></el-form-item><el-form-item label="Revision"><el-input v-model="syncForm.revision" placeholder="留空使用目标版本" /></el-form-item><el-form-item label="Prune"><el-switch v-model="syncForm.prune" /></el-form-item><el-form-item label="Dry Run"><el-switch v-model="syncForm.dry_run" /></el-form-item><el-form-item label="Strategy"><el-radio-group v-model="syncForm.strategy"><el-radio value="hook">Hook</el-radio><el-radio value="apply">Apply</el-radio></el-radio-group></el-form-item></el-form><template #footer><el-button @click="syncVisible=false">取消</el-button><el-button type="primary" :loading="operating" @click="submitSync">提交</el-button></template></el-dialog>

    <el-dialog v-model="rollbackVisible" title="回滚 Application" width="540px"><el-alert type="warning" :closable="false" title="回滚会直接改变目标集群资源，请确认选择的历史版本。" /><el-form label-width="100px" class="rollback-form"><el-form-item label="历史版本"><el-select v-model="rollbackHistoryId"><el-option v-for="item in detail?.history || []" :key="item.id" :label="`#${item.id} · ${item.revision}`" :value="item.id" /></el-select></el-form-item></el-form><template #footer><el-button @click="rollbackVisible=false">取消</el-button><el-button type="danger" :loading="operating" @click="submitRollback">确认回滚</el-button></template></el-dialog>
  </section>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import TableActions from '@/components/common/TableActions.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Compass, Connection, Plus, Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import * as api from '@/api/kubernetes'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()


const auth = useAuthStore()
const canManage = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:manage'))
const servers = ref<any[]>([]), clusters = ref<any[]>([]), serverId = ref<number|null>(null)
const applications = ref<any[]>([]), projects = ref<any[]>([]), repositories = ref<any[]>([]), operations = ref<any[]>([])
const activeTab = ref('applications'), loading = ref(false), testing = ref(false), keyword = ref(''), projectFilter = ref('')
const currentServer = computed(() => servers.value.find(item => item.id === serverId.value))
const projectNames = computed(() => [...new Set(applications.value.map(item => item.project).filter(Boolean))].sort())
const filteredApplications = computed(() => applications.value.filter(item => (!projectFilter.value || item.project === projectFilter.value) && (!keyword.value || [item.name,item.project,item.destination_namespace].some(value => String(value || '').toLowerCase().includes(keyword.value.toLowerCase())))))

const serverVisible = ref(false), savingServer = ref(false), editingServerId = ref<number|null>(null)
const serverForm = reactive<any>({ name:'', base_url:'', token:'', cluster_id:null, verify_tls:true, ca_cert:'' })
const detailVisible = ref(false), detail = ref<any>(null), selected = ref<any>(null)
const syncVisible = ref(false), rollbackVisible = ref(false), operating = ref(false), rollbackHistoryId = ref<number|null>(null)
const syncForm = reactive({ revision:'', prune:false, dry_run:true, strategy:'hook' })

async function loadServers() {
  return pageQueryState.run("loadServers", async (_isCurrentQuery) => {
servers.value=[];clusters.value=[]

 loading.value=true; try { const [s,c]:any = await Promise.all([api.listArgoCDServers(),api.listClusters()]);
 if (!_isCurrentQuery()) return;
 servers.value=s.items||[]; clusters.value=c.items||[]; if (!serverId.value || !servers.value.some(x=>x.id===serverId.value)) serverId.value=servers.value[0]?.id||null; await loadActiveTab()
 if (!_isCurrentQuery()) return;
 } finally { loading.value=false }
  })
}
async function loadActiveTab() {
  return pageQueryState.run("loadActiveTab", async (_isCurrentQuery) => {
projects.value=[];repositories.value=[];operations.value=[]

 if (!serverId.value) return; loading.value=true; try { if (activeTab.value==='applications') await loadApplications(); else if (activeTab.value==='projects') {const _queriedValue0 = (await api.listArgoCDProjects(serverId.value) as any).items||[];
 if (!_isCurrentQuery()) return;
 projects.value = _queriedValue0;} else if (activeTab.value==='repositories') {const _queriedValue1 = (await api.listArgoCDRepositories(serverId.value) as any).items||[];
 if (!_isCurrentQuery()) return;
 repositories.value = _queriedValue1;} else {const _queriedValue2 = (await api.listArgoCDOperations(serverId.value) as any).items||[];
 if (!_isCurrentQuery()) return;
 operations.value = _queriedValue2;} } catch(e:any) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadActiveTab", e);
 ElMessage.error(e.response?.data?.message||'ArgoCD实时数据不可用') } finally { loading.value=false }
  })
}
async function loadApplications() {
  return pageQueryState.run("loadApplications", async (_isCurrentQuery) => {
applications.value=[]

 if (!serverId.value) return; {const _queriedValue3 = (await api.listArgoCDApplications(serverId.value) as any).items||[];
 if (!_isCurrentQuery()) return;
 applications.value = _queriedValue3;}
 if (!_isCurrentQuery()) return;

  })
}
function openServer(item?:any) { editingServerId.value=item?.id||null; Object.assign(serverForm,{name:item?.name||'',base_url:item?.base_url||'',token:'',cluster_id:item?.cluster_id||null,verify_tls:item?.verify_tls!==false,ca_cert:''}); serverVisible.value=true }
async function saveServer() { savingServer.value=true; try { const payload:any={...serverForm}; if(editingServerId.value&&!payload.token) delete payload.token; if(editingServerId.value&&!payload.ca_cert) delete payload.ca_cert; if(editingServerId.value) await api.updateArgoCDServer(editingServerId.value,payload); else await api.createArgoCDServer(payload); ElMessage.success('ArgoCD Server已保存'); serverVisible.value=false; await loadServers() } catch(e:any){ElMessage.error(e.response?.data?.message||'保存失败')} finally{savingServer.value=false} }
async function testServer(){if(!serverId.value)return;testing.value=true;try{await api.testArgoCDServer(serverId.value);ElMessage.success('ArgoCD连接成功');await loadServers()}catch(e:any){ElMessage.error(e.response?.data?.message||'连接失败')}finally{testing.value=false}}
async function removeServer(){if(!serverId.value)return;await ElMessageBox.confirm('删除 Server 配置及其操作审计记录？','确认',{type:'warning'});await api.deleteArgoCDServer(serverId.value);ElMessage.success('已删除');serverId.value=null;await loadServers()}
async function openDetail(row:any){
 return pageQueryState.run('openDetail',async _isCurrentQuery=>{
detail.value=null
selected.value=row;detailVisible.value=true;{const _queriedValue4 = await api.getArgoCDApplication(serverId.value!,row.name);
 if (!_isCurrentQuery()) return;
 detail.value = _queriedValue4;}
 })

if(!_isCurrentQuery())return;
}
async function refreshApp(row:any){operating.value=true;try{await api.refreshArgoCDApplication(serverId.value!,row.name,{refresh_type:'hard'});ElMessage.success('刷新完成');await loadApplications()}finally{operating.value=false}}
function openSync(row:any){selected.value=row;Object.assign(syncForm,{revision:'',prune:false,dry_run:true,strategy:'hook'});syncVisible.value=true}
async function submitSync(){operating.value=true;try{await api.syncArgoCDApplication(serverId.value!,selected.value.name,syncForm);ElMessage.success(syncForm.dry_run?'Dry Run验证完成':'同步已提交');syncVisible.value=false;await loadApplications()}catch(e:any){ElMessage.error(e.response?.data?.message||'同步失败')}finally{operating.value=false}}
async function openRollback(row:any){
 return pageQueryState.run('openRollback',async _isCurrentQuery=>{
detail.value=null
selected.value=row;{const _queriedValue5 = await api.getArgoCDApplication(serverId.value!,row.name);
 if (!_isCurrentQuery()) return;
 detail.value = _queriedValue5;}
if(!_isCurrentQuery())return;
rollbackHistoryId.value=detail.value.history?.[0]?.id??null;rollbackVisible.value=true
 })
}
async function submitRollback(){if(rollbackHistoryId.value==null)return;await ElMessageBox.confirm(`确认将 ${selected.value.name} 回滚到历史 #${rollbackHistoryId.value}？`,'高风险操作',{type:'warning'});operating.value=true;try{await api.rollbackArgoCDApplication(serverId.value!,selected.value.name,{history_id:rollbackHistoryId.value});ElMessage.success('回滚已提交');rollbackVisible.value=false;await loadApplications()}catch(e:any){ElMessage.error(e.response?.data?.message||'回滚失败')}finally{operating.value=false}}
const healthTag=(v:string)=>v==='Healthy'?'success':v==='Degraded'?'danger':v==='Progressing'?'warning':'info'
const operationTag=(v:string)=>['succeeded','validated'].includes(v)?'success':v==='failed'?'danger':v==='running'?'warning':'info'
const formatTime=(v:string)=>v?new Date(v).toLocaleString():'-'; const jsonText=(v:any)=>JSON.stringify(v||{},null,2); const clusterName=(id:number)=>clusters.value.find(x=>x.id===id)?.name||'未关联'
onMounted(loadServers)
</script>

<style scoped>
.server-select{width:240px}.server-option{display:flex;justify-content:space-between;gap:18px}.server-option small{color:var(--text-tertiary)}.empty-server{min-height:430px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;color:var(--text-tertiary)}.empty-server>.el-icon{font-size:48px;color:var(--text-disabled)}.empty-server h3{margin:4px 0 0;color:var(--text-primary)}.empty-server p{max-width:640px;text-align:center}.server-strip{display:grid;grid-template-columns:2fr .7fr .8fr 1fr auto;gap:1px;margin:16px 0;background:var(--divider);border:1px solid var(--border-color)}.server-strip>div{padding:13px 15px;background:var(--bg-container);min-width:0}.server-strip span{display:block;margin-bottom:6px;color:var(--text-tertiary);font-size:10px}.server-strip strong{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font:12px var(--font-mono)}.server-strip strong.active{color:var(--color-success)}.server-strip strong.error{color:var(--color-danger)}.server-actions{display:flex;align-items:center}.argocd-tabs{padding:0 16px 16px;border:1px solid var(--border-color);border-radius:var(--radius-card);background:var(--bg-container)}.drawer-title{display:flex;align-items:center;justify-content:space-between;width:100%;padding-right:16px}.drawer-title span{color:var(--color-primary);font:600 10px var(--font-mono);letter-spacing:.12em}.drawer-title h3{margin:4px 0}.drawer-title>div:last-child{display:flex;gap:7px}pre{max-height:65vh;overflow:auto;padding:16px;border:1px solid var(--divider);background:var(--bg-page);color:var(--text-secondary);font:12px/1.6 var(--font-mono);white-space:pre-wrap}.rollback-form{margin-top:18px}.rollback-form .el-select{width:100%}@media(max-width:900px){.server-strip{grid-template-columns:1fr 1fr}}
</style>
