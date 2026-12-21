<template>
  <div class="file-manager ui-workbench">
    <PageHeader :title="&quot;文件管理&quot;" icon="Monitor" accent="var(--color-primary)" />
    <QueryFeedback :state="pageQueryState" />

    <DataTableCard class="box-card">
      <template #header>
        <div class="file-toolbar">
          <div class="header-actions">
            <el-select
              v-model="selectedResource"
              placeholder="选择服务器"
              style="width: 200px"
              filterable
              remote
              reserve-keyword
              :remote-method="loadResourceOptions"
              :loading="resourceLoading"
              @change="() => selectResource()"
              @visible-change="visible => visible && loadResourceOptions()"
            >
              <el-option
                v-for="res in resources"
                :key="res.id"
                :label="formatResourceLabel(res)"
                :value="res.id"
              />
            </el-select>
            <el-select
              v-model="selectedCredential"
              placeholder="选择凭据"
              style="width: 150px"
              @change="loadFiles"
            >
              <el-option
                v-for="cred in credentials"
                :key="cred.id"
                :label="cred.username"
                :value="cred.id"
              />
            </el-select>
            <el-button class="toolbar-button action-button" :icon="Refresh" @click="loadFiles">刷新</el-button>
            <el-upload
              class="toolbar-upload"
              action="#"
              :auto-upload="false"
              @change="handleFileSelect"
            >
              <template #trigger>
                <el-button class="toolbar-button action-button is-primary" :icon="Upload">上传</el-button>
              </template>
            </el-upload>
            <el-button class="toolbar-button action-button" :icon="FolderAdd" @click="showMkdirDialog">新建目录</el-button>
          </div>

          <div class="path-toolbar">
            <el-button
              class="toolbar-button"
              :icon="ArrowUp"
              :disabled="isRootPath"
              @click="navigateUp"
            >
              上一级
            </el-button>
            <div class="path-shell">
              <el-button class="path-node path-home" text :icon="HomeFilled" @click="navigateTo('/')">
                根目录
              </el-button>
              <template v-for="segment in pathSegments" :key="segment.path">
                <span class="path-separator">/</span>
                <el-button class="path-node" text @click="navigateTo(segment.path)">
                  {{ segment.name }}
                </el-button>
              </template>
              <span v-if="pathSegments.length === 0" class="path-separator">/</span>
            </div>
          </div>
        </div>
      </template>

      <el-table class="list-data-table"
        v-loading="(loading) || pageQueryState.loading"
        :data="fileList"
        stripe
      >
        <el-table-column v-bind="listColumns.name" prop="name" label="名称">
          <template #default="{ row }">
            <span v-if="row.type === 'directory'" class="file-name is-directory" @click="navigateTo(joinRemotePath(currentPath, row.name))">
              <el-icon><FolderOpened /></el-icon>
              <span>{{ row.name }}</span>
            </span>
            <span v-else class="file-name">
              <el-icon><Document /></el-icon>
              <span>{{ row.name }}</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="type" label="类型" width="110">
          <template #default="{ row }">
            {{ row.type === 'directory' ? '目录' : '文件' }}
          </template>
        </el-table-column>
        <el-table-column prop="size" label="大小" width="100">
          <template #default="{ row }">
            {{ formatSize(row.size) }}
          </template>
        </el-table-column>
        <el-table-column prop="mode" label="权限" width="100" />
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="fileActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </DataTableCard>

    <!-- 新建目录对话框 -->
    <el-dialog v-model="mkdirDialogVisible" title="新建目录">
      <el-input v-model="newDirName" placeholder="目录名称" />
      <template #footer>
        <el-button @click="mkdirDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="createDirectory">创建</el-button>
      </template>
    </el-dialog>

    <!-- 重命名对话框 -->
    <el-dialog v-model="renameDialogVisible" title="重命名">
      <el-input v-model="newFileName" />
      <template #footer>
        <el-button @click="renameDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmRename">确定</el-button>
      </template>
    </el-dialog>

    <!-- 修改权限对话框 -->
    <el-dialog v-model="chmodDialogVisible" title="修改权限" width="420px">
      <el-form label-width="90px">
        <el-form-item label="目标">
          <span>{{ chmodTarget?.name }}</span>
        </el-form-item>
        <el-form-item label="权限">
          <el-input v-model="chmodMode" maxlength="4" placeholder="如 644 或 0755" />
        </el-form-item>
        <el-form-item v-if="chmodTarget?.type === 'directory'" label="递归">
          <el-checkbox v-model="chmodRecursive">应用到子目录和文件</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="chmodDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmChmod">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowUp,
  DataAnalysis,
  Document,
  FolderAdd,
  FolderOpened,
  HomeFilled,
  Refresh,
  Upload,
  Download,
  Delete,
  Edit,
  Lock,
  Box,
  Files
} from '@element-plus/icons-vue'
import axios from 'axios'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
const pageQueryState = usePageQuery()


const route = useRoute()
const loading = ref(false)
const resourceLoading = ref(false)
const fileList = ref([])
const currentPath = ref('/')

const resources = ref([])
const credentials = ref([])
const selectedResource = ref(null)
const selectedCredential = ref(null)

const mkdirDialogVisible = ref(false)
const newDirName = ref('')

const renameDialogVisible = ref(false)
const newFileName = ref('')
const renamingFile = ref(null)
const chmodDialogVisible = ref(false)
const chmodTarget = ref(null)
const chmodMode = ref('644')
const chmodRecursive = ref(false)

const pathSegments = computed(() => {
  const parts = currentPath.value.split('/').filter(p => p)
  return parts.map((part, i) => ({
    name: part,
    path: '/' + parts.slice(0, i + 1).join('/')
  }))
})

const isRootPath = computed(() => currentPath.value === '/')

const parentPath = computed(() => {
  if (isRootPath.value) return '/'
  const parts = currentPath.value.split('/').filter(p => p)
  parts.pop()
  return parts.length ? '/' + parts.join('/') : '/'
})

const formatResourceLabel = (resource) => {
  const preferredIp = resource.private_ip || resource.public_ip || '-'
  return `${resource.instance_name || resource.instance_id} (${preferredIp})`
}

const loadResourceOptions = async (keyword = '') => {
  return pageQueryState.run("loadResourceOptions", async (_isCurrentQuery) => {
resources.value=[]


  resourceLoading.value = true
  try {
    const response = await axios.get('/api/ops/resources', {
      params: {
        page: 1,
        page_size: 50,
        keyword: keyword || undefined
      }
    })
 if (!_isCurrentQuery()) return;

    resources.value = response.data.data.items || []
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadResourceOptions", error);

    ElMessage.error('加载资源列表失败')
  } finally {
    resourceLoading.value = false
  }

  })
}

const selectResource = async (autoSelectCredential = false) => {
  // 加载资源的凭据
  if (!selectedResource.value) return

  try {
    const response = await axios.get(`/api/ops/resources/${selectedResource.value}/credentials`)
    credentials.value = response.data.data
    selectedCredential.value = null
    if (autoSelectCredential && credentials.value.length === 1) {
      selectedCredential.value = credentials.value[0].id
      await loadFiles()
    }
  } catch (error) {
    ElMessage.error('加载凭据失败')
  }
}

const loadFiles = async () => {
  return pageQueryState.run("loadFiles", async (_isCurrentQuery) => {
fileList.value=[]


  if (!selectedResource.value || !selectedCredential.value) {
    ElMessage.warning('请选择服务器和凭据')
    return
  }

  loading.value = true
  try {
    const response = await axios.get('/api/ops/files/list', {
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        path: currentPath.value
      }
    })
 if (!_isCurrentQuery()) return;


    fileList.value = response.data.data.entries
    currentPath.value = response.data.data.path
  } catch (error) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadFiles", error);

    ElMessage.error('加载文件失败: ' + (error.response?.data?.message || error.message))
  } finally {
    loading.value = false
  }

  })
}

const navigateTo = async (path) => {
  currentPath.value = path
  await loadFiles()
}

const navigateUp = async () => {
  if (isRootPath.value) return
  await navigateTo(parentPath.value)
}

const joinRemotePath = (base, name) => {
  const normalizedBase = base === '/' ? '' : String(base || '').replace(/\/+$/, '')
  return `${normalizedBase}/${name}`.replace(/\/{2,}/g, '/')
}

const isArchive = (name) => /\.(tar|tar\.gz|tgz)$/i.test(name || '')

const formatSize = (bytes) => {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i]
}

const handleFileSelect = async (file) => {
  if (!file.raw) return

  try {
    const formData = new FormData()
    formData.append('file', file.raw)

    await axios.post('/api/ops/files/upload', formData, {
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        path: currentPath.value
      },
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    })

    ElMessage.success('上传成功')
    await loadFiles()
  } catch (error) {
    ElMessage.error('上传失败: ' + (error.response?.data?.message || error.message))
  }
}

const downloadFile = async (row) => {
  try {
    const response = await axios.get('/api/ops/files/download', {
      responseType: 'blob',
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        path: joinRemotePath(currentPath.value, row.name)
      }
    })

    const objectUrl = URL.createObjectURL(response.data)
    const element = document.createElement('a')
    element.setAttribute('href', objectUrl)
    element.setAttribute('download', row.name)
    element.style.display = 'none'
    document.body.appendChild(element)
    element.click()
    document.body.removeChild(element)
    setTimeout(() => URL.revokeObjectURL(objectUrl), 0)

    ElMessage.success('下载完成')
  } catch (error) {
    ElMessage.error('下载失败: ' + (error.response?.data?.message || error.message))
  }
}

const deleteFile = async (row) => {
  try {
    await ElMessageBox.confirm(`确定删除 ${row.name} 吗?`, '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })

    await axios.post('/api/ops/files/remove', null, {
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        path: joinRemotePath(currentPath.value, row.name),
        recursive: row.type === 'directory'
      }
    })

    ElMessage.success('删除成功')
    await loadFiles()
  } catch (error) {
    if (error.message !== 'cancel') {
      ElMessage.error('删除失败')
    }
  }
}

const showMkdirDialog = () => {
  newDirName.value = ''
  mkdirDialogVisible.value = true
}

const createDirectory = async () => {
  try {
    await axios.post('/api/ops/files/mkdir', null, {
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        path: joinRemotePath(currentPath.value, newDirName.value)
      }
    })

    ElMessage.success('目录创建成功')
    mkdirDialogVisible.value = false
    await loadFiles()
  } catch (error) {
    ElMessage.error('创建失败: ' + (error.response?.data?.message || error.message))
  }
}

const fileActions = (row) => [
  {
    label: '下载',
    icon: Download,
    type: 'info',
    pinned: true,
    show: row.type === 'file',
    onClick: () => downloadFile(row),
  },
  {
    label: '重命名',
    icon: Edit,
    onClick: () => moreActions('rename', row),
  },
  {
    label: '压缩',
    icon: Box,
    onClick: () => compressFile(row),
  },
  {
    label: '解压',
    icon: Files,
    show: row.type === 'file' && isArchive(row.name),
    onClick: () => extractFile(row),
  },
  {
    label: '修改权限',
    icon: Lock,
    onClick: () => moreActions('chmod', row),
  },
  {
    label: '删除',
    icon: Delete,
    type: 'danger',
    divided: true,
    onClick: () => deleteFile(row),
  },
]

const moreActions = (cmd, row) => {
  if (cmd === 'rename') {
    newFileName.value = row.name
    renamingFile.value = row
    renameDialogVisible.value = true
  } else if (cmd === 'compress') {
    compressFile(row)
  } else if (cmd === 'extract') {
    extractFile(row)
  } else if (cmd === 'chmod') {
    chmodTarget.value = row
    chmodMode.value = row.mode || '644'
    chmodRecursive.value = false
    chmodDialogVisible.value = true
  }
}

const confirmRename = async () => {
  try {
    const oldPath = joinRemotePath(currentPath.value, renamingFile.value.name)
    const newPath = joinRemotePath(currentPath.value, newFileName.value)

    await axios.post('/api/ops/files/move', null, {
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        source: oldPath,
        target: newPath
      }
    })

    ElMessage.success('重命名成功')
    renameDialogVisible.value = false
    await loadFiles()
  } catch (error) {
    ElMessage.error('重命名失败')
  }
}

const compressFile = async (row) => {
  try {
    await axios.post('/api/ops/files/compress', null, {
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        path: joinRemotePath(currentPath.value, row.name),
        fmt: 'tar.gz'
      }
    })

    ElMessage.success('压缩成功')
    await loadFiles()
  } catch (error) {
    ElMessage.error('压缩失败')
  }
}

const extractFile = async (row) => {
  try {
    await axios.post('/api/ops/files/extract', null, {
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        path: joinRemotePath(currentPath.value, row.name),
        output: currentPath.value
      }
    })

    ElMessage.success('解压成功')
    await loadFiles()
  } catch (error) {
    ElMessage.error('解压失败: ' + (error.response?.data?.message || error.message))
  }
}

const confirmChmod = async () => {
  if (!/^[0-7]{3,4}$/.test(chmodMode.value)) {
    ElMessage.warning('请输入 3 到 4 位八进制权限，如 644 或 0755')
    return
  }

  try {
    await axios.post('/api/ops/files/chmod', null, {
      params: {
        resource_id: selectedResource.value,
        credential_id: selectedCredential.value,
        path: joinRemotePath(currentPath.value, chmodTarget.value.name),
        mode: chmodMode.value,
        recursive: chmodRecursive.value
      }
    })

    ElMessage.success('权限修改成功')
    chmodDialogVisible.value = false
    await loadFiles()
  } catch (error) {
    ElMessage.error('权限修改失败: ' + (error.response?.data?.message || error.message))
  }
}

// 初始化：加载资源
onMounted(async () => {
  await loadResourceOptions()
  const resourceId = Number(route.query.resource_id)
  if (Number.isInteger(resourceId)) {
    if (!resources.value.some(resource => resource.id === resourceId)) {
      try {
        const response = await axios.get(`/api/ops/resources/${resourceId}`)
        const resource = response.data.data
        if (resource?.id) {
          resources.value = [resource, ...resources.value]
        }
      } catch {
        // Route preselection is optional; keep the page usable.
      }
    }
    if (resources.value.some(resource => resource.id === resourceId)) {
      selectedResource.value = resourceId
      await selectResource(true)
    }
  }
})
</script>

<style scoped>
.file-manager {
  padding: 20px;
}

.file-toolbar {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.header-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.path-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.toolbar-button {
  height: 34px;
  width: 104px;
  padding: 0 12px;
  border-radius: var(--radius);
  justify-content: center;
}

.action-button {
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.045), transparent 100%),
    var(--bg-container-strong);
  border-color: var(--border-color);
  color: var(--text-secondary);
  box-shadow: none;
}

.action-button:hover,
.action-button:focus {
  background:
    linear-gradient(180deg, rgba(79, 140, 255, 0.14), transparent 100%),
    var(--bg-elevated);
  border-color: rgba(79, 140, 255, 0.48);
  color: var(--text-primary);
}

.action-button.is-primary {
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.10), transparent 100%),
    var(--color-primary-strong);
  border-color: rgba(138, 180, 255, 0.48);
  color: #fff;
}

.action-button.is-primary:hover,
.action-button.is-primary:focus {
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.14), transparent 100%),
    var(--color-primary);
  border-color: rgba(138, 180, 255, 0.72);
  color: #fff;
}

.toolbar-upload,
.toolbar-upload :deep(.el-upload) {
  display: inline-flex;
  height: 34px;
}

.path-shell {
  min-height: 34px;
  min-width: 0;
  flex: 1;
  display: flex;
  align-items: center;
  gap: 4px;
  overflow-x: auto;
  padding: 3px 10px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius);
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.035), transparent 100%),
    var(--bg-input);
}

.path-shell::-webkit-scrollbar {
  height: 4px;
}

.path-node {
  height: 26px;
  padding: 0 6px;
  color: var(--text-secondary);
  border-radius: var(--radius-sm);
  flex: 0 0 auto;
}

.path-node:hover {
  color: var(--text-primary);
  background-color: var(--surface-hover);
}

.path-home {
  color: var(--color-primary-light);
}

.path-separator {
  flex: 0 0 auto;
  color: var(--text-disabled);
  font-size: 13px;
}

.file-name {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  max-width: 100%;
  color: var(--text-secondary);
}

.file-name .el-icon {
  flex: 0 0 auto;
  color: var(--text-tertiary);
}

.file-name.is-directory {
  color: var(--color-primary-light);
  cursor: pointer;
}

.file-name.is-directory:hover {
  color: var(--text-primary);
}

.file-name.is-directory .el-icon {
  color: var(--color-primary-light);
}

@media (max-width: 900px) {
  .header-actions :deep(.el-select) {
    width: 100% !important;
  }

  .toolbar-button {
    flex: 1 1 112px;
    width: auto;
  }

  .toolbar-upload,
  .toolbar-upload :deep(.el-upload) {
    flex: 1 1 112px;
    width: 100%;
  }

  .toolbar-upload .toolbar-button {
    width: 100%;
  }

  .path-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .path-shell {
    width: 100%;
  }
}
</style>
