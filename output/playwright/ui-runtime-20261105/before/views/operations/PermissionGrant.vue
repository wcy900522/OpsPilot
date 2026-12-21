<template>
  <div class="permission-grant">
    <el-page-header :icon="DataAnalysis" title="权限授权" content="运维中心" />

    <el-card class="box-card">
      <template #header>
        <div class="card-header">
          <span>权限管理</span>
          <div class="header-actions">
            <el-input
              v-model="searchKeyword"
              placeholder="搜索主体"
              style="width: 200px"
              clearable
              @keyup.enter="loadData"
            />
            <el-button type="primary" @click="grantPermission">授予权限</el-button>
            <el-button @click="loadData">刷新</el-button>
          </div>
        </div>
      </template>

      <!-- 权限列表 -->
      <el-table
        v-loading="loading"
        :data="grantList"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="subject_type" label="主体类型" width="110">
          <template #default="{ row }">
            <el-tag :type="row.subject_type === 'user' ? 'info' : 'primary'">
              {{ row.subject_type === 'user' ? '用户' : '角色' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="subject_id" label="主体ID" width="80" />
        <el-table-column prop="resource_id" label="资源ID" width="80" />
        <el-table-column prop="permission" label="权限" width="110">
          <template #default="{ row }">
            <el-tag :type="getPermissionType(row.permission)">
              {{ getPermissionLabel(row.permission) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'info'">
              {{ row.status === 'active' ? '活跃' : '已禁用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="granted_at" label="授予时间" width="170" />
        <el-table-column prop="granted_by" label="授予人" width="120" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <TableActions :max="1" :actions="permissionActions(row)" />
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-model:current-page="currentPage"
        v-model:page-size="pageSize"
        :page-sizes="[10, 20, 50, 100]"
        :total="total"
        layout="total, sizes, prev, pager, next, jumper"
        style="margin-top: 20px; text-align: right"
      />
    </el-card>

    <!-- 授权对话框 -->
    <el-dialog v-model="grantVisible" title="授予权限" width="600px">
      <el-form ref="grantFormRef" :model="grantForm" label-width="100px" @submit.prevent="confirmGrant">
        <el-form-item label="主体类型" prop="subject_type">
          <el-select v-model="grantForm.subject_type">
            <el-option label="用户" value="user" />
            <el-option label="角色" value="role" />
          </el-select>
        </el-form-item>
        <el-form-item label="主体ID" prop="subject_id">
          <el-input v-model.number="grantForm.subject_id" type="number" placeholder="输入用户或角色ID" />
        </el-form-item>
        <el-form-item label="资源" prop="resource_id">
          <el-select
            v-model="grantForm.resource_id"
            placeholder="选择资源"
            filterable
            remote
            reserve-keyword
            :remote-method="loadResources"
            :loading="resourceLoading"
            @visible-change="visible => visible && loadResources()"
          >
            <el-option
              v-for="resource in resourceList"
              :key="resource.id"
              :label="formatResourceLabel(resource)"
              :value="resource.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="权限" prop="permission">
          <el-checkbox-group v-model="grantForm.permissions">
            <el-checkbox label="view">查看</el-checkbox>
            <el-checkbox label="terminal">终端</el-checkbox>
            <el-checkbox label="file">文件</el-checkbox>
            <el-checkbox label="audit">审计</el-checkbox>
            <el-checkbox label="execute">自动化执行</el-checkbox>
            <el-checkbox label="admin">管理员</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="grantVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmGrant" :loading="grantingPermission">
          授予权限
        </el-button>
      </template>
    </el-dialog>

    <!-- 详情对话框 -->
    <el-dialog v-model="detailsVisible" title="权限详情" width="600px">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="ID">{{ currentGrant?.id }}</el-descriptions-item>
        <el-descriptions-item label="主体类型">
          {{ currentGrant?.subject_type === 'user' ? '用户' : '角色' }}
        </el-descriptions-item>
        <el-descriptions-item label="主体ID">{{ currentGrant?.subject_id }}</el-descriptions-item>
        <el-descriptions-item label="资源ID">{{ currentGrant?.resource_id }}</el-descriptions-item>
        <el-descriptions-item label="权限">
          {{ getPermissionLabel(currentGrant?.permission) }}
        </el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="currentGrant?.status === 'active' ? 'success' : 'info'">
            {{ currentGrant?.status === 'active' ? '活跃' : '已禁用' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="授予时间">{{ currentGrant?.granted_at }}</el-descriptions-item>
        <el-descriptions-item label="授予人">{{ currentGrant?.granted_by }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataAnalysis, View, Delete } from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'

const loading = ref(false)
const grantList = ref([])
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)

const searchKeyword = ref('')

const grantVisible = ref(false)
const grantingPermission = ref(false)
const grantForm = ref({
  subject_type: 'user',
  subject_id: '',
  resource_id: '',
  permissions: []
})

const resourceList = ref([])
const resourceLoading = ref(false)

const detailsVisible = ref(false)
const currentGrant = ref(null)

const revokingId = ref(null)

const getPermissionLabel = (permission) => {
  const labels = {
    view: '查看',
    terminal: '终端',
    file: '文件',
    audit: '审计',
    admin: '管理员',
  }
  return labels[permission] || permission
}

const getPermissionType = (permission) => {
  const types = {
    view: 'info',
    terminal: 'success',
    file: 'warning',
    audit: 'danger',
    admin: 'danger',
  }
  return types[permission] || 'info'
}

const formatResourceLabel = (resource) => {
  const preferredIp = resource.private_ip || resource.public_ip || '-'
  return `${resource.instance_name || resource.instance_id} (${preferredIp})`
}

const loadData = async () => {
  loading.value = true
  try {
    const response = await axios.get('/api/ops/permissions', {
      params: {
        page: currentPage.value,
        page_size: pageSize.value,
        keyword: searchKeyword.value || undefined,
      },
    })

    grantList.value = response.data.data.items
    total.value = response.data.data.total
  } catch (error) {
    ElMessage.error('加载权限列表失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }
}

const loadResources = async (keyword = '') => {
  resourceLoading.value = true
  try {
    const response = await axios.get('/api/ops/resources', {
      params: {
        page: 1,
        page_size: 50,
        keyword: keyword || undefined,
      },
    })
    resourceList.value = response.data.data.items || []
  } catch (error) {
    console.error('加载资源失败:', error)
  } finally {
    resourceLoading.value = false
  }
}

const grantPermission = async () => {
  // 重置表单
  grantForm.value = {
    subject_type: 'user',
    subject_id: '',
    resource_id: '',
    permissions: []
  }
  grantVisible.value = true
}

const confirmGrant = async () => {
  if (!grantForm.value.subject_id || !grantForm.value.resource_id || grantForm.value.permissions.length === 0) {
    ElMessage.warning('请填写完整的权限信息')
    return
  }

  grantingPermission.value = true
  try {
    await axios.post('/api/ops/permissions/grant', {
      subject_type: grantForm.value.subject_type,
      subject_id: grantForm.value.subject_id,
      resource_id: grantForm.value.resource_id,
      permissions: grantForm.value.permissions,
    })
    ElMessage.success('权限授予成功')
    grantVisible.value = false
    loadData()
  } catch (error) {
    ElMessage.error('授予权限失败: ' + (error.response?.data?.message || error.message))
  } finally {
    grantingPermission.value = false
  }
}

const viewDetails = (row) => {
  currentGrant.value = row
  detailsVisible.value = true
}

const permissionActions = (row) => [
  {
    label: '详情',
    icon: View,
    type: 'info',
    pinned: true,
    onClick: () => viewDetails(row),
  },
  {
    label: '撤销',
    icon: Delete,
    type: 'danger',
    loading: revokingId.value === row.id,
    onClick: () => revokePermission(row),
  },
]

const revokePermission = (row) => {
  ElMessageBox.confirm(`确定要撤销该权限吗？`, '警告', {
    confirmButtonText: '确定',
    cancelButtonText: '取消',
    type: 'warning',
  }).then(async () => {
    revokingId.value = row.id
    try {
      await axios.delete(`/api/ops/permissions/${row.id}`)
      ElMessage.success('权限已撤销')
      loadData()
    } catch (error) {
      ElMessage.error('撤销权限失败: ' + (error.response?.data?.message || error.message))
    } finally {
      revokingId.value = null
    }
  }).catch(() => {
    // 取消操作
  })
}

onMounted(() => {
  loadData()
  loadResources()
})
</script>

<style scoped>
.permission-grant {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-actions {
  display: flex;
  gap: 10px;
  align-items: center;
}
</style>
