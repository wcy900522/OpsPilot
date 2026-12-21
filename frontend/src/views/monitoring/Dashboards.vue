<template>
  <div class="monitoring-page ui-workbench">
    <PageHeader :title="&quot;Dashboard&quot;" :description="&quot;保存可复用监控视图，组件数据来自真实 PromQL 查询&quot;" icon="Monitor" accent="var(--color-primary)"><template #actions><el-button :icon="Plus" type="primary" @click="openDashboard()">新增Dashboard</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <el-row :gutter="16">
      <el-col :xs="24" :lg="7">
        <DataTableCard>
          <div class="panel-title">Dashboard列表</div>
          <el-table class="list-data-table" v-loading="(loading) || pageQueryState.loading" :data="dashboards" height="520" empty-text="暂无Dashboard" @row-click="selectDashboard">
            <el-table-column v-bind="listColumns.name" prop="name" label="名称" />
            <el-table-column v-bind="listColumns.action" label="操作">
              <template #default="{ row }">
                <TableActions :actions="[
                  { label: '编辑', icon: Edit, type: 'primary', pinned: true, onClick: () => openDashboard(row) },
                  { label: '删除', icon: Delete, type: 'danger', divided: true, onClick: () => removeDashboard(row) },
                ]" />
              </template>
            </el-table-column>
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无Dashboard&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </DataTableCard>
      </el-col>
      <el-col :xs="24" :lg="17">
        <section class="panel dashboard-canvas">
          <div class="panel-title">
            <span>{{ current?.name || '未选择Dashboard' }}</span>
            <el-button :disabled="!current" :icon="Plus" type="primary" @click="openWidget()">新增组件</el-button>
          </div>
          <el-empty v-if="!current" :description="pageQueryState.error ? '数据读取失败，请重新读取' : (&quot;请选择Dashboard&quot;)" />
          <div v-else class="widget-grid">
            <div v-for="widget in widgets" :key="widget.id" class="widget">
              <div class="widget-head">
                <strong>{{ widget.title }}</strong>
                <span>{{ widget.widget_type }}</span>
              </div>
              <div class="widget-body">
                <el-button v-if="widget.promql && widget.datasource_id" size="small" @click="runWidget(widget)">查询</el-button>
                <pre>{{ widgetResults[widget.id] || '等待查询' }}</pre>
              </div>
              <div class="widget-actions">
                <el-button link type="primary" @click="openWidget(widget)">编辑</el-button>
                <el-button link type="danger" @click="removeWidget(widget)">删除</el-button>
              </div>
            </div>
            <el-empty v-if="!widgets.length" :description="pageQueryState.error ? '数据读取失败，请重新读取' : (&quot;暂无组件&quot;)" />
          </div>
        </section>
      </el-col>
    </el-row>

    <el-dialog v-model="dashboardVisible" :title="dashboardForm.id ? '编辑Dashboard' : '新增Dashboard'" width="560px">
      <el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="dashboardForm.name" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="dashboardForm.description" type="textarea" /></el-form-item>
        <el-form-item label="刷新秒数"><el-input-number v-model="dashboardForm.refresh_interval" :min="5" /></el-form-item>
        <el-form-item label="公开"><el-switch v-model="dashboardForm.is_public" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dashboardVisible = false">取消</el-button>
        <el-button type="primary" @click="saveDashboard">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="widgetVisible" :title="widgetForm.id ? '编辑组件' : '新增组件'" width="700px">
      <el-form label-width="110px">
        <el-form-item label="标题"><el-input v-model="widgetForm.title" /></el-form-item>
        <el-form-item label="类型">
          <el-select v-model="widgetForm.widget_type">
            <el-option label="折线图" value="line" />
            <el-option label="柱状图" value="bar" />
            <el-option label="Gauge" value="gauge" />
            <el-option label="表格" value="table" />
            <el-option label="状态" value="status" />
            <el-option label="TopN" value="topn" />
          </el-select>
        </el-form-item>
        <el-form-item label="数据源">
          <el-select v-model="widgetForm.datasource_id" clearable filterable>
            <el-option v-for="item in datasources" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="PromQL"><el-input v-model="widgetForm.promql" type="textarea" :rows="5" /></el-form-item>
        <el-form-item label="排序"><el-input-number v-model="widgetForm.sort_order" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="widgetVisible = false">取消</el-button>
        <el-button type="primary" @click="saveWidget">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { Plus, Edit, Delete } from '@element-plus/icons-vue'
import * as api from '@/api/monitoring'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const dashboards = ref([])
const datasources = ref([])
const widgets = ref([])
const current = ref(null)
const widgetResults = reactive({})
const dashboardVisible = ref(false)
const widgetVisible = ref(false)
const dashboardForm = reactive({ id: null, name: '', description: '', scope: 'global', is_public: false, refresh_interval: 60 })
const widgetForm = reactive({ id: null, title: '', widget_type: 'line', datasource_id: null, promql: '', sort_order: 0 })

async function loadDashboards() {
  return pageQueryState.run("loadDashboards", async (_isCurrentQuery) => {
dashboards.value=[];datasources.value=[]


  loading.value = true
  try {
    const [dash, ds] = await Promise.all([api.listDashboards({ page_size: 100 }), api.listDatasources({ datasource_type: 'prometheus', page_size: 100 })])
 if (!_isCurrentQuery()) return;

    dashboards.value = dash?.items || []
    datasources.value = ds?.items || []
    if (!current.value && dashboards.value.length) await selectDashboard(dashboards.value[0])
  } finally {
    loading.value = false
  }

  })
}

async function selectDashboard(row) {
 return pageQueryState.run('selectDashboard',async _isCurrentQuery=>{
widgets.value=[]

widgets.value=[]

  current.value = row
  const data = await api.listWidgets(row.id, { page_size: 100 })
if(!_isCurrentQuery())return;

  widgets.value = data?.items || []

 })
}

function openDashboard(row) {
  Object.assign(dashboardForm, { id: null, name: '', description: '', scope: 'global', is_public: false, refresh_interval: 60 }, row || {})
  dashboardVisible.value = true
}

async function saveDashboard() {
  const payload = { ...dashboardForm }
  delete payload.id
  if (dashboardForm.id) await api.updateDashboard(dashboardForm.id, payload)
  else await api.createDashboard(payload)
  ElMessage.success('保存成功')
  dashboardVisible.value = false
  current.value = null
  loadDashboards()
}

async function removeDashboard(row) {
  await ElMessageBox.confirm(`确认删除Dashboard ${row.name}？`, '删除Dashboard', { type: 'warning' })
  await api.deleteDashboard(row.id)
  ElMessage.success('已删除')
  current.value = null
  widgets.value = []
  loadDashboards()
}

function openWidget(row) {
  Object.assign(widgetForm, { id: null, title: '', widget_type: 'line', datasource_id: null, promql: '', sort_order: 0 }, row || {})
  widgetVisible.value = true
}

async function saveWidget() {
  const payload = { ...widgetForm }
  delete payload.id
  if (widgetForm.id) await api.updateWidget(widgetForm.id, payload)
  else await api.createWidget(current.value.id, payload)
  ElMessage.success('保存成功')
  widgetVisible.value = false
  selectDashboard(current.value)
}

async function removeWidget(row) {
  await api.deleteWidget(row.id)
  ElMessage.success('已删除')
  selectDashboard(current.value)
}

async function runWidget(widget) {
  const data = await api.queryPrometheus({ datasource_id: widget.datasource_id, query: widget.promql })
  widgetResults[widget.id] = JSON.stringify(data?.data?.result || data, null, 2)
}

onMounted(loadDashboards)
</script>

<style scoped>
.monitoring-page { color: var(--text-secondary); }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
.page-head h2 { margin: 0; font-size: 22px; }
.page-head p { margin: 6px 0 0; color: var(--text-tertiary); }
.panel { margin-bottom: 16px; padding: 16px; border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); }
.panel-title { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; color: var(--text-primary); font-weight: 700; }
.dashboard-canvas { min-height: 552px; }
.widget-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
.widget { border: 1px solid var(--border-color); border-radius: 8px; background: var(--bg-container); overflow: hidden; }
.widget-head, .widget-actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 12px; border-bottom: 1px solid var(--border-color); }
.widget-actions { border-top: 1px solid var(--border-color); border-bottom: 0; justify-content: flex-end; }
.widget-head span { color: var(--text-tertiary); }
.widget-body { padding: 12px; min-height: 150px; }
pre { max-height: 220px; overflow: auto; color: var(--color-primary-light); white-space: pre-wrap; word-break: break-word; }
:deep(.el-table) { --el-table-bg-color: var(--bg-container); --el-table-tr-bg-color: var(--bg-container); --el-table-header-bg-color: var(--bg-container-strong); --el-table-border-color: var(--border-color); color: var(--text-secondary); }
</style>
