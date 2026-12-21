<template>
  <div class="windows-service-management ui-workbench">
    <PageHeader :title="&quot;Windows 服务管理&quot;" icon="Monitor" accent="var(--color-primary)" />
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard>
      <template #header><span>服务列表</span></template>
      <template #filters>
        <ListFilterBar>
            <el-select
              v-model="selectedResourceId"
              placeholder="选择服务器"
              clearable
              filterable
              remote
              reserve-keyword
              :remote-method="loadWindowsResources"
              :loading="resourceLoading"
              @visible-change="visible => visible && loadWindowsResources()"
            >
              <el-option
                v-for="resource in windowsResources"
                :key="resource.id"
                :label="formatResourceLabel(resource)"
                :value="resource.id"
              />
            </el-select>
            <el-input class="list-filter-search"
              v-model="searchText"
              placeholder="搜索服务名称"
              clearable
            />
            <template #actions>
              <el-button type="primary" @click="loadServices">刷新</el-button>
            </template>
          </ListFilterBar>
      </template>

      <el-table class="list-data-table"
        v-loading="(loading) || pageQueryState.loading"
        :data="serviceList"
        stripe
      >
        <el-table-column v-bind="listColumns.name" prop="service_name" label="服务名称" />
        <el-table-column v-bind="listColumns.key" prop="display_name" label="显示名称" />
        <el-table-column v-bind="listColumns.status" prop="state" label="运行状态">
          <template #default="{ row }">
            <el-tag :type="row.state === 'Running' ? 'success' : 'info'">
              {{ row.state }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="startup_type" label="启动类型" width="110" />
        <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="serviceActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </DataTableCard>

    <!-- 服务操作日志 -->
    <DataTableCard style="margin-top: 30px">
      <template #header>
        <div class="card-header">
          <span>服务操作日志</span>
        </div>
      </template>

      <el-table class="list-data-table"
        v-loading="(auditLoading) || pageQueryState.loading"
        :data="auditLogs"
        stripe
      >
        <el-table-column v-bind="listColumns.name" prop="service_name" label="服务名称" />
        <el-table-column prop="action" label="操作" width="120" />
        <el-table-column v-bind="listColumns.status" prop="previous_state" label="之前状态" />
        <el-table-column v-bind="listColumns.status" prop="new_state" label="新状态" />
        <el-table-column v-bind="listColumns.status" prop="result" label="结果">
          <template #default="{ row }">
            <el-tag :type="row.result === 'success' ? 'success' : 'danger'">
              {{ row.result }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="操作时间" />
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination v-model:page="auditPage" v-model:page-size="auditPageSize" :page-sizes="[10, 20, 50]" :total="auditTotal" show-total jumper />
      </template>

    </DataTableCard>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListPagination from '@/components/common/ListPagination.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Tools, VideoPause, VideoPlay, RefreshRight } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const loading = ref(false)
const auditLoading = ref(false)
const selectedResourceId = ref(null)
const searchText = ref('')
const serviceList = ref([])
const windowsResources = ref([])
const resourceLoading = ref(false)
const auditLogs = ref([])
const operatingServiceId = ref(null)

const auditPage = ref(1)
const auditPageSize = ref(20)
const auditTotal = ref(0)

const formatResourceLabel = (resource) => {
  const preferredIp = resource.private_ip || resource.public_ip || '-'
  return `${resource.instance_name || resource.instance_id} (${preferredIp})`
}

const loadWindowsResources = async (keyword = '') => {
  return pageQueryState.run("loadWindowsResources", async (_isCurrentQuery) => {
windowsResources.value=[]


  resourceLoading.value = true
  try {
    const response = await axios.get('/api/ops/resources', {
      params: {
        page: 1,
        page_size: 50,
        keyword: keyword || undefined,
        os_type: 'windows'
      }
    })
 if (!_isCurrentQuery()) return;

    windowsResources.value = response.data.data.items || []
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadWindowsResources", error);

    ElMessage.error('加载资源失败')
  } finally {
    resourceLoading.value = false
  }

  })
}

const loadServices = async () => {
  return pageQueryState.run("loadServices", async (_isCurrentQuery) => {
serviceList.value=[]


  if (!selectedResourceId.value) {
    ElMessage.warning('请选择服务器')
    return
  }

  loading.value = true
  try {
    const response = await axios.get('/api/windows/service/list', {
      params: {
        resource_id: selectedResourceId.value,
        filter_name: searchText.value || undefined
      }
    })
 if (!_isCurrentQuery()) return;

    serviceList.value = response.data.data || []
    loadAuditLogs()
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadServices", error);

    ElMessage.error('加载服务列表失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }

  })
}

const loadAuditLogs = async () => {
  return pageQueryState.run("loadAuditLogs", async (_isCurrentQuery) => {
auditLogs.value=[]


  if (!selectedResourceId.value) return

  auditLoading.value = true
  try {
    const response = await axios.get('/api/windows/service/audit', {
      params: {
        resource_id: selectedResourceId.value,
        limit: auditPageSize.value,
        offset: (auditPage.value - 1) * auditPageSize.value
      }
    })
 if (!_isCurrentQuery()) return;

    auditLogs.value = response.data.data || []
    auditTotal.value = response.data.data?.length || 0
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadAuditLogs", error);

    ElMessage.error('加载审计日志失败: ' + (error.response?.data?.message || error.message))
  } finally {
    auditLoading.value = false
  }

  })
}

const serviceActions = (row) => [
  {
    label: '停止',
    icon: VideoPause,
    type: 'danger',
    pinned: true,
    show: row.state === 'Running',
    loading: operatingServiceId.value === row.service_name,
    onClick: () => handleServiceAction(row, 'stop'),
  },
  {
    label: '启动',
    icon: VideoPlay,
    type: 'success',
    pinned: true,
    show: row.state !== 'Running',
    loading: operatingServiceId.value === row.service_name,
    onClick: () => handleServiceAction(row, 'start'),
  },
  {
    label: '重启',
    icon: RefreshRight,
    loading: operatingServiceId.value === row.service_name,
    onClick: () => handleServiceAction(row, 'restart'),
  },
]

const handleServiceAction = async (service, action) => {
  const actionName = {
    'start': '启动',
    'stop': '停止',
    'restart': '重启'
  }[action]

  try {
    await ElMessageBox.confirm(
      `确定要${actionName}服务 "${service.display_name || service.service_name}" 吗?`,
      '确认',
      { confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning' }
    )

    operatingServiceId.value = service.service_name

    await axios.post('/api/windows/service/action', {
      service_name: service.service_name,
      action: action
    }, {
      params: {
        resource_id: selectedResourceId.value
      }
    })

    ElMessage.success(`服务${actionName}成功`)
    loadServices()
  } catch (error) {
    if (error.message !== 'cancel') {
      ElMessage.error(`${actionName}失败: ` + (error.response?.data?.message || error.message))
    }
  } finally {
    operatingServiceId.value = null
  }
}

onMounted(() => {
  loadWindowsResources()
})
</script>

<style scoped>
.windows-service-management {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>
